"""AI 批次复核：判断、解释、处置草稿，以及读取工具结果的有限规划。

模型只读应用层整理过的批号、混批、成品和去向摘要。数量、断点和可放行范围
由领域层计算；工具不接受任意 SQL、文件路径或未登记动作。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from batch_tag.ports.model_client import ModelClient, ModelError

MAX_STEPS = 5
MAX_TEXT = 6000
ALLOWED_TOOLS = {
    "trace_context": "读取当前批号的流向摘要、状态、断点数和成品数；无参数。",
    "impact_edges": "读取混批、成品和出货节点；无参数。",
    "breakpoints": "读取去向断点、涉及批号和建议补录动作；无参数。",
    "disposition_basis": "按成品批次汇总产量、已出货、未出货、客户和可放行范围；无参数。",
}


class ReviewError(ValueError):
    """用户可读的复核失败；页面保留原工作台并给手填/重试入口。"""


class Citation(BaseModel):
    source: str = Field(default="", max_length=100)
    label: str = Field(default="", max_length=160)
    value: str = Field(default="", max_length=240)


class Judgment(BaseModel):
    severity: Literal["none", "low", "medium", "high"]
    categories: list[str] = Field(default_factory=list, max_length=8)
    rationale: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainties: list[str] = Field(default_factory=list, max_length=8)


class Explanation(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    points: list[str] = Field(default_factory=list, max_length=8)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainty: str = Field(default="", max_length=600)


class Memo(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=MAX_TEXT)
    citations: list[Citation] = Field(default_factory=list, max_length=12)


class PlanDecision(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=600)


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _display_number(value: float) -> int | float:
    return int(value) if value.is_integer() else round(value, 2)


def _raw_view(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    return {
        "id": str(raw.get("id", "")),
        "item": str(raw.get("item", "")),
        "supplier": str(raw.get("supplier", ""))[:200],
        "received_on": str(raw.get("received_on", "")),
        "qty": _display_number(_number(raw.get("qty"))),
        "unit": str(raw.get("unit", "")),
    }


def _dispatch_view(dispatch: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(dispatch.get("id", "")),
        "finished_lot": str(dispatch.get("finished_lot", "")),
        "order": str(dispatch.get("order", "")),
        "customer": str(dispatch.get("customer", ""))[:200],
        "qty": _display_number(_number(dispatch.get("qty"))),
        "unit": str(dispatch.get("unit", "")),
        "shipped_on": str(dispatch.get("shipped_on", "")),
    }


def _finished_view(finished: dict[str, Any]) -> dict[str, Any]:
    dispatches = [_dispatch_view(line) for line in finished.get("dispatches", [])]
    registered = [line for line in dispatches if line["order"]]
    return {
        "id": str(finished.get("id", "")),
        "item": str(finished.get("item", "")),
        "qty": _display_number(_number(finished.get("qty"))),
        "unit": str(finished.get("unit", "")),
        "run_id": str(finished.get("run_id", "")),
        "produced_on": str(finished.get("produced_on", "")),
        "dispatch_status": str(finished.get("dispatch_status", "")),
        "status_label": str(finished.get("status_label", "")),
        "dispatch_count": len(dispatches),
        "registered_count": len(registered),
        "blank_count": len(dispatches) - len(registered),
        "dispatched_qty": _display_number(sum(_number(line["qty"]) for line in registered)),
        "customers": sorted({line["customer"] for line in registered if line["customer"]}),
        "orders": sorted({line["order"] for line in registered if line["order"]}),
        "dispatches": dispatches,
    }


def build_context(result: dict[str, Any], *, include_notes: bool = False) -> dict[str, Any]:
    """只发送复核所需的业务字段；备注、Key、设置和原始表单不进模型。"""
    trace = result.get("trace") or {}
    raw = _raw_view(trace.get("raw"))
    runs = []
    for run in trace.get("runs", []):
        runs.append(
            {
                "id": str(run.get("id", "")),
                "date": str(run.get("date", "")),
                "inputs": [
                    {
                        "lot": str(item.get("lot", "")),
                        "qty": _display_number(_number(item.get("qty"))),
                        "unit": str(item.get("unit", "")),
                    }
                    for item in run.get("inputs", [])
                ],
                "output_lot": str(run.get("output_lot", "")),
                "output_item": str(run.get("output_item", "")),
                "output_qty": _display_number(_number(run.get("output_qty"))),
                "output_unit": str(run.get("output_unit", "")),
            }
        )
    finished = [_finished_view(item) for item in trace.get("finished", [])]
    dispatches = [_dispatch_view(line) for line in trace.get("dispatches", [])]
    breakpoints = [
        {
            "kind": str(item.get("kind", "")),
            "lot": str(item.get("lot", "")),
            "message": str(item.get("message", ""))[:500],
            "action": str(item.get("action", ""))[:300],
        }
        for item in trace.get("breakpoints", [])
    ]
    metrics = [
        {"label": str(item.get("label", "")), "value": str(item.get("value", ""))} for item in result.get("metrics", [])
    ]
    context = {
        "query": str(result.get("query", "")),
        "title": str(result.get("title", "批次影响")),
        "status": str(result.get("status", "")),
        "status_label": str(result.get("status_label", "")),
        "summary": str(result.get("summary", ""))[:2000],
        "raw": raw,
        "runs": runs,
        "finished": finished,
        "dispatches": dispatches,
        "breakpoints": breakpoints,
        "metrics": metrics,
        "counts": {
            "run_count": len(runs),
            "finished_count": len(finished),
            "dispatch_count": len(dispatches),
            "registered_dispatch_count": sum(1 for line in dispatches if line["order"]),
            "blank_dispatch_count": sum(1 for line in dispatches if not line["order"]),
            "breakpoint_count": len(breakpoints),
        },
        "allowed_tools": ALLOWED_TOOLS,
        "notes_included": include_notes,
    }
    return context


def _tool_trace_context(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    return {
        "summary": context["summary"],
        "status": context["status"],
        "status_label": context["status_label"],
        "counts": counts,
        "metrics": context["metrics"],
        "raw": context["raw"],
        "quick_summary": (
            f"批号 {context['query']}：{counts['finished_count']} 个成品，{counts['breakpoint_count']} 个去向断点。"
        ),
    }


def _tool_impact_edges(context: dict[str, Any]) -> dict[str, Any]:
    return {
        "runs": context["runs"],
        "finished": context["finished"],
        "count": len(context["finished"]),
        "summary": f"{len(context['runs'])} 次混批，{len(context['finished'])} 个受影响成品。",
    }


def _tool_breakpoints(context: dict[str, Any]) -> dict[str, Any]:
    items = context["breakpoints"]
    return {
        "items": items,
        "count": len(items),
        "summary": f"{len(items)} 个去向断点" if items else "没有去向断点，链路已完整登记",
    }


def _disposition_basis(context: dict[str, Any]) -> dict[str, Any]:
    units: dict[str, dict[str, Any]] = {}
    ready: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    customers: set[str] = set()
    orders: set[str] = set()
    for finished in context["finished"]:
        qty = _number(finished["qty"])
        shipped = min(qty, sum(_number(line["qty"]) for line in finished["dispatches"] if line["order"]))
        unshipped = max(0.0, qty - shipped)
        unit = finished["unit"]
        bucket = units.setdefault(
            unit,
            {
                "unit": unit,
                "finished": 0.0,
                "shipped": 0.0,
                "unshipped": 0.0,
                "lots": 0,
            },
        )
        bucket["finished"] += qty
        bucket["shipped"] += shipped
        bucket["unshipped"] += unshipped
        bucket["lots"] += 1
        customers.update(finished["customers"])
        orders.update(finished["orders"])
        item = {
            "id": finished["id"],
            "item": finished["item"],
            "qty": finished["qty"],
            "unit": unit,
            "shipped": _display_number(shipped),
            "unshipped": _display_number(unshipped),
            "dispatch_status": finished["dispatch_status"],
            "status_label": finished["status_label"],
        }
        if finished["dispatch_status"] == "complete":
            ready.append(item)
        else:
            blocked.append(item)
    unit_rows = []
    for bucket in sorted(units.values(), key=lambda item: item["unit"]):
        unit_rows.append(
            {
                "unit": bucket["unit"],
                "finished": _display_number(bucket["finished"]),
                "shipped": _display_number(bucket["shipped"]),
                "unshipped": _display_number(bucket["unshipped"]),
                "lots": bucket["lots"],
            }
        )
    breakpoint_lots = sorted({item["lot"] for item in context["breakpoints"]})
    release_ready = bool(ready) and not context["breakpoints"] and not blocked
    summary = f"可放行成品 {len(ready)} 个，待补断点成品 {len(blocked)} 个，去向断点 {len(context['breakpoints'])} 个。"
    return {
        "units": unit_rows,
        "ready_lots": ready,
        "blocked_lots": blocked,
        "customers": sorted(customers),
        "orders": sorted(orders),
        "breakpoint_lots": breakpoint_lots,
        "release_ready": release_ready,
        "summary": summary,
        "note": "产量、已出货、未出货由领域层按成品批次计算；模型只解释和起草处置建议。",
    }


def execute_tool(name: str, args: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    if name not in ALLOWED_TOOLS:
        raise ReviewError(f"未登记的工具：{name}")
    if not isinstance(args, dict):
        raise ReviewError("工具参数必须是对象")
    if name == "trace_context":
        return _tool_trace_context(context)
    if name == "impact_edges":
        return _tool_impact_edges(context)
    if name == "breakpoints":
        return _tool_breakpoints(context)
    if name == "disposition_basis":
        return _disposition_basis(context)
    raise ReviewError(f"未登记的工具：{name}")


def _resolve_source(context: dict[str, Any], history: list[dict[str, Any]], source: str) -> tuple[str, str] | None:
    source = source.strip()
    if source == "summary":
        return "批次摘要", context["summary"]
    if source.startswith("metric:"):
        label = source.split(":", 1)[1]
        metric = next((item for item in context["metrics"] if item["label"] == label), None)
        if metric is None:
            return None
        return f"指标 · {label}", metric["value"]
    if source.startswith("raw:"):
        field = source.split(":", 1)[1]
        if field not in context["raw"]:
            return None
        return f"原料 {context['raw'].get('id', '')} · {field}", str(context["raw"][field])
    if source.startswith("run:"):
        parts = source.split(".", 1)
        if len(parts) != 2:
            return None
        run_id = parts[0].split(":", 1)[1]
        field = parts[1]
        run = next((item for item in context["runs"] if item["id"] == run_id), None)
        if run is None or field not in run:
            return None
        return f"混批 {run_id} · {field}", str(run[field])
    if source.startswith("finished:"):
        parts = source.split(".", 1)
        if len(parts) != 2:
            return None
        lot = parts[0].split(":", 1)[1]
        field = parts[1]
        finished = next((item for item in context["finished"] if item["id"] == lot), None)
        if finished is None or field not in finished:
            return None
        return f"成品 {lot} · {field}", str(finished[field])
    if source.startswith("dispatch:"):
        parts = source.split(".", 1)
        if len(parts) != 2:
            return None
        dispatch_id = parts[0].split(":", 1)[1]
        field = parts[1]
        dispatch = next((item for item in context["dispatches"] if item["id"] == dispatch_id), None)
        if dispatch is None or field not in dispatch:
            return None
        return f"出货 {dispatch_id} · {field}", str(dispatch[field])
    if source.startswith("breakpoint:"):
        parts = source.split(".", 1)
        if len(parts) != 2:
            return None
        lot = parts[0].split(":", 1)[1]
        field = parts[1]
        breakpoint = next((item for item in context["breakpoints"] if item["lot"] == lot), None)
        if breakpoint is None or field not in breakpoint:
            return None
        return f"断点 {lot} · {field}", str(breakpoint[field])
    if source.startswith("tool:"):
        try:
            step_no = int(source.split(":", 1)[1])
        except ValueError:
            return None
        step = next((item for item in history if int(item.get("step", 0)) == step_no), None)
        if step is None or step.get("error"):
            return None
        return f"工具 {step['tool']} 第 {step_no} 步", str(step.get("summary") or "")[:200]
    return None


def _normalize_citations(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    raw: list[Citation],
) -> tuple[list[dict[str, str]], list[str]]:
    citations: list[dict[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for citation in raw:
        source = citation.source.strip()
        if not source or source in seen:
            continue
        resolved = _resolve_source(context, history, source)
        if resolved is None:
            dropped.append(source)
            continue
        label, value = resolved
        citations.append({"source": source, "label": label, "value": value})
        seen.add(source)
    return citations, dropped


def _parse_judgment(payload: dict[str, Any], context: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        judgment = Judgment.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型判断字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, judgment.citations)
    uncertainties = [str(item)[:400] for item in judgment.uncertainties] + [f"来源未定位：{item}" for item in dropped]
    breakpoint_count = int(context["counts"]["breakpoint_count"])
    if breakpoint_count and not any("断点" in item for item in uncertainties):
        uncertainties.append(f"{breakpoint_count} 个去向断点尚未补齐，相关成品未计入可放行范围")
    return {
        "severity": judgment.severity,
        "categories": [str(item)[:60] for item in judgment.categories],
        "rationale": judgment.rationale,
        "citations": citations,
        "uncertainties": uncertainties,
    }


def _parse_explanation(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        explanation = Explanation.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型解释字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, explanation.citations)
    uncertainty = explanation.uncertainty
    if dropped:
        uncertainty = (uncertainty + "；" if uncertainty else "") + f"来源未定位：{', '.join(dropped)}"
    breakpoint_count = int(context["counts"]["breakpoint_count"])
    if breakpoint_count and "断点" not in uncertainty:
        uncertainty = (uncertainty + "；" if uncertainty else "") + f"{breakpoint_count} 个去向断点尚未补齐"
    return {
        "summary": explanation.summary,
        "points": [str(item)[:500] for item in explanation.points],
        "citations": citations,
        "uncertainty": uncertainty,
    }


def _parse_memo(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        memo = Memo.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型生成字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, memo.citations)
    body = memo.body.strip()
    if not body:
        raise ReviewError("模型没有生成可保存的处置备忘录")
    breakpoint_count = int(context["counts"]["breakpoint_count"])
    pending_notice = ""
    if breakpoint_count:
        pending_notice = (
            f"待核实：本批仍有 {breakpoint_count} 个去向断点未补齐，相关成品未计入可放行范围；请补齐后再确认处置。"
        )
        if pending_notice not in body:
            body = (body[: MAX_TEXT - len(pending_notice) - 2].rstrip() + "\n\n" + pending_notice).strip()
    return {
        "title": memo.title,
        "body": body,
        "citations": citations,
        "dropped_sources": dropped,
        "pending_notice": pending_notice,
        "saved_at": "",
        "edited_at": "",
    }


def run_review(
    result: dict[str, Any],
    client: ModelClient,
    session_id: str,
    source_revision: int = 1,
    model_label: str = "",
    *,
    include_notes: bool = False,
    tool_executor: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    tool_call = tool_executor or execute_tool

    context = build_context(result, include_notes=include_notes)
    first = tool_call("trace_context", {}, context)
    history: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "trace_context",
            "args": {},
            "summary": first["quick_summary"],
            "result": first,
        }
    ]
    stop_reason = "step_limit"
    for step_no in range(2, MAX_STEPS + 1):
        try:
            raw = client.plan_trace(context, history)
            decision = PlanDecision.model_validate(raw)
        except ModelError:
            raise
        except ValidationError:
            stop_reason = "invalid_action"
            break
        if decision.action == "finish":
            stop_reason = "finished"
            history.append(
                {
                    "step": step_no,
                    "tool": "finish",
                    "args": {},
                    "summary": decision.reason or "模型判断资料已足够，结束规划",
                    "result": {},
                }
            )
            break
        key = (decision.action, json.dumps(decision.args, ensure_ascii=False, sort_keys=True))
        if any(
            item["tool"] == decision.action
            and json.dumps(item.get("args", {}), ensure_ascii=False, sort_keys=True) == key[1]
            for item in history
        ):
            stop_reason = "duplicate_action"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": "重复调用同一工具和参数，已停止",
                    "summary": "重复动作，已停止",
                }
            )
            break
        try:
            tool_result = tool_call(decision.action, decision.args, context)
        except ReviewError as exc:
            stop_reason = "tool_error"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": str(exc),
                    "summary": f"工具失败：{exc}",
                }
            )
            continue
        history.append(
            {
                "step": step_no,
                "tool": decision.action,
                "args": decision.args,
                "summary": str(tool_result.get("summary") or "工具返回结果"),
                "result": tool_result,
            }
        )
        stop_reason = "max_steps"
    if stop_reason == "step_limit":
        stop_reason = "max_steps"

    judgment = _parse_judgment(client.judge_trace(context, history), context, history)
    explanation = _parse_explanation(client.explain_trace(context, history, judgment), context, history)
    memo = _parse_memo(client.generate_memo(context, history, judgment, explanation), context, history)
    severity_label = {
        "none": "无风险",
        "low": "低",
        "medium": "中",
        "high": "高",
    }.get(judgment["severity"], judgment["severity"])
    return {
        "mode": "trace-review",
        "session_id": session_id,
        "query": context["query"],
        "title": f"批次复核 · {context['query']}",
        "status": context["status"],
        "status_label": context["status_label"],
        "source_revision": int(source_revision),
        "breakpoint_count": int(context["counts"]["breakpoint_count"]),
        "revision": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_label": model_label,
        "sent_scope": {
            "include_notes": include_notes,
            "fields": "批号、物料、数量、单位、混批、成品、出货单号、客户、断点和指标",
            "excluded": "备注、供应商原文、模型 Key、设置和原始表单",
        },
        "judgment": judgment,
        "explanation": explanation,
        "memo": memo,
        "tool_trace": history,
        "stop_reason": stop_reason,
        "severity_label": severity_label,
        "summary": f"{severity_label} · {judgment['rationale'][:80]}",
    }


__all__ = [
    "ALLOWED_TOOLS",
    "Citation",
    "Explanation",
    "Judgment",
    "Memo",
    "PlanDecision",
    "ReviewError",
    "build_context",
    "execute_tool",
    "run_review",
]
