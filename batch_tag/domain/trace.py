"""批次流向领域模型：原料批次、混批、成品与出货去向。

这个文件只做纯计算：不依赖 Web、数据库或模型。页面、CLI、测试和导出共用同一份结果。
"""
from __future__ import annotations

import copy
import csv
import io
from datetime import date
from typing import Any
from uuid import uuid4

from ._base import DomainError

STATUS_LABELS = {
    "verified": "已核实",
    "partial": "部分记录",
    "no_record": "未登记",
}


def _text(value: Any, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise DomainError(f"{label}为空")
    return text


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _number(value: Any, label: str, *, positive: bool = True, allow_zero: bool = False) -> int | float:
    text = "" if value is None else str(value).strip()
    if text == "":
        raise DomainError(f"{label}为空")
    try:
        number = float(text)
    except ValueError as exc:
        raise DomainError(f"{label}不是数字：{text}") from exc
    if positive and number <= 0:
        raise DomainError(f"{label}必须大于 0")
    if allow_zero and number < 0:
        raise DomainError(f"{label}不能为负数")
    return int(number) if number.is_integer() else number


def _date(value: Any, label: str, *, required: bool = True) -> str:
    text = str(value or "").strip()
    if not text:
        if required:
            raise DomainError(f"{label}为空")
        return ""
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise DomainError(f"{label}必须是 YYYY-MM-DD：{text}") from exc
    return text


def empty_state() -> dict[str, list[dict[str, Any]]]:
    return {"raw_lots": [], "runs": [], "finished_lots": [], "dispatches": []}


def seed_state() -> dict[str, list[dict[str, Any]]]:
    """三个原料批次、两次混批、两个成品、两个去向（其中一个待补）。"""
    state = {
        "raw_lots": [
            {
                "id": "R-261120-A",
                "item": "高筋面粉",
                "supplier": "北仓面粉",
                "received_on": "2026-11-20",
                "qty": 25,
                "unit": "kg",
                "note": "开袋 18 kg 投入 M-261122-01",
            },
            {
                "id": "R-261120-B",
                "item": "发酵黄油",
                "supplier": "牧场冷链",
                "received_on": "2026-11-20",
                "qty": 12,
                "unit": "kg",
                "note": "开袋 6 kg 投入 M-261122-01",
            },
            {
                "id": "R-261121-C",
                "item": "细砂糖",
                "supplier": "南仓糖业",
                "received_on": "2026-11-21",
                "qty": 20,
                "unit": "kg",
                "note": "开袋 14 kg 投入 M-261122-02",
            },
        ],
        "runs": [
            {
                "id": "M-261122-01",
                "date": "2026-11-22",
                "inputs": [
                    {"lot": "R-261120-A", "qty": 18, "unit": "kg"},
                    {"lot": "R-261120-B", "qty": 6, "unit": "kg"},
                ],
                "output_lot": "F-261122-BREAD",
                "output_item": "全麦面包",
                "output_qty": 96,
                "output_unit": "个",
                "note": "一次混批；成品待出货",
            },
            {
                "id": "M-261122-02",
                "date": "2026-11-22",
                "inputs": [{"lot": "R-261121-C", "qty": 14, "unit": "kg"}],
                "output_lot": "F-261122-CAKE",
                "output_item": "黄油蛋糕",
                "output_qty": 48,
                "output_unit": "个",
                "note": "二次混批；去向单待补",
            },
        ],
        "finished_lots": [
            {
                "id": "F-261122-BREAD",
                "item": "全麦面包",
                "produced_on": "2026-11-22",
                "run_id": "M-261122-01",
                "qty": 96,
                "unit": "个",
            },
            {
                "id": "F-261122-CAKE",
                "item": "黄油蛋糕",
                "produced_on": "2026-11-22",
                "run_id": "M-261122-02",
                "qty": 48,
                "unit": "个",
            },
        ],
        "dispatches": [
            {
                "id": "D-261123-01",
                "finished_lot": "F-261122-BREAD",
                "order": "ORD-1001",
                "customer": "青禾便利店",
                "qty": 80,
                "unit": "个",
                "shipped_on": "2026-11-23",
                "note": "冷链配送；余 16 个待补单",
            },
            {
                "id": "D-261123-02",
                "finished_lot": "F-261122-CAKE",
                "order": "",
                "customer": "",
                "qty": 0,
                "unit": "个",
                "shipped_on": "",
                "note": "去向未登记，待补出货单",
            },
        ],
    }
    return validate_state(state)


def _ids(items: list[dict[str, Any]], label: str) -> set[str]:
    seen: set[str] = set()
    for item in items:
        item_id = str(item.get("id") or "").strip()
        if not item_id:
            raise DomainError(f"{label}存在空 ID")
        if item_id in seen:
            raise DomainError(f"{label}批号重复：{item_id}")
        seen.add(item_id)
    return seen


def validate_state(payload: Any) -> dict[str, list[dict[str, Any]]]:
    """校验并整理状态；所有写入都先经过这里。"""
    if not isinstance(payload, dict):
        raise DomainError("台账格式不正确")
    state = copy.deepcopy(payload)
    for key in ("raw_lots", "runs", "finished_lots", "dispatches"):
        if not isinstance(state.get(key), list):
            raise DomainError(f"{key} 必须是列表")
    raw_ids = _ids(state["raw_lots"], "原料批次")
    finished_ids = _ids(state["finished_lots"], "成品批次")
    _ids(state["runs"], "混批")
    _ids(state["dispatches"], "出货记录")
    for raw in state["raw_lots"]:
        raw["item"] = _text(raw.get("item"), f"原料 {raw['id']} 的物料")
        raw["received_on"] = _date(raw.get("received_on"), f"原料 {raw['id']} 的接收日期")
        raw["qty"] = _number(raw.get("qty"), f"原料 {raw['id']} 的数量")
        raw["unit"] = _text(raw.get("unit") or "kg", f"原料 {raw['id']} 的单位")
    for finished in state["finished_lots"]:
        finished["item"] = _text(finished.get("item"), f"成品 {finished['id']} 的品名")
        finished["produced_on"] = _date(finished.get("produced_on"), f"成品 {finished['id']} 的生产日期")
        finished["qty"] = _number(finished.get("qty"), f"成品 {finished['id']} 的产量")
        finished["unit"] = _text(finished.get("unit") or "个", f"成品 {finished['id']} 的单位")
    run_ids = {str(r["id"]) for r in state["runs"]}
    output_ids: set[str] = set()
    for run in state["runs"]:
        run["date"] = _date(run.get("date"), f"混批 {run['id']} 的日期")
        run["output_lot"] = _text(run.get("output_lot"), f"混批 {run['id']} 的成品批号")
        if run["output_lot"] in output_ids:
            raise DomainError(f"成品批号被多次产出：{run['output_lot']}")
        output_ids.add(run["output_lot"])
        if run["output_lot"] not in finished_ids:
            raise DomainError(f"混批 {run['id']} 指向未建档的成品：{run['output_lot']}")
        if run.get("output_qty") is not None:
            run["output_qty"] = _number(run.get("output_qty"), f"混批 {run['id']} 的产量")
        if run.get("output_item"):
            run["output_item"] = str(run["output_item"]).strip()
        inputs = run.get("inputs")
        if not isinstance(inputs, list) or not inputs:
            raise DomainError(f"混批 {run['id']} 没有投入批次")
        for item in inputs:
            if not isinstance(item, dict):
                raise DomainError(f"混批 {run['id']} 的投入格式不正确")
            lot = _text(item.get("lot"), f"混批 {run['id']} 的投入批号")
            if lot not in raw_ids and lot not in finished_ids:
                raise DomainError(f"混批 {run['id']} 引用了未知批号：{lot}")
            if lot == run["output_lot"]:
                raise DomainError(f"混批 {run['id']} 的投入和产出不能是同一批号")
            item["lot"] = lot
            item["qty"] = _number(item.get("qty"), f"混批 {run['id']} 中 {lot} 的投入量")
            item["unit"] = _text(item.get("unit") or "kg", f"混批 {run['id']} 中 {lot} 的单位")
    for finished in state["finished_lots"]:
        if finished.get("run_id") and str(finished["run_id"]) not in run_ids:
            raise DomainError(f"成品 {finished['id']} 引用了未知混批：{finished['run_id']}")
    for dispatch in state["dispatches"]:
        dispatch["finished_lot"] = _text(dispatch.get("finished_lot"), f"出货 {dispatch['id']} 的成品批号")
        if dispatch["finished_lot"] not in finished_ids:
            raise DomainError(f"出货 {dispatch['id']} 指向未建档的成品：{dispatch['finished_lot']}")
        dispatch["order"] = _optional_text(dispatch.get("order"))
        dispatch["customer"] = _optional_text(dispatch.get("customer"))
        dispatch["note"] = _optional_text(dispatch.get("note"))
        dispatch["shipped_on"] = _date(dispatch.get("shipped_on"), f"出货 {dispatch['id']} 的日期", required=False)
        dispatch["unit"] = _text(dispatch.get("unit") or "个", f"出货 {dispatch['id']} 的单位")
        dispatch["qty"] = _number(
            dispatch.get("qty", 0 if not dispatch["order"] else ""),
            f"出货 {dispatch['id']} 的数量",
            positive=bool(dispatch["order"]),
            allow_zero=not dispatch["order"],
        )
    return state


def add_lot(state: dict[str, Any], fields: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    next_state = copy.deepcopy(state)
    lot_id = _text(fields.get("lot"), "原料批号")
    if lot_id in {item["id"] for item in next_state["raw_lots"]}:
        raise DomainError(f"原料批号重复：{lot_id}")
    if lot_id in {item["id"] for item in next_state["finished_lots"]}:
        raise DomainError(f"原料批号与成品批号冲突：{lot_id}")
    next_state["raw_lots"].append({
        "id": lot_id,
        "item": _text(fields.get("item"), "物料"),
        "supplier": _optional_text(fields.get("supplier")),
        "received_on": _date(fields.get("received_on"), "接收日期"),
        "qty": _number(fields.get("qty"), "数量"),
        "unit": _text(fields.get("unit") or "kg", "单位"),
        "note": _optional_text(fields.get("note")),
    })
    return validate_state(next_state)


def add_run(state: dict[str, Any], fields: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    next_state = copy.deepcopy(state)
    run_id = _text(fields.get("run_id"), "混批号")
    if run_id in {item["id"] for item in next_state["runs"]}:
        raise DomainError(f"混批号重复：{run_id}")
    output_lot = _text(fields.get("output_lot"), "成品批号")
    if output_lot in {item["id"] for item in next_state["raw_lots"]}:
        raise DomainError(f"成品批号与原料批号冲突：{output_lot}")
    if output_lot in {item["id"] for item in next_state["finished_lots"]}:
        raise DomainError(f"成品批号已建档：{output_lot}")
    input_one = _text(fields.get("input_lot_1"), "第一投入批号")
    input_qty_one = _number(fields.get("input_qty_1"), "第一投入量")
    inputs = [{"lot": input_one, "qty": input_qty_one, "unit": _text(fields.get("input_unit") or "kg", "投入单位")}]
    input_two = _optional_text(fields.get("input_lot_2"))
    if input_two:
        inputs.append({
            "lot": input_two,
            "qty": _number(fields.get("input_qty_2"), "第二投入量"),
            "unit": _text(fields.get("input_unit") or "kg", "投入单位"),
        })
    known = {item["id"] for item in next_state["raw_lots"]} | {item["id"] for item in next_state["finished_lots"]}
    for item in inputs:
        if item["lot"] not in known:
            raise DomainError(f"投入批号不在台账：{item['lot']}")
    output_qty = _number(fields.get("output_qty"), "成品产量")
    output_item = _text(fields.get("output_item"), "成品品名")
    output_unit = _text(fields.get("output_unit") or "个", "成品单位")
    run_date = _date(fields.get("date"), "混批日期")
    next_state["runs"].append({
        "id": run_id,
        "date": run_date,
        "inputs": inputs,
        "output_lot": output_lot,
        "output_item": output_item,
        "output_qty": output_qty,
        "output_unit": output_unit,
        "note": _optional_text(fields.get("note")),
    })
    next_state["finished_lots"].append({
        "id": output_lot,
        "item": output_item,
        "produced_on": run_date,
        "run_id": run_id,
        "qty": output_qty,
        "unit": output_unit,
    })
    return validate_state(next_state)


def add_dispatch(state: dict[str, Any], fields: dict[str, Any], dispatch_id: str = "") -> dict[str, list[dict[str, Any]]]:
    next_state = copy.deepcopy(state)
    existing_id = _optional_text(dispatch_id)
    order = _optional_text(fields.get("order"))
    finished_lot = _text(fields.get("finished_lot"), "成品批号")
    if finished_lot not in {item["id"] for item in next_state["finished_lots"]}:
        raise DomainError(f"成品批号不在台账：{finished_lot}")
    payload = {
        "finished_lot": finished_lot,
        "order": order,
        "customer": _optional_text(fields.get("customer")),
        "qty": _number(fields.get("qty") or (0 if not order else ""), "出货数量", positive=bool(order), allow_zero=not order),
        "unit": _text(fields.get("unit") or "个", "出货单位"),
        "shipped_on": _date(fields.get("shipped_on"), "出货日期", required=False),
        "note": _optional_text(fields.get("note")),
    }
    if existing_id:
        found = next((item for item in next_state["dispatches"] if item["id"] == existing_id), None)
        if found is None:
            raise DomainError(f"出货记录不存在：{existing_id}")
        found.update(payload)
    else:
        new_id = _text(fields.get("dispatch_id") or f"D-{uuid4().hex[:6].upper()}", "出货记录号")
        if new_id in {item["id"] for item in next_state["dispatches"]}:
            raise DomainError(f"出货记录号重复：{new_id}")
        payload["id"] = new_id
        next_state["dispatches"].append(payload)
    return validate_state(next_state)


def _raw_lookup(state: dict[str, Any], query: str) -> dict[str, Any] | None:
    return next((item for item in state["raw_lots"] if item["id"] == query), None)


def trace_state(state: dict[str, Any], query: str) -> dict[str, Any]:
    """从一个原料批号沿生产边向下追，返回流向树、断点和状态。"""
    state = validate_state(state)
    query = str(query or "").strip()
    if not query:
        raise DomainError("要追的原料批号为空")
    raw = _raw_lookup(state, query)
    if raw is None:
        return {
            "query": query, "raw": None, "runs": [], "finished": [], "dispatches": [],
            "breakpoints": [{"kind": "unknown", "lot": query, "message": "批号不在原料台账，显示未知。",
                             "action": "先录原料批号，再追流向。"}],
            "status": "no_record", "status_label": STATUS_LABELS["no_record"],
            "summary": f"批号 {query} 不在原料台账，显示未知。",
            "metrics": [
                {"label": "查询批号", "value": query},
                {"label": "受影响成品", "value": "0", "tone": "bad"},
                {"label": "去向断点", "value": "1", "tone": "bad"},
            ],
        }
    runs_by_input: dict[str, list[dict[str, Any]]] = {}
    for run in state["runs"]:
        for item in run["inputs"]:
            runs_by_input.setdefault(item["lot"], []).append(run)
    finished_by_id = {item["id"]: item for item in state["finished_lots"]}
    dispatches_by_finished: dict[str, list[dict[str, Any]]] = {}
    for dispatch in state["dispatches"]:
        dispatches_by_finished.setdefault(dispatch["finished_lot"], []).append(dispatch)
    visited_lots = {query}
    visited_runs: set[str] = set()
    queue = [query]
    reached_runs: list[dict[str, Any]] = []
    reached_finished_ids: list[str] = []
    while queue:
        lot = queue.pop(0)
        for run in runs_by_input.get(lot, []):
            if run["id"] in visited_runs:
                continue
            visited_runs.add(run["id"])
            reached_runs.append(run)
            output_lot = run["output_lot"]
            if output_lot not in visited_lots:
                visited_lots.add(output_lot)
                reached_finished_ids.append(output_lot)
                queue.append(output_lot)
    finished_rows: list[dict[str, Any]] = []
    dispatch_rows: list[dict[str, Any]] = []
    breakpoints: list[dict[str, Any]] = []
    for lot_id in reached_finished_ids:
        finished = finished_by_id.get(lot_id)
        if finished is None:
            continue
        lines = dispatches_by_finished.get(lot_id, [])
        complete_lines = [line for line in lines if line["order"]]
        for line in lines:
            dispatch_rows.append(line)
        if not lines:
            state_label = "去向未登记"
            status = "missing"
            breakpoints.append({"kind": "missing_dispatch", "lot": lot_id,
                                "message": f"{lot_id} {finished['item']} 没有出货记录。",
                                "action": "补登记成品去向。"})
        elif len(complete_lines) == len(lines):
            state_label = "已登记"
            status = "complete"
        else:
            state_label = "部分登记"
            status = "partial"
            for line in lines:
                if not line["order"]:
                    breakpoints.append({"kind": "blank_order", "lot": lot_id,
                                        "message": f"{lot_id} {finished['item']} 的出货单号为空（{line['id']}）。",
                                        "action": "补出货单号和客户。"})
        finished_rows.append({
            "id": lot_id, "item": finished["item"], "qty": finished["qty"], "unit": finished["unit"],
            "run_id": finished.get("run_id", ""), "produced_on": finished["produced_on"],
            "dispatch_status": status, "status_label": state_label,
            "dispatches": lines,
        })
    if not reached_runs:
        status = "no_record"
        breakpoints = [{"kind": "no_run", "lot": query,
                        "message": "原料已登记，但没有生产关联；成品去向未知。",
                        "action": "登记一次混批和成品批号。"}]
    elif breakpoints:
        status = "partial"
    else:
        status = "verified"
    if not reached_runs:
        summary = "原料已登记，但没有生产关联；成品去向未知。"
    else:
        summary = f"{len(finished_rows)} 个成品批号受影响，{len(breakpoints)} 个去向断点。"
    registered = sum(1 for line in dispatch_rows if line["order"])
    metrics = [
        {"label": "起始原料", "value": raw["item"]},
        {"label": "受影响成品", "value": str(len(finished_rows)), "tone": "good" if finished_rows else "bad"},
        {"label": "出货去向", "value": f"{registered} 已登记 · {len(dispatch_rows) - registered} 待补",
         "tone": "bad" if len(dispatch_rows) > registered or not dispatch_rows else "good"},
        {"label": "去向断点", "value": str(len(breakpoints)), "tone": "bad" if breakpoints else "good"},
    ]
    return {
        "query": query,
        "raw": raw,
        "runs": reached_runs,
        "finished": finished_rows,
        "dispatches": dispatch_rows,
        "breakpoints": breakpoints,
        "status": status,
        "status_label": STATUS_LABELS[status],
        "summary": summary,
        "metrics": metrics,
    }


def report_state(state: dict[str, Any], query: str) -> dict[str, Any]:
    """生成可下载的影响范围报告，页面与 CSV/Markdown 共用这份数据。"""
    trace = trace_state(state, query)
    rows: list[list[Any]] = []
    if trace["finished"]:
        for finished in trace["finished"]:
            lines = finished["dispatches"]
            if not lines:
                rows.append([trace["query"], (trace["raw"] or {}).get("item", ""), "", "", finished["id"],
                             finished["item"], finished["qty"], finished["unit"], "", "", "", "", "去向未登记"])
            for line in lines:
                rows.append([
                    trace["query"], (trace["raw"] or {}).get("item", ""),
                    finished.get("run_id", ""), finished["produced_on"], finished["id"], finished["item"],
                    finished["qty"], finished["unit"], line["order"] or "（空）", line["customer"] or "（空）",
                    line["qty"], line["shipped_on"] or "（空）",
                    "已登记" if line["order"] else "去向未登记",
                ])
    else:
        rows.append([trace["query"], (trace["raw"] or {}).get("item", ""), "", "", "", "", "", "", "", "", "", "",
                     "未找到成品"])
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["raw_lot", "raw_item", "run_id", "produced_on", "finished_lot", "finished_item",
                     "finished_qty", "finished_unit", "order", "customer", "dispatch_qty", "shipped_on", "status"])
    writer.writerows(rows)
    sections = [
        {"heading": "成品与去向", "type": "table",
         "columns": ["成品批号", "成品", "产量", "混批", "出货单", "客户", "出货数量", "日期", "状态"],
         "rows": [[r[4], r[5], f"{r[6]} {r[7]}", r[2], r[8], r[9], f"{r[10]} {r[7]}", r[11], r[12]] for r in rows]},
        {"heading": "断点与补录", "type": "list",
         "items": [f"{item['lot']}：{item['message']} {item['action']}" for item in trace["breakpoints"]] or ["没有断点。"]},
    ]
    return {
        "status": trace["status"],
        "status_label": trace["status_label"],
        "title": f"批次影响 · {trace['query']}",
        "summary": trace["summary"],
        "metrics": trace["metrics"],
        "sections": sections,
        "artifact": {"name": "批次影响清单.csv", "content": out.getvalue()},
        "trace": trace,
        "rows": rows,
        "query": trace["query"],
        "raw": trace["raw"],
    }


def outstanding(state: dict[str, Any]) -> dict[str, Any]:
    """工作台顶部要看的待补事项。"""
    state = validate_state(state)
    linked_raw = {item["lot"] for run in state["runs"] for item in run["inputs"]}
    unlinked = [item for item in state["raw_lots"] if item["id"] not in linked_raw]
    missing_finished = []
    blank_dispatches = []
    for finished in state["finished_lots"]:
        lines = [d for d in state["dispatches"] if d["finished_lot"] == finished["id"] and d["order"]]
        if not lines:
            missing_finished.append(finished)
    for dispatch in state["dispatches"]:
        if not dispatch["order"]:
            blank_dispatches.append(dispatch)
    return {
        "raw_lots": len(state["raw_lots"]),
        "runs": len(state["runs"]),
        "finished_lots": len(state["finished_lots"]),
        "dispatches": len(state["dispatches"]),
        "unlinked_raw": unlinked,
        "missing_finished": missing_finished,
        "blank_dispatches": blank_dispatches,
    }


def state_from_fields(fields: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """兼容 v0.1.1 的 CSV 输入入口；新工作台不依赖它。"""
    lots_text = str(fields.get("lots", "")).strip()
    links_text = str(fields.get("links", "")).strip()
    shipments_text = str(fields.get("shipments", "")).strip()
    if not lots_text:
        raise DomainError("批次表为空")
    reader = csv.DictReader(io.StringIO(lots_text))
    rows = list(reader)
    raw_lots = []
    finished_lots = []
    for row in rows:
        lot = _text(row.get("lot"), "批次表的 lot")
        item = _text(row.get("item"), f"批次 {lot} 的物料")
        day = _date(row.get("date"), f"批次 {lot} 的日期")
        if lot.startswith("F-"):
            finished_lots.append({"id": lot, "item": item, "produced_on": day, "run_id": "", "qty": 1, "unit": "件"})
        else:
            raw_lots.append({"id": lot, "item": item, "supplier": "", "received_on": day, "qty": 1, "unit": "件", "note": ""})
    runs = []
    if links_text:
        for index, row in enumerate(csv.DictReader(io.StringIO(links_text)), start=1):
            source = _text(row.get("from_lot"), "生产关联的 from_lot")
            target = _text(row.get("to_lot"), "生产关联的 to_lot")
            if source.startswith("F-"):
                continue
            runs.append({"id": f"M-{index:02d}", "date": "2026-01-01", "inputs": [{"lot": source, "qty": 1, "unit": "件"}],
                         "output_lot": target, "output_item": next((f["item"] for f in finished_lots if f["id"] == target), target),
                         "output_qty": 1, "output_unit": "件", "note": "旧版 CSV 兼容"})
    dispatches = []
    if shipments_text:
        for index, row in enumerate(csv.DictReader(io.StringIO(shipments_text)), start=1):
            lot = _text(row.get("lot"), "成品去向的 lot")
            dispatches.append({"id": f"D-{index:02d}", "finished_lot": lot, "order": _optional_text(row.get("order")),
                               "customer": "", "qty": _number(row.get("qty") or 0, "出货数量", positive=False, allow_zero=True),
                               "unit": "件", "shipped_on": "", "note": "旧版 CSV 兼容"})
    state = {"raw_lots": raw_lots, "runs": runs, "finished_lots": finished_lots, "dispatches": dispatches}
    return validate_state(state)
