"""FastAPI + Jinja 页面装配。"""
from __future__ import annotations

import csv
import io
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote
from uuid import uuid4

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from batch_tag.adapters.db import RevisionConflict, init_db, store
from batch_tag.adapters.model_api import OpenAICompatibleClient
from batch_tag.app import review_task
from batch_tag.app.assistant import generate_draft, generate_trace_draft
from batch_tag.app.review import ReviewError
from batch_tag.app.service import apply_dispatch, apply_lot, apply_run, create_session, execute, result_for, trace_for
from batch_tag.domain.reconcile import DomainError
from batch_tag.domain.trace import empty_state, outstanding, seed_state
from batch_tag.iface.config import PRODUCT, TRACE_TARGETS
from batch_tag.iface.settings_store import SettingsError, SettingsStore
from batch_tag.ports.model_client import ModelClient, ModelError

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = Path(os.getenv("BATCH_TAG_SETTINGS", str(ROOT / "data" / "settings.json")))
SLUG = PRODUCT.get("slug") or PRODUCT.get("repo") or "batch-tag"
KIND = "batch-tag-session"
settings_store = SettingsStore(SETTINGS_PATH)
TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
TEMPLATES.env.globals["config_fingerprint"] = (
    lambda: review_task.config_fingerprint(settings_store.ai_config() or {})
)
TEMPLATES.env.globals["current_destination"] = lambda: review_task.destination_label(settings_store.ai_config() or {})
TEMPLATES.env.globals["current_model"] = lambda: (settings_store.ai_config() or {}).get("model", "")
TEMPLATES.env.globals["p"] = PRODUCT
try:
    _dist_version = __import__("importlib.metadata", fromlist=["version"]).version
    PRODUCT["version"] = _dist_version(PRODUCT.get("slug") or PRODUCT["name"].lower())
except Exception:
    pass

app = FastAPI(title=PRODUCT["name"])
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
init_db()


def load_settings() -> dict[str, Any]:
    return settings_store.read()


def save_settings(display_name: str, unit: str) -> None:
    settings_store.save_profile(display_name, unit)


def build_model_client(config: dict[str, str]) -> ModelClient:
    return OpenAICompatibleClient(
        config["base_url"],
        config["model"],
        config["api_key"],
        ROOT / "prompts" / f"{SLUG}_extract.md",
    )


def build_trace_model_client(config: dict[str, str]) -> ModelClient:
    return OpenAICompatibleClient(
        config["base_url"],
        config["model"],
        config["api_key"],
        ROOT / "prompts" / f"{SLUG}_trace_extract.md",
    )


def _save_draft(text: str) -> dict[str, Any]:
    config = settings_store.ai_config()
    if config is None:
        raise SettingsError("尚未保存完整的 Base URL、模型名和 Key")
    draft = generate_draft(text, build_model_client(config), PRODUCT["fields"], config["model"])
    draft_id = uuid4().hex[:12]
    store.save("assistant-draft", "draft", draft["fields"], draft, draft_id)
    draft["draft_id"] = draft_id
    return draft


def _save_trace_draft(text: str, target: str, session_id: str) -> dict[str, Any]:
    if target not in TRACE_TARGETS:
        raise SettingsError("未知的追踪台表单类型")
    config = settings_store.ai_config()
    if config is None:
        raise SettingsError("尚未保存完整的 Base URL、模型名和 Key")
    draft = generate_trace_draft(text, build_trace_model_client(config), target, TRACE_TARGETS, config["model"])
    draft_id = uuid4().hex[:12]
    draft["draft_id"] = draft_id
    draft["session_id"] = session_id
    store.save("assistant-draft", "draft", draft["fields"], draft, draft_id)
    return draft


def _session(record_id: str) -> dict[str, Any] | None:
    rec = store.get(record_id)
    if rec is None or rec["kind"] != KIND:
        return None
    return rec


def _state(rec: dict[str, Any]) -> dict[str, Any]:
    fields = rec.get("fields") or {}
    state = fields.get("state") if isinstance(fields, dict) else None
    return state if isinstance(state, dict) else empty_state()


def _first_lot(state: dict[str, Any]) -> str:
    return state["raw_lots"][0]["id"] if state.get("raw_lots") else ""


def _session_view(request: Request, record_id: str, query: str = "", error: str = "", notice: str = "",
                  status_code: int = 200, ai_text: str = "", ai_target: str = "") -> HTMLResponse:
    rec = _session(record_id)
    if rec is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "工作台不存在"}, status_code=404)
    state = _state(rec)
    query = (query or _first_lot(state)).strip()
    trace = trace_for(state, query) if query else None
    report = result_for(state, query) if query else None
    draft = _draft_from_query(request)
    if draft is not None and draft.get("target") not in TRACE_TARGETS:
        draft = None
    return TEMPLATES.TemplateResponse(request, "session.html", {
        "rec": rec,
        "state": state,
        "trace": trace,
        "report": report,
        "outstanding": outstanding(state),
        "query": query,
        "values": {"lot": query},
        "revision": int((rec.get("fields") or {}).get("revision", 1)),
        "error": error,
        "notice": notice,
        "draft": draft,
        "draft_values": (draft or {}).get("form_values", {}),
        "draft_target": (draft or {}).get("target", ""),
        "ai": settings_store.ai_view(),
        "ai_text": ai_text,
        "ai_target": ai_target or (draft or {}).get("target", "") or "raw",
    }, status_code=status_code)


def _draft_from_query(request: Request) -> dict[str, Any] | None:
    draft_id = request.query_params.get("draft")
    if not draft_id:
        return None
    rec = store.get(draft_id)
    if rec is None or rec["kind"] != "assistant-draft":
        return None
    merged = dict(rec)
    merged.update(rec.get("result") or {})
    return merged


def _draft_values(request: Request) -> dict[str, str]:
    draft = _draft_from_query(request)
    return draft["fields"] if draft else {}


def _latest_review(session_id: str) -> dict[str, Any] | None:
    for item in store.list("batch-review", 100):
        if item.get("session_id") == session_id:
            return store.get(item["id"])
    return None


def _review_view(request: Request, rec: dict[str, Any], review: dict[str, Any] | None,
                 *, error: str = "", saved: bool = False, status_code: int = 200,
                 query: str = "") -> HTMLResponse:
    effective_query = str(query or (review or {}).get("result", {}).get("query")
                        or rec.get("result", {}).get("query") or "")
    return TEMPLATES.TemplateResponse(request, "review.html", {
        "rec": rec,
        "review": review,
        "ai": settings_store.ai_view(),
        "error": error,
        "saved": saved,
        "query": effective_query,
    }, status_code=status_code)


def _review_markdown(review: dict[str, Any]) -> str:
    result = review["result"]
    lines = [
        f"# {result['memo']['title']}",
        "",
        f"- 原工作台：`{result['session_id']}`",
        f"- 追踪批号：`{result['query']}`",
        f"- 源 revision：{result['source_revision']}",
        f"- 复核时间：{result['created_at'][:19].replace('T', ' ')}",
        f"- 模型：{result.get('model_label') or '未标注'}",
        "",
        result["memo"]["body"],
        "",
        "## 判断",
        "",
        result["judgment"]["rationale"],
        "",
    ]
    for item in result["judgment"].get("uncertainties", []):
        lines.append(f"- 待核实：{item}")
    if result["judgment"].get("citations"):
        lines += ["", "### 判断依据", ""]
        for item in result["judgment"]["citations"]:
            lines.append(f"- {item['label']}：{item['value']}（`{item['source']}`）")
    lines += ["", "## 解释", "", result["explanation"]["summary"], ""]
    for item in result["explanation"].get("points", []):
        lines.append(f"- {item}")
    if result["explanation"].get("uncertainty"):
        lines += ["", f"待核实：{result['explanation']['uncertainty']}"]
    if result["explanation"].get("citations"):
        lines += ["", "### 解释依据", ""]
        for item in result["explanation"]["citations"]:
            lines.append(f"- {item['label']}：{item['value']}（`{item['source']}`）")
    lines += ["", "## 工具轨迹", ""]
    for step in result.get("tool_trace", []):
        status = f"失败：{step['error']}" if step.get("error") else step.get("summary", "")
        lines.append(f"{step['step']}. `{step['tool']}` — {status}")
    lines += ["", f"停止原因：`{result['stop_reason']}`", ""]
    return "\n".join(lines)


def _after_action(record_id: str, request: Request, mutate: Callable[[dict[str, Any], Any], dict[str, Any]],
                  next_lot: Callable[[Any], str]) -> HTMLResponse | RedirectResponse:
    rec = _session(record_id)
    if rec is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "工作台不存在"}, status_code=404)
    form = getattr(request.state, "batch_form", None)
    if form is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "表单读取失败"}, status_code=400)
    state = _state(rec)
    current_revision = int((rec.get("fields") or {}).get("revision", 1))
    expected = int(str(form.get("base_revision") or current_revision))
    query = str(form.get("lot_query") or "").strip() or _first_lot(state)
    try:
        next_state = mutate(state, form)
    except DomainError as exc:
        return _session_view(request, record_id, query, str(exc), status_code=400)
    result = result_for(next_state, next_lot(form) or query or _first_lot(next_state))
    try:
        store.update(record_id, expected, result["status"], {"state": next_state}, result)
    except RevisionConflict as exc:
        return _session_view(request, record_id, query,
                             f"页面已更新（{exc.current}），请刷新后再提交。", status_code=409)
    except KeyError:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "工作台不存在"}, status_code=404)
    return RedirectResponse(
        f"/app/sessions/{record_id}?lot={quote(next_lot(form) or query or _first_lot(next_state))}",
        status_code=303,
    )


async def _form(request: Request) -> Any:
    form = await request.form()
    request.state.batch_form = form
    return form


def _ai_confirmation_error(request: Request, expected_target: str, session_id: str) -> str:
    form = getattr(request.state, "batch_form", None)
    if form is None:
        return "表单读取失败"
    draft_id = str(form.get("draft_id") or "").strip()
    if not draft_id:
        return ""
    rec = store.get(draft_id)
    if rec is None or rec["kind"] != "assistant-draft":
        return "AI 草稿不存在；请重新生成后再提交。"
    payload = rec.get("result") or {}
    if payload.get("session_id") != session_id:
        return "AI 草稿不属于当前工作台；请重新生成。"
    if payload.get("target") != expected_target:
        return "AI 草稿类型与当前表单不一致；请重新带入。"
    if str(form.get("confirm_ai") or "") != "1":
        return "请先核对 AI 草稿字段，并勾选确认后再保存。"
    return ""


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    state = seed_state()
    sample = result_for(state, "R-261120-A")
    return TEMPLATES.TemplateResponse(request, "landing.html", {"sample": sample, "outstanding": outstanding(state)})


@app.get("/app", response_class=HTMLResponse)
def workbench(request: Request):
    session_id = request.query_params.get("session", "").strip()
    if session_id:
        return _session_view(request, session_id, request.query_params.get("lot", ""))
    state = seed_state()
    sample = result_for(state, "R-261120-A")
    return TEMPLATES.TemplateResponse(request, "workbench.html", {
        "sample": sample,
        "outstanding": outstanding(state),
        "records": store.list(KIND, 6),
        "draft": _draft_from_query(request),
        "values": _draft_values(request),
        "error": None,
    })


@app.post("/app/sample")
async def sample_session(request: Request):
    data = create_session(seed_state())
    store.save(KIND, data["status"], data["fields"], data["result"], data["id"])
    return RedirectResponse(f"/app/sessions/{data['id']}?lot={quote(data['result']['query'])}", status_code=303)


@app.post("/app/blank")
async def blank_session(request: Request):
    data = create_session(empty_state())
    store.save(KIND, data["status"], data["fields"], data["result"], data["id"])
    return RedirectResponse(f"/app/sessions/{data['id']}", status_code=303)


@app.get("/app/sessions/{record_id}", response_class=HTMLResponse)
def session_page(request: Request, record_id: str):
    return _session_view(request, record_id, request.query_params.get("lot", ""))


@app.post("/app/sessions/{record_id}/assistant")
async def session_assistant(request: Request, record_id: str, text: str = Form(""), target: str = Form("raw"),
                            lot_query: str = Form("")):
    if _session(record_id) is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "工作台不存在"}, status_code=404)
    try:
        draft = _save_trace_draft(text, target, record_id)
    except SettingsError as exc:
        return _session_view(request, record_id, lot_query, str(exc), status_code=400, ai_text=text, ai_target=target)
    except ModelError as exc:
        return _session_view(request, record_id, lot_query, exc.message, status_code=400, ai_text=text, ai_target=target)
    suffix = f"&draft={draft['draft_id']}"
    if lot_query.strip():
        suffix = f"?lot={quote(lot_query.strip())}{suffix}"
    else:
        suffix = f"?{suffix.lstrip('&')}"
    return RedirectResponse(f"/app/sessions/{record_id}{suffix}", status_code=303)


@app.post("/app/sessions/{record_id}/trace")
async def trace_session(request: Request, record_id: str):
    form = await request.form()
    rec = _session(record_id)
    if rec is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "工作台不存在"}, status_code=404)
    query = str(form.get("lot") or "").strip()
    if not query:
        return _session_view(request, record_id, "", "请选择一个原料批号", status_code=400)
    return RedirectResponse(f"/app/sessions/{record_id}?lot={quote(query)}", status_code=303)


@app.post("/app/sessions/{record_id}/lot")
async def add_lot_route(request: Request, record_id: str):
    await _form(request)
    confirmation_error = _ai_confirmation_error(request, "raw", record_id)
    if confirmation_error:
        return _session_view(request, record_id, "", confirmation_error, status_code=400)
    return _after_action(record_id, request, lambda state, form: apply_lot(state, dict(form)),
                         lambda form: str(form.get("lot") or ""))


@app.post("/app/sessions/{record_id}/run")
async def add_run_route(request: Request, record_id: str):
    await _form(request)
    confirmation_error = _ai_confirmation_error(request, "run", record_id)
    if confirmation_error:
        return _session_view(request, record_id, "", confirmation_error, status_code=400)
    return _after_action(record_id, request, lambda state, form: apply_run(state, dict(form)),
                         lambda form: str(form.get("lot_query") or ""))


@app.post("/app/sessions/{record_id}/dispatch")
async def add_dispatch_route(request: Request, record_id: str):
    await _form(request)
    confirmation_error = _ai_confirmation_error(request, "dispatch", record_id)
    if confirmation_error:
        return _session_view(request, record_id, "", confirmation_error, status_code=400)
    return _after_action(record_id, request,
                         lambda state, form: apply_dispatch(state, dict(form), str(form.get("dispatch_id") or "")),
                         lambda form: str(form.get("lot_query") or ""))


@app.get("/app/sessions/{record_id}/review", response_class=HTMLResponse)
def review_page(request: Request, record_id: str):
    rec = _session(record_id)
    if rec is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "工作台不存在"}, status_code=404)
    existing = None if request.query_params.get("new") == "1" else _latest_review(record_id)
    query = (request.query_params.get("lot") or rec.get("result", {}).get("query")
             or _first_lot(_state(rec))).strip()
    if existing is None and not query:
        return _review_view(request, rec, None, error="先录原料批号，再发起 AI 复核。", status_code=400)
    return _review_view(request, rec, existing, query=query)


@app.post("/app/sessions/{record_id}/review")
def review_run(request: Request, record_id: str, confirm_send: str = Form(""), lot: str = Form(""), config_fingerprint: str = Form("")):
    rec = _session(record_id)
    if rec is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "工作台不存在"}, status_code=404)
    if confirm_send != "1":
        return _review_view(request, rec, None, error="请先勾选确认发送范围，再让模型复核。", status_code=400)
    config = settings_store.ai_config()
    if config is None or config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开确认页后再发送。", status_code=409)
    if config is None:
        return _review_view(
            request, rec, None,
            error="尚未保存完整的 Base URL、模型名和 Key；请先到模型设置，或继续手工核对。",
        )
    state = _state(rec)
    query = (lot or rec.get("result", {}).get("query") or _first_lot(state)).strip()
    if not query:
        return _review_view(request, rec, None, error="先录原料批号，再发起 AI 复核。", status_code=400)
    try:
        source_revision = int((rec.get("fields") or {}).get("revision", 1))
        token = f"{record_id}:{source_revision}:{query}"
        task = review_task.new_task(rec, config, f"review:{token}", str(source_revision))
        task["options"] = {"query": query}
        task["source_revision"] = source_revision
        task, _created = review_task.create_task(task)
        if task["status"] != "done":
            task = _drive_task(task, rec, config)
        if task["status"] != "done":
            return RedirectResponse(f"/app/review-tasks/{task['task_id']}", status_code=303)
        return RedirectResponse(f"/app/reviews/{_save_completed_review(task)}", status_code=303)
    except (ModelError, ReviewError, DomainError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        return _review_view(request, rec, None, error=message, status_code=400)


def _drive_task(state: dict[str, Any], rec: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    def save(st: dict[str, Any], expected: int) -> None:
        review_task.save_task(st, expected)

    query = str(state.get("options", {}).get("query") or "")
    st = _state(rec)
    run = {"id": state["run_id"], "result": result_for(st, query), "fields": rec.get("fields") or {}}
    state = review_task.drive(state, run, build_trace_model_client(config), config, save)
    if state["status"] == "done" and not state.get("review_id"):
        _save_completed_review(state)
        return state
    expected = int(state["version"])
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return state


def _save_completed_review(state: dict[str, Any]) -> str:
    if state.get("review_id"):
        return str(state["review_id"])
    review = dict(state.get("result") or {})
    review_id = f"review-{state['task_id']}"
    store.save(
        "batch-review", "draft",
        {"source_record_id": state["run_id"], "revision": 1},
        review, review_id,
    )
    expected = int(state["version"])
    state["version"] = expected + 1
    state["review_id"] = review_id
    review_task.save_task(state, expected)
    return review_id


@app.get("/app/review-tasks/{task_id}", response_class=HTMLResponse)
def review_task_page(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return PlainTextResponse("复核任务不存在", status_code=404)
    return TEMPLATES.TemplateResponse(request, "review_task.html", {"task": state})


@app.post("/app/review-tasks/{task_id}/advance")
def review_task_advance(task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    rec = _session(str(state["run_id"]))
    config = settings_store.ai_config()
    if rec is None or config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    if state["status"] in ("paused", "failed"):
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
        state = review_task.get_task(task_id) or state
    try:
        state = _drive_task(state, rec, config)
    except review_task.TaskConflict:
        state = review_task.get_task(task_id) or state
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/cancel")
def review_task_cancel(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None and state["status"] in ("running", "paused", "failed"):
        try:
            review_task.cancel_task(state, int(state["version"]))
        except review_task.TaskConflict:
            pass
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/reconfirm")
def review_task_reconfirm(task_id: str, config_fingerprint: str = Form("")):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] != "config_changed":
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开任务页后再确认。", status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["config_fingerprint"] = review_task.config_fingerprint(config)
    state["destination"] = review_task.destination_label(config)
    state["model_label"] = config["model"]
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    state["last_error"] = ""
    review_task.save_task(state, expected)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/resume")
def review_task_resume(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None:
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
    return review_task_advance(task_id)


@app.get("/app/reviews/{review_id}.md", response_class=PlainTextResponse)
def review_markdown(review_id: str):
    review = store.get(review_id)
    if review is None or review["kind"] != "batch-review":
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    return PlainTextResponse(_review_markdown(review), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{review_id}.md"'})


@app.get("/app/reviews/{review_id}", response_class=HTMLResponse)
def review_detail(request: Request, review_id: str, saved: int = 0):
    review = store.get(review_id)
    if review is None or review["kind"] != "batch-review":
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    rec = _session(str(review["result"].get("session_id", "")))
    if rec is None:
        return PlainTextResponse("原工作台不存在", status_code=404)
    return _review_view(request, rec, review, saved=bool(saved))


@app.post("/app/reviews/{review_id}/memo")
def save_memo(request: Request, review_id: str, memo_body: str = Form(""), expected_revision: int = Form(...)):
    review = store.get(review_id)
    if review is None or review["kind"] != "batch-review":
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    body = memo_body.strip()
    if not body:
        return PlainTextResponse("处置备忘录不能为空", status_code=400)
    result = review["result"]
    result["memo"]["body"] = body[:6000]
    result["memo"]["edited_at"] = datetime.now(timezone.utc).isoformat()
    result["revision"] = int(result.get("revision", 1)) + 1
    try:
        store.update(review_id, expected_revision, "draft", review["fields"], result)
    except RevisionConflict as exc:
        current = store.get(review_id)
        if current is None or current["kind"] != "batch-review":
            return PlainTextResponse("AI 复核记录不存在", status_code=404)
        rec = _session(str(current["result"].get("session_id", "")))
        if rec is None:
            return PlainTextResponse("原工作台不存在", status_code=404)
        # 不覆盖已保存版本；把本次编辑挂回当前 revision，用户可直接再次保存。
        current["result"]["memo"]["body"] = body[:6000]
        return _review_view(
            request, rec, current,
            error=f"{exc}；你刚才的编辑已保留，可直接再次保存。",
            status_code=409,
        )
    return RedirectResponse(f"/app/reviews/{review_id}?saved=1", status_code=303)


@app.get("/app/sessions/{record_id}/report", response_class=HTMLResponse)
def report_page(request: Request, record_id: str):
    rec = _session(record_id)
    if rec is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "工作台不存在"}, status_code=404)
    state = _state(rec)
    query = (request.query_params.get("lot") or _first_lot(state)).strip()
    if not query:
        return _session_view(request, record_id, "", "先录原料批号，才有影响范围。", status_code=400)
    result = result_for(state, query)
    return TEMPLATES.TemplateResponse(request, "report.html", {
        "rec": rec, "result": result, "report": result, "trace": result.get("trace"),
        "query": query, "revision": int((rec.get("fields") or {}).get("revision", 1)),
    })


@app.get("/app/sessions/{record_id}/report.csv", response_class=PlainTextResponse)
def report_csv(request: Request, record_id: str):
    rec = _session(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    state = _state(rec)
    query = request.query_params.get("lot") or _first_lot(state)
    if not query:
        return PlainTextResponse("记录没有原料批号", status_code=400)
    result = result_for(state, query)
    return PlainTextResponse(result["artifact"]["content"], media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}-batch-impact.csv"'})


@app.get("/app/sessions/{record_id}/report.md", response_class=PlainTextResponse)
def report_md(request: Request, record_id: str):
    rec = _session(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    state = _state(rec)
    query = request.query_params.get("lot") or _first_lot(state)
    if not query:
        return PlainTextResponse("记录没有原料批号", status_code=400)
    result = result_for(state, query)
    return PlainTextResponse(_markdown(result), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}-batch-impact.md"'})


@app.get("/app/records", response_class=HTMLResponse)
def record_list(request: Request):
    sessions = store.list(KIND, 30)
    legacy = store.list("batch-tag", 30)
    for item in sessions:
        item["href"] = f"/app/sessions/{item['id']}"
        item["kind"] = "session"
    for item in legacy:
        item["href"] = f"/app/records/{item['id']}"
        item["kind"] = "legacy"
    records = sorted(sessions + legacy, key=lambda item: item["created_at"], reverse=True)[:40]
    return TEMPLATES.TemplateResponse(request, "list.html", {"records": records})


@app.get("/app/records/{record_id}.md", response_class=PlainTextResponse)
def export_md(record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    return PlainTextResponse(_markdown(rec["result"]), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}.md"'})


@app.get("/app/records/{record_id}.csv", response_class=PlainTextResponse)
def export_csv(record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    content = rec["result"].get("artifact", {}).get("content", "")
    if not content:
        rows = [{"label": m["label"], "value": m["value"]} for m in rec["result"].get("metrics", [])]
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=["label", "value"])
        w.writeheader()
        w.writerows(rows)
        content = out.getvalue()
    return PlainTextResponse(content, media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}.csv"'})


@app.get("/app/records/{record_id}", response_class=HTMLResponse)
def record_detail(request: Request, record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return TEMPLATES.TemplateResponse(request, "not_found.html", {"message": "记录不存在"}, status_code=404)
    if rec["kind"] == KIND:
        return RedirectResponse(f"/app/sessions/{record_id}", status_code=303)
    return TEMPLATES.TemplateResponse(request, "record.html", {"rec": rec})


@app.post("/app/run")
async def run_legacy(request: Request):
    form = await request.form()
    fields: dict[str, Any] = {}
    for item in PRODUCT["fields"]:
        name = item["name"]
        if item.get("type") == "file":
            upload = form.get(name)
            filename = "" if isinstance(upload, str) else getattr(upload, "filename", "")
            if filename:
                fields[name] = {"filename": filename, "size": 0}
            else:
                fields[name] = ""
        else:
            fields[name] = str(form.get(name, ""))
    try:
        data = execute(fields)
        store.save("batch-tag", data["status"], data["fields"], data["result"], data["id"])
    except DomainError as exc:
        return TEMPLATES.TemplateResponse(request, "workbench.html", {
            "sample": result_for(seed_state(), "R-261120-A"), "outstanding": outstanding(seed_state()),
            "records": store.list(KIND, 6), "draft": None, "values": fields, "error": str(exc),
        }, status_code=400)
    return RedirectResponse(f"/app/records/{data['id']}", status_code=303)


def _markdown(result: dict[str, Any]) -> str:
    lines = [f"# {result['title']}", "", result["summary"], ""]
    for m in result.get("metrics", []):
        lines.append(f"- **{m['label']}**：{m['value']}")
    for section in result.get("sections", []):
        lines += ["", f"## {section['heading']}"]
        if section.get("type") == "table":
            lines.append("| " + " | ".join(section["columns"]) + " |")
            lines.append("| " + " | ".join("---" for _ in section["columns"]) + " |")
            for row in section["rows"]:
                lines.append("| " + " | ".join(str(v) for v in row) + " |")
        elif section.get("type") == "list":
            for item in section.get("items", []):
                lines.append(f"- {item}")
        else:
            lines.append(section.get("text", ""))
    return "\n".join(lines) + "\n"


@app.get("/app/assistant")
def assistant_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "text": "", "proposal": None, "draft_id": "", "error": ""})


@app.post("/app/assistant")
def assistant_run(request: Request, text: str = Form("")):
    ai = settings_store.ai_view()
    try:
        draft = _save_draft(text)
    except SettingsError as exc:
        return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": ai, "text": text, "proposal": None, "draft_id": "", "error": str(exc)})
    except ModelError as exc:
        return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": ai, "text": text, "proposal": None, "draft_id": "", "error": exc.message})
    return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": ai, "text": text, "proposal": draft, "draft_id": draft["draft_id"], "error": ""})


@app.get("/app/me", response_class=HTMLResponse)
def me(request: Request):
    return TEMPLATES.TemplateResponse(request, "me.html", {"settings": load_settings()})


@app.get("/app/settings")
def settings_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "settings.html", {"p": PRODUCT, "settings": load_settings(), "ai": settings_store.ai_view()})


@app.post("/app/settings")
def save_profile(display_name: str = Form("本机用户"), unit: str = Form("件")):
    save_settings(display_name, unit)
    return RedirectResponse("/app/settings", status_code=303)


@app.get("/app/settings/ai")
def ai_settings_page(request: Request, saved: int = 0):
    return TEMPLATES.TemplateResponse(request, "settings_ai.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "error": "", "saved": bool(saved)})


@app.post("/app/settings/ai")
def save_ai(base_url: str = Form(""), model: str = Form(""), api_key: str = Form("")):
    settings_store.save_ai(base_url, model, api_key)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/test")
def test_ai(request: Request):
    config = settings_store.ai_config()
    if config is None:
        return TEMPLATES.TemplateResponse(request, "settings_ai.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "error": "先保存 Base URL、模型名和 Key，再测试", "saved": False})
    try:
        build_model_client(config).test_connection()
    except (ModelError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        settings_store.mark_test(False, message)
        return TEMPLATES.TemplateResponse(request, "settings_ai.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "error": message, "saved": False})
    settings_store.mark_test(True)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/delete-key")
def delete_ai_key():
    settings_store.delete_key()
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "help.html", {})



