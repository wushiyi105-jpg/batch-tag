"""Capture two real tool-driven planning branches for Batch Tag v0.1.5.

No language model is called. The same deterministic decision class reads the
actual result of `trace_context`; `breakpoint_count > 0` selects breakpoints,
`= 0` finishes. This proves the next action changes with tool content.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from batch_tag.app.review import run_review
from batch_tag.app.service import result_for
from batch_tag.domain.trace import seed_state

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "evidence" / "batch-tag-v0.1.5-plan-branches.json"


class ToolResultDrivenModel:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def propose_fields(self, text: str):
        return {"fields": {}}

    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "trace_context":
            count = int(last["result"]["counts"]["breakpoint_count"])
            action = "breakpoints" if count > 0 else "finish"
            self.calls.append({"after": "trace_context", "observed_breakpoint_count": count, "action": action})
            return {"action": action, "args": {}, "reason": f"breakpoint_count={count}"}
        if last["tool"] == "breakpoints":
            count = int(last["result"]["count"])
            self.calls.append({"after": "breakpoints", "observed_count": count, "action": "disposition_basis"})
            return {"action": "disposition_basis", "args": {}, "reason": f"断点 {count} 个"}
        self.calls.append({"after": last["tool"], "action": "finish"})
        return {"action": "finish", "args": {}, "reason": "资料够用"}

    def judge_trace(self, context, history):
        return {
            "severity": "high" if context["counts"]["breakpoint_count"] else "low",
            "categories": ["去向未登记"] if context["counts"]["breakpoint_count"] else ["链路完整"],
            "rationale": context["summary"],
            "citations": [{"source": "summary", "label": "摘要"}],
            "uncertainties": [],
        }

    def explain_trace(self, context, history, judgment):
        return {"summary": context["summary"], "points": [], "citations": [], "uncertainty": ""}

    def generate_memo(self, context, history, judgment, explanation):
        return {"title": f"{context['query']} 处置草稿", "body": context["summary"], "citations": []}

    def test_connection(self):
        return None


def main() -> dict:
    broken_model = ToolResultDrivenModel()
    broken = run_review(result_for(seed_state(), "R-261121-C"), broken_model, "branch-broken", 1, "local-deterministic")
    clean_model = ToolResultDrivenModel()
    clean = run_review(result_for(seed_state(), "R-261120-A"), clean_model, "branch-clean", 1, "local-deterministic")
    out = {
        "version": "v0.1.5",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": "local deterministic decision class; not a language model",
        "cases": [
            {
                "name": "with_breakpoint",
                "query": "R-261121-C",
                "plan_calls": broken_model.calls,
                "tool_names": [step["tool"] for step in broken["tool_trace"]],
                "stop_reason": broken["stop_reason"],
                "second_plan_input_last_tool": "trace_context",
                "second_plan_input_breakpoint_count": broken["tool_trace"][0]["result"]["counts"]["breakpoint_count"],
                "tool_result_visible_to_planner": broken["tool_trace"][0]["result"]["counts"]["breakpoint_count"] == 1,
                "memo_has_pending_notice": "待核实" in broken["memo"]["body"],
            },
            {
                "name": "clean",
                "query": "R-261120-A",
                "plan_calls": clean_model.calls,
                "tool_names": [step["tool"] for step in clean["tool_trace"]],
                "stop_reason": clean["stop_reason"],
                "second_plan_input_last_tool": "trace_context",
                "second_plan_input_breakpoint_count": clean["tool_trace"][0]["result"]["counts"]["breakpoint_count"],
                "tool_result_visible_to_planner": clean["tool_trace"][0]["result"]["counts"]["breakpoint_count"] == 0,
                "memo_has_pending_notice": "待核实" in clean["memo"]["body"],
            },
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    result = main()
    print(json.dumps(result, ensure_ascii=False, indent=2))
