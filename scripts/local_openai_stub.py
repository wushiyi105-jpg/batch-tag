"""Local OpenAI-compatible test double for UI evidence only.

It is NOT a language model. It exists solely to exercise Batch Tag's real
HTTP/model adapter, draft persistence, confirmation and revision-conflict path
without storing a production key on the evidence machine.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _fields_for(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    if "R-AI-UI-01" in text:
        fields.update({
            "raw_lot": "R-AI-UI-01",
            "raw_item": "高筋面粉",
            "raw_received_on": "2026-12-01",
            "raw_qty": "12",
            "raw_unit": "kg",
            "raw_supplier": "北仓面粉",
            "raw_note": "AI 草稿：开袋检查",
        })
    if "M-AI-UI-01" in text:
        fields.update({
            "run_id": "M-AI-UI-01",
            "run_date": "2026-12-01",
            "run_input_lot_1": "R-AI-UI-01",
            "run_input_qty_1": "10",
            "run_input_unit": "kg",
            "run_output_lot": "F-AI-UI-01",
            "run_output_item": "全麦面包",
            "run_output_qty": "40",
            "run_output_unit": "个",
            "run_note": "AI 草稿：混批记录",
        })
    if "ORD-AI-UI-01" in text:
        fields.update({
            "dispatch_finished_lot": "F-AI-UI-01",
            "dispatch_order": "ORD-AI-UI-01",
            "dispatch_customer": "青禾便利店",
            "dispatch_qty": "40",
            "dispatch_unit": "个",
            "dispatch_shipped_on": "2026-12-01",
            "dispatch_note": "AI 草稿：冷链出货",
        })
    return fields


def _review_response(system: str, payload: dict) -> dict | None:
    """Deterministic review responses for UI/flow evidence; not a model."""
    if "批次复核规划器" in system:
        history = payload.get("history") or []
        last = history[-1] if history else {}
        if last.get("tool") == "trace_context":
            count = ((last.get("result") or {}).get("counts") or {}).get("breakpoint_count", 0)
            action = "breakpoints" if count else "finish"
        elif last.get("tool") == "breakpoints":
            action = "disposition_basis"
        else:
            action = "finish"
        return {"action": action, "args": {}, "reason": f"根据 {last.get('tool')} 的真实返回继续"}
    if "批次影响判断" in system:
        context = payload.get("context") or {}
        finished = (context.get("finished") or [{}])[0]
        lot = finished.get("id", "成品")
        qty = finished.get("qty", "?")
        unit = finished.get("unit", "")
        return {
            "severity": "high",
            "categories": ["去向未登记"],
            "rationale": f"{lot} 已产出 {qty} {unit}，但出货单号为空，不能直接放行。",
            "citations": [
                {"source": f"breakpoint:{lot}.message", "label": "断点原文"},
                {"source": f"finished:{lot}.dispatch_status", "label": "成品状态"},
                {"source": "tool:1", "label": "首步摘要"},
            ],
            "uncertainties": [],
        }
    if "批次影响解释" in system:
        context = payload.get("context") or {}
        finished = (context.get("finished") or [{}])[0]
        lot = finished.get("id", "成品")
        qty = finished.get("qty", "?")
        unit = finished.get("unit", "")
        return {
            "summary": "链路能走到成品，但去向未登记；先补齐出货单号和客户，再确认是否放行。",
            "points": [
                f"受影响成品为 {lot}，产量 {qty} {unit}。",
                "当前已登记的出货去向为 0 个，断点 1 个。",
            ],
            "citations": [
                {"source": f"finished:{lot}.qty", "label": "产量"},
                {"source": "metric:去向断点", "label": "断点数"},
            ],
            "uncertainty": "",
        }
    if "批次处置备忘录" in system:
        context = payload.get("context") or {}
        finished = (context.get("finished") or [{}])[0]
        lot = finished.get("id", "成品")
        qty = finished.get("qty", "?")
        unit = finished.get("unit", "")
        raw = (context.get("raw") or {}).get("id", "原料批号")
        return {
            "title": f"{lot} 批次处置备忘录",
            "body": (
                f"一、追溯对象：{raw}，受影响成品 {lot}。\n"
                f"二、影响范围：{lot} 共 {qty} {unit}，已登记出货 0，未出货 {qty} {unit}。\n"
                "三、判断：风险高；成品已产出但去向未登记，不能直接放行。\n"
                "四、处置建议：先阻断该成品放行，补齐出货单号、客户和数量；由仓库与客服核对后再确认。\n"
                "五、待核实：出货单号、客户和实际出货数量。"
            ),
            "citations": [
                {"source": f"finished:{lot}.qty", "label": "产量"},
                {"source": "dispatch:D-261123-02.order", "label": "出货单号"},
            ],
        }
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "BatchTagLocalStub/0.0"
    log_path: Path | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            messages = payload.get("messages") or []
            system = next((m.get("content", "") for m in messages if m.get("role") == "system"), "")
            user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        except (json.JSONDecodeError, AttributeError):
            self.send_error(400, "bad json")
            return
        if "只回复 ok" in user:
            content = "ok"
        else:
            try:
                review = _review_response(system, json.loads(user))
            except (json.JSONDecodeError, AttributeError):
                review = None
            content = json.dumps(
                review if review is not None else {"fields": _fields_for(user), "missing": [], "notes": []},
                ensure_ascii=False,
            )
        body = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"user": user, "returned": json.loads(content)}, ensure_ascii=False) + "\n")

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    Handler.log_path = Path(args.log) if args.log else None
    if Handler.log_path:
        Handler.log_path.parent.mkdir(parents=True, exist_ok=True)
        Handler.log_path.write_text("", encoding="utf-8")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
