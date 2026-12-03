import re

from fastapi.testclient import TestClient

from batch_tag.app.review import build_context, execute_tool, run_review
from batch_tag.app.service import result_for
from batch_tag.domain.trace import seed_state
from batch_tag.iface import web
from batch_tag.iface.settings_store import SettingsStore
from batch_tag.ports.model_client import ModelError


def _fp() -> str:
    from batch_tag.iface import web

    return web.review_task.config_fingerprint(web.settings_store.ai_config() or {})


class ReviewModel:
    def __init__(self):
        self.plan_calls = []
        self.contexts = []
        self.histories = []

    def propose_fields(self, text: str):
        return {"fields": {}}

    def plan_trace(self, context, history):
        self.plan_calls.append(history[-1]["tool"])
        self.contexts.append(context)
        self.histories.append([dict(item) for item in history])
        counts = context["counts"]
        assert counts["breakpoint_count"] == 1
        if history[-1]["tool"] == "trace_context":
            return {"action": "breakpoints", "args": {}, "reason": "有一个断点"}
        if history[-1]["tool"] == "breakpoints":
            return {"action": "disposition_basis", "args": {}, "reason": "汇总处置范围"}
        return {"action": "finish", "args": {}, "reason": "资料够用"}

    def judge_trace(self, context, history):
        return {
            "severity": "high",
            "categories": ["去向未登记"],
            "rationale": "F-261122-CAKE 已产出但出货单号为空，不能直接放行。",
            "citations": [
                {"source": "breakpoint:F-261122-CAKE.message", "label": "断点原文"},
                {"source": "finished:F-261122-CAKE.dispatch_status", "label": "成品状态"},
                {"source": "tool:1", "label": "首步摘要"},
            ],
            "uncertainties": [],
        }

    def explain_trace(self, context, history, judgment):
        return {
            "summary": "链路能走到成品，但去向未登记，需补齐单号和客户后再放行。",
            "points": ["受影响成品为 F-261122-CAKE，产量 48 个。", "当前已登记的出货去向为 0 个。"],
            "citations": [
                {"source": "finished:F-261122-CAKE.qty", "label": "产量"},
                {"source": "metric:去向断点", "label": "断点数"},
            ],
            "uncertainty": "",
        }

    def generate_memo(self, context, history, judgment, explanation):
        return {
            "title": "F-261122-CAKE 批次处置备忘录",
            "body": "一、追溯对象：R-261121-C。\n二、影响：F-261122-CAKE 共 48 个，已登记去向 0 个。\n三、建议：先阻断放行，补齐出货单号和客户后再确认。",
            "citations": [
                {"source": "finished:F-261122-CAKE.qty", "label": "产量"},
                {"source": "dispatch:D-261123-02.order", "label": "出货单号"},
            ],
        }


class CleanModel(ReviewModel):
    def plan_trace(self, context, history):
        self.plan_calls.append(history[-1]["tool"])
        return {"action": "finish", "args": {}, "reason": "没有断点"}

    def judge_trace(self, context, history):
        return {
            "severity": "low",
            "categories": ["信息完整"],
            "rationale": "链路完整。",
            "citations": [{"source": "summary", "label": "摘要"}],
            "uncertainties": [],
        }

    def explain_trace(self, context, history, judgment):
        return {"summary": "链路完整。", "points": [], "citations": [], "uncertainty": ""}

    def generate_memo(self, context, history, judgment, explanation):
        return {"title": "完整链路", "body": "未发现断点。", "citations": []}


class InvalidCitationModel(ReviewModel):
    def judge_trace(self, context, history):
        payload = super().judge_trace(context, history)
        payload["citations"] = [{"source": "finished:不存在.kind", "label": "不存在"}]
        return payload


def _setup(tmp_path, monkeypatch, model):
    store = SettingsStore(tmp_path / "settings.json")
    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", store)
    monkeypatch.setattr(web, "build_trace_model_client", lambda config: model)
    return TestClient(web.app)


def _sample_session(client: TestClient) -> str:
    response = client.post("/app/sample", follow_redirects=False)
    assert response.status_code == 303
    return response.headers["location"].split("/app/sessions/")[1].split("?")[0]


def test_disposition_basis_keeps_blank_order_out_of_shipped():
    result = result_for(seed_state(), "R-261121-C")
    context = build_context(result)
    basis = execute_tool("disposition_basis", {}, context)
    assert basis["units"] == [{"unit": "个", "finished": 48, "shipped": 0, "unshipped": 48, "lots": 1}]
    assert basis["release_ready"] is False
    assert basis["blocked_lots"][0]["id"] == "F-261122-CAKE"
    assert "note" not in context["raw"]
    assert "note" not in context["finished"][0]


def test_review_flow_memo_save_export_and_stale_conflict(tmp_path, monkeypatch):
    model = ReviewModel()
    client = _setup(tmp_path, monkeypatch, model)
    sid = _sample_session(client)

    no_consent = client.post(f"/app/sessions/{sid}/review", data={"lot": "R-261121-C"})
    assert no_consent.status_code == 400
    assert "勾选确认发送范围" in no_consent.text
    assert model.plan_calls == []

    started = client.post(
        f"/app/sessions/{sid}/review",
        data={"lot": "R-261121-C", "confirm_send": "1", "config_fingerprint": _fp()},
        follow_redirects=False,
    )
    assert started.status_code == 303, started.text
    review_id = re.search(r"/app/reviews/([^/]+)", started.headers["location"]).group(1)
    page = client.get(f"/app/reviews/{review_id}")
    assert page.status_code == 200
    assert "去向未登记" in page.text
    assert "F-261122-CAKE" in page.text
    assert "处置备忘录" in page.text
    assert "工具轨迹" in page.text
    assert "断点 F-261122-CAKE · message" in page.text
    assert "48 个" in page.text
    assert model.plan_calls == ["trace_context", "breakpoints", "disposition_basis"]
    from batch_tag.app import review_task

    task = review_task.get_task(review_id.removeprefix("review-"))
    assert task is not None
    tool_entries = [item for item in task["journal"] if item["kind"].startswith("tool:")]
    assert tool_entries
    assert all(item["meta"]["tool"] == item["kind"].removeprefix("tool:") for item in tool_entries)
    assert all(item["meta"]["source_revision"] == 1 for item in tool_entries)
    assert all(item["meta"]["args"] for item in tool_entries)
    assert model.histories[0][-1]["result"]["counts"]["breakpoint_count"] == 1
    assert model.histories[1][-1]["result"]["count"] == 1
    assert "待核实：本批仍有 1 个去向断点" in page.text

    saved = client.post(
        f"/app/reviews/{review_id}/memo",
        data={"memo_body": "人工改后的处置：先阻断 F-261122-CAKE。", "expected_revision": "1"},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    page = client.get(f"/app/reviews/{review_id}?saved=1")
    assert "人工改后的处置" in page.text
    assert "处置备忘录已保存" in page.text

    stale = client.post(
        f"/app/reviews/{review_id}/memo",
        data={"memo_body": "旧页面这次编辑不能丢。", "expected_revision": "1"},
    )
    assert stale.status_code == 409
    assert "旧页面这次编辑不能丢" in stale.text
    assert "可直接再次保存" in stale.text
    current = client.get(f"/app/reviews/{review_id}")
    assert "人工改后的处置" in current.text
    assert "旧页面这次编辑不能丢" not in current.text

    markdown = client.get(f"/app/reviews/{review_id}.md")
    assert markdown.status_code == 200
    assert "人工改后的处置" in markdown.text
    assert "## 判断" in markdown.text
    assert "判断依据" in markdown.text
    assert "breakpoint:F-261122-CAKE.message" in markdown.text


class FeedbackModel(ReviewModel):
    """同一批号里按首步计数和断点工具错误改选动作。"""

    def plan_trace(self, context, history):
        self.plan_calls.append(history[-1]["tool"])
        last = history[-1]
        if last["tool"] == "trace_context":
            count = int((last.get("result") or {}).get("counts", {}).get("breakpoint_count", 0))
            if count > 0:
                return {"action": "breakpoints", "args": {}, "reason": "读到断点，读明细"}
            return {"action": "finish", "args": {}, "reason": "工具返回无断点，结束"}
        if last["tool"] == "breakpoints":
            if last.get("error"):
                return {"action": "disposition_basis", "args": {}, "reason": "断点明细读取失败，改看处置依据"}
            count = int((last.get("result") or {}).get("count", 0))
            if count > 0:
                return {"action": "disposition_basis", "args": {}, "reason": "按断点汇总处置范围"}
            return {"action": "finish", "args": {}, "reason": "工具返回无断点，结束"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}


def test_same_planner_branches_on_controlled_tool_result(monkeypatch):
    import batch_tag.app.review as review_mod

    result = result_for(seed_state(), "R-261121-C")
    real = review_mod.execute_tool
    mode = {"value": "dirty"}

    def controlled(name, args, context):
        if name == "trace_context":
            out = real(name, args, context)
            if mode["value"] == "clean":
                out["counts"] = {**out["counts"], "breakpoint_count": 0}
            return out
        if name == "breakpoints":
            if mode["value"] == "error":
                raise review_mod.ReviewError("断点清单暂时不可读")
            if mode["value"] == "clean":
                return {"items": [], "count": 0, "summary": "没有去向断点，链路已完整登记"}
        return real(name, args, context)

    monkeypatch.setattr(review_mod, "execute_tool", controlled)
    model = FeedbackModel()

    dirty = run_review(result, model, "sid", 1, "fake")
    assert dirty["tool_trace"][0]["result"]["counts"]["breakpoint_count"] > 0
    assert dirty["tool_trace"][1]["tool"] == "breakpoints"
    assert dirty["tool_trace"][2]["tool"] == "disposition_basis"

    mode["value"] = "clean"
    clean = run_review(result, model, "sid", 1, "fake")
    assert clean["tool_trace"][0]["result"]["counts"]["breakpoint_count"] == 0
    assert clean["tool_trace"][1]["tool"] == "finish"

    mode["value"] = "error"
    failed = run_review(result, model, "sid", 1, "fake")
    assert failed["tool_trace"][1]["tool"] == "breakpoints"
    assert "不可读" in failed["tool_trace"][1]["error"]
    assert failed["tool_trace"][2]["tool"] == "disposition_basis"


def test_unresolved_citation_becomes_uncertainty():
    model = InvalidCitationModel()
    review = run_review(result_for(seed_state(), "R-261121-C"), model, "sid", 1, "fake")
    assert review["judgment"]["citations"] == []
    assert any("来源未定位" in item for item in review["judgment"]["uncertainties"])


class FlakyReviewModel(ReviewModel):
    def __init__(self):
        super().__init__()
        self.failed = False

    def plan_trace(self, context, history):
        if not self.failed:
            self.failed = True
            raise ModelError("timeout", "模型请求超时")
        return super().plan_trace(context, history)


def test_web_resume_from_paused_completes_from_checkpoint(tmp_path, monkeypatch):
    model = FlakyReviewModel()
    client = _setup(tmp_path, monkeypatch, model)
    sid = _sample_session(client)
    started = client.post(
        f"/app/sessions/{sid}/review",
        data={"lot": "R-261121-C", "confirm_send": "1", "config_fingerprint": _fp()},
        follow_redirects=False,
    )
    assert started.status_code == 303
    task_url = started.headers["location"]
    assert "/app/review-tasks/" in task_url
    paused = client.get(task_url)
    assert paused.status_code == 200
    assert "复核已暂停，可恢复" in paused.text
    action = re.search(r'<form method="post" action="([^"]+/resume)">', paused.text)
    assert action is not None, "暂停页必须把恢复按钮指向 /resume"

    resumed = client.post(action.group(1), follow_redirects=False)
    assert resumed.status_code == 303
    assert "/app/reviews/" in resumed.headers["location"]
    assert model.failed is True
