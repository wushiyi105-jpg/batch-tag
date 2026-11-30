"""应用用例：建立追踪工作台、追加台账、生成影响范围报告。"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from batch_tag.domain.reconcile import DomainError
from batch_tag.domain.reconcile import run as legacy_run
from batch_tag.domain.trace import (
    add_dispatch,
    add_lot,
    add_run,
    empty_state,
    report_state,
    seed_state,
    trace_state,
    validate_state,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _first_lot(state: dict[str, Any]) -> str:
    return state["raw_lots"][0]["id"] if state.get("raw_lots") else ""


def create_session(state: dict[str, Any] | None = None, query: str = "", record_id: str = "") -> dict[str, Any]:
    """新建一个工作台快照；可传种子、空白或已导入台账。"""
    current = validate_state(state if state is not None else seed_state())
    query = str(query or "").strip() or _first_lot(current)
    if not query:
        result = {
            "status": "no_record", "status_label": "空白台账",
            "title": "批次影响 · 未选择批号",
            "summary": "台账还没有原料批号；先录第一批原料，再连接混批和成品。",
            "metrics": [
                {"label": "起始原料", "value": "未录"},
                {"label": "受影响成品", "value": "0"},
                {"label": "去向断点", "value": "0"},
            ],
            "sections": [],
            "artifact": {"name": "批次影响清单.csv", "content": "raw_lot,raw_item,run_id,produced_on,finished_lot,finished_item,finished_qty,finished_unit,order,customer,dispatch_qty,shipped_on,status\n"},
            "trace": None, "rows": [], "query": "", "raw": None,
        }
    else:
        result = report_state(current, query)
    return {
        "id": record_id or uuid4().hex[:12],
        "kind": "batch-tag-session",
        "status": result["status"],
        "created_at": _now(),
        "fields": {"state": current, "revision": 1},
        "result": result,
        "summary": result["summary"],
    }


def apply_lot(state: dict[str, Any], fields: dict[str, Any]) -> dict[str, Any]:
    return add_lot(state, fields)


def apply_run(state: dict[str, Any], fields: dict[str, Any]) -> dict[str, Any]:
    return add_run(state, fields)


def apply_dispatch(state: dict[str, Any], fields: dict[str, Any], dispatch_id: str = "") -> dict[str, Any]:
    return add_dispatch(state, fields, dispatch_id)


def result_for(state: dict[str, Any], query: str) -> dict[str, Any]:
    return report_state(validate_state(state), query)


def trace_for(state: dict[str, Any], query: str) -> dict[str, Any]:
    return trace_state(validate_state(state), query)


def execute(fields: dict[str, Any]) -> dict[str, Any]:
    """v0.1.1 的 CSV 入口；保留兼容页面和旧客户端。"""
    result = legacy_run(fields)
    return {
        "id": uuid4().hex[:12],
        "kind": "batch-tag",
        "status": result.get("status", "ok"),
        "created_at": _now(),
        "fields": fields,
        "result": result,
        "summary": result.get("summary", ""),
    }


__all__ = [
    "execute", "create_session", "apply_lot", "apply_run", "apply_dispatch",
    "result_for", "trace_for", "seed_state", "empty_state", "DomainError",
]
