"""领域出口：新追踪模型、兼容旧 CSV 入口与本地助手规则。"""
from __future__ import annotations

from typing import Any

from ._base import DomainError
from .engine import run as legacy_run
from .trace import (
    add_dispatch,
    add_lot,
    add_run,
    empty_state,
    outstanding,
    report_state,
    seed_state,
    state_from_fields,
    trace_state,
    validate_state,
)


def run(fields: dict[str, Any]) -> dict[str, Any]:
    """v0.1.1 的 CSV 入口保留给旧客户端和兼容测试。"""
    return legacy_run(fields)


def assistant_proposal(text: str) -> dict[str, Any]:
    text = text.strip()
    if not text:
        return {"fields": {}, "notes": ["没有收到说明；请粘贴原始文本或直接手填。"], "source": "本地规则"}
    return {
        "fields": {"lot": text},
        "notes": ["只把原文放进「要追的原料批号」；其余字段需人工确认。", "未配置模型时也能继续手填。"],
        "source": "本地规则",
    }


__all__ = [
    "DomainError", "run", "assistant_proposal", "add_dispatch", "add_lot", "add_run",
    "empty_state", "outstanding", "report_state", "seed_state", "state_from_fields",
    "trace_state", "validate_state",
]
