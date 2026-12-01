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


class Handler(BaseHTTPRequestHandler):
    server_version = "BatchTagLocalStub/0.0"
    log_path: Path | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            messages = payload.get("messages") or []
            user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        except (json.JSONDecodeError, AttributeError):
            self.send_error(400, "bad json")
            return
        if "只回复 ok" in user:
            content = "ok"
        else:
            content = json.dumps({"fields": _fields_for(user), "missing": [], "notes": []}, ensure_ascii=False)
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
