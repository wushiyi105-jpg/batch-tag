import re

from fastapi.testclient import TestClient

from batch_tag.app.assistant import generate_trace_draft
from batch_tag.iface import web
from batch_tag.iface.config import TRACE_TARGETS
from batch_tag.iface.settings_store import SettingsStore
from batch_tag.ports.model_client import ModelError


class TraceModel:
    def __init__(self, fields):
        self.fields = fields

    def propose_fields(self, text: str):
        assert text.strip()
        return {"fields": {k: str(v) for k, v in self.fields.items()}}

    def test_connection(self):
        return None


class FailingTraceModel:
    def propose_fields(self, text: str):
        raise ModelError("timeout", "模型请求超过 20 秒")

    def test_connection(self):
        raise ModelError("http", "Key 无效或没有权限")


RAW = {
    "raw_lot": "R-AI-01",
    "raw_item": "AI 高筋面粉",
    "raw_received_on": "2026-12-01",
    "raw_qty": "12",
    "raw_unit": "kg",
    "raw_supplier": "AI 北仓",
    "raw_note": "AI 原文备注",
}
RUN = {
    "run_id": "M-AI-01",
    "run_date": "2026-12-01",
    "run_input_lot_1": "R-AI-01",
    "run_input_qty_1": "10",
    "run_input_unit": "kg",
    "run_output_lot": "F-AI-01",
    "run_output_item": "AI 面包",
    "run_output_qty": "40",
    "run_output_unit": "个",
}
DISPATCH = {
    "dispatch_finished_lot": "F-AI-01",
    "dispatch_order": "ORD-AI-01",
    "dispatch_customer": "AI 客户",
    "dispatch_qty": "40",
    "dispatch_unit": "个",
    "dispatch_shipped_on": "2026-12-01",
}


def _setup(tmp_path, monkeypatch, model):
    store = SettingsStore(tmp_path / "settings.json")
    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", store)
    monkeypatch.setattr(web, "build_trace_model_client", lambda config: model)
    return TestClient(web.app)


def _session(client: TestClient, blank: bool = True) -> str:
    response = client.post("/app/blank" if blank else "/app/sample", follow_redirects=False)
    assert response.status_code == 303
    return response.headers["location"].split("/app/sessions/")[1].split("?")[0]


def test_generate_trace_draft_filters_each_target():
    fields = {**RAW, **RUN, **DISPATCH}
    for target, spec in TRACE_TARGETS.items():
        draft = generate_trace_draft("原文", TraceModel(fields), target, TRACE_TARGETS, "fake-model")
        assert draft["target"] == target
        assert set(draft["form_values"]) == {str(item["form"]) for item in spec["fields"] if str(item["name"]) in fields}
        assert all(item["status"] == "待确认" for item in draft["field_proposals"])


def test_generate_trace_draft_ignores_missing_from_other_targets():
    class MixedMissing(TraceModel):
        def propose_fields(self, text: str):
            return {
                "fields": {"raw_lot": "R-AI-01"},
                "missing": [
                    {"field": "run_output_qty", "reason": "不属于原料表单"},
                    {"field": "raw_item", "reason": "属于原料表单"},
                ],
            }

    draft = generate_trace_draft("原文", MixedMissing({}), "raw", TRACE_TARGETS, "fake-model")
    assert any("raw_item" in item for item in draft["missing"])
    assert not any("run_output_qty" in item for item in draft["missing"])


def test_trace_ai_draft_prefills_form_and_requires_confirmation(tmp_path, monkeypatch):
    client = _setup(tmp_path, monkeypatch, TraceModel(RAW))
    sid = _session(client)

    response = client.post(
        f"/app/sessions/{sid}/assistant",
        data={"text": "2026-12-01 收到 R-AI-01，AI 高筋面粉 12kg，AI 北仓", "target": "raw", "lot_query": ""},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    match = re.search(r"draft=([0-9a-f]+)", response.headers["location"])
    assert match
    page = client.get(f"/app/sessions/{sid}?draft={match.group(1)}")
    assert page.status_code == 200
    assert "R-AI-01" in page.text
    assert "AI 高筋面粉" in page.text
    assert "我已核对 AI 草稿字段" in page.text
    assert f'name="draft_id" value="{match.group(1)}"' in page.text

    rejected = client.post(f"/app/sessions/{sid}/lot", data={
        "base_revision": "1", "draft_id": match.group(1),
        "lot": "R-AI-01", "item": "AI 高筋面粉", "received_on": "2026-12-01",
        "qty": "12", "unit": "kg",
    })
    assert rejected.status_code == 400
    assert "勾选确认" in rejected.text

    saved = client.post(f"/app/sessions/{sid}/lot", data={
        "base_revision": "1", "draft_id": match.group(1), "confirm_ai": "1",
        "lot": "R-AI-01", "item": "AI 高筋面粉", "received_on": "2026-12-01",
        "qty": "12", "unit": "kg", "supplier": "AI 北仓",
    }, follow_redirects=False)
    assert saved.status_code == 303
    final = client.get(f"/app/sessions/{sid}?lot=R-AI-01")
    assert "R-AI-01" in final.text
    assert "AI 高筋面粉" in final.text


def test_trace_ai_draft_rejects_wrong_target_and_preserves_model_text(tmp_path, monkeypatch):
    client = _setup(tmp_path, monkeypatch, TraceModel(RAW))
    sid = _session(client)
    response = client.post(
        f"/app/sessions/{sid}/assistant",
        data={"text": "R-AI-01 原文不能丢", "target": "raw"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    draft_id = re.search(r"draft=([0-9a-f]+)", response.headers["location"]).group(1)
    wrong = client.post(f"/app/sessions/{sid}/run", data={
        "base_revision": "1", "draft_id": draft_id, "confirm_ai": "1",
        "run_id": "M-AI-01", "date": "2026-12-01", "input_lot_1": "R-AI-01",
        "input_qty_1": "1", "output_lot": "F-AI-01", "output_item": "面包", "output_qty": "1",
    })
    assert wrong.status_code == 400
    assert "类型与当前表单不一致" in wrong.text

    other_sid = _session(client)
    cross = client.post(f"/app/sessions/{other_sid}/lot", data={
        "base_revision": "1", "draft_id": draft_id, "confirm_ai": "1",
        "lot": "R-AI-01", "item": "AI 高筋面粉", "received_on": "2026-12-01",
        "qty": "12", "unit": "kg",
    })
    assert cross.status_code == 400
    assert "不属于当前工作台" in cross.text

    fail_client = _setup(tmp_path, monkeypatch, FailingTraceModel())
    failed = fail_client.post(
        f"/app/sessions/{sid}/assistant",
        data={"text": "这段失败原文要保留", "target": "run"},
    )
    assert failed.status_code == 400
    assert "这段失败原文要保留" in failed.text
    assert "模型请求超过 20 秒" in failed.text


def test_trace_ai_dispatch_flow_and_stale_revision(tmp_path, monkeypatch):
    client = _setup(tmp_path, monkeypatch, TraceModel({**RUN, **DISPATCH}))
    sid = _session(client)
    lot = client.post(f"/app/sessions/{sid}/lot", data={
        "base_revision": "1", "lot": "R-AI-01", "item": "AI 高筋面粉",
        "received_on": "2026-12-01", "qty": "12", "unit": "kg",
    }, follow_redirects=False)
    assert lot.status_code == 303
    run_draft = client.post(
        f"/app/sessions/{sid}/assistant",
        data={"text": "M-AI-01 用 R-AI-01 10kg 产出 F-AI-01 AI 面包 40 个", "target": "run", "lot_query": "R-AI-01"},
        follow_redirects=False,
    )
    assert run_draft.status_code == 303
    run_draft_id = re.search(r"draft=([0-9a-f]+)", run_draft.headers["location"]).group(1)
    run_page = client.get(run_draft.headers["location"])
    assert "M-AI-01" in run_page.text
    saved_run = client.post(f"/app/sessions/{sid}/run", data={
        "base_revision": "2", "draft_id": run_draft_id, "confirm_ai": "1", "lot_query": "R-AI-01",
        "run_id": "M-AI-01", "date": "2026-12-01", "input_lot_1": "R-AI-01",
        "input_qty_1": "10", "input_unit": "kg", "output_lot": "F-AI-01",
        "output_item": "AI 面包", "output_qty": "40", "output_unit": "个",
    }, follow_redirects=False)
    assert saved_run.status_code == 303

    dispatch_draft = client.post(
        f"/app/sessions/{sid}/assistant",
        data={"text": "F-AI-01 发给 AI 客户，ORD-AI-01，40 个，2026-12-01", "target": "dispatch", "lot_query": "R-AI-01"},
        follow_redirects=False,
    )
    assert dispatch_draft.status_code == 303
    dispatch_draft_id = re.search(r"draft=([0-9a-f]+)", dispatch_draft.headers["location"]).group(1)
    # 用旧 revision 提交 AI 草稿：必须 409，不能覆盖已经写入的混批。
    stale = client.post(f"/app/sessions/{sid}/dispatch", data={
        "base_revision": "2", "draft_id": dispatch_draft_id, "confirm_ai": "1", "lot_query": "R-AI-01",
        "finished_lot": "F-AI-01", "order": "ORD-AI-01", "customer": "AI 客户",
        "qty": "40", "unit": "个", "shipped_on": "2026-12-01",
    })
    assert stale.status_code == 409
    assert "页面已更新" in stale.text
    final = client.get(f"/app/sessions/{sid}?lot=R-AI-01")
    assert "ORD-AI-01" not in final.text

    fresh = client.post(f"/app/sessions/{sid}/dispatch", data={
        "base_revision": "3", "draft_id": dispatch_draft_id, "confirm_ai": "1", "lot_query": "R-AI-01",
        "finished_lot": "F-AI-01", "order": "ORD-AI-01", "customer": "AI 客户",
        "qty": "40", "unit": "个", "shipped_on": "2026-12-01",
    }, follow_redirects=False)
    assert fresh.status_code == 303
    final = client.get(f"/app/sessions/{sid}?lot=R-AI-01")
    assert "ORD-AI-01" in final.text
    assert "这条链路没有断点" in final.text
