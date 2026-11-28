"""批号上下游追踪：有向关系、断点与影响范围。"""
from __future__ import annotations

from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section


def run(fields: dict[str, Any]) -> dict[str, Any]:
    query = str(fields.get("lot", "")).strip()
    if not query:
        raise DomainError("要追的原料批号为空")
    lots = rows(str(fields.get("lots", "")), ("lot", "item", "date"), "批次表")
    links = rows(str(fields.get("links", "")), ("from_lot", "to_lot"), "生产关联")
    ships = rows(str(fields.get("shipments", "")), ("lot", "order", "qty"), "成品去向")
    names = {r["lot"]: r["item"] for r in lots}
    if query not in names:
        raise DomainError(f"批号不在批次表：{query}")
    graph: dict[str, list[str]] = {}
    for row in links:
        if row["from_lot"] not in names or row["to_lot"] not in names:
            raise DomainError(f"关联引用了未知批号：{row['from_lot']} → {row['to_lot']}")
        graph.setdefault(row["from_lot"], []).append(row["to_lot"])
    reached: list[str] = []
    stack = [query]
    while stack:
        cur = stack.pop()
        for nxt in graph.get(cur, []):
            if nxt not in reached:
                reached.append(nxt)
                stack.append(nxt)
    shipped = {r["lot"] for r in ships}
    missing = [lot for lot in reached if lot not in shipped]
    rows_out = [[query, names[query], "原料", "起点"]]
    for lot in reached:
        rows_out.append([lot, names[lot], "成品", "已出货" if lot in shipped else "去向未登记"])
    status = "partial" if missing else "ok"
    summary = f"{len(reached)} 个成品批号受影响，{len(missing)} 个去向待补。"
    sections = [
        table_section("上下游流向", ["批次", "物料", "类型", "去向"], rows_out),
        list_section("断点", [f"{lot} {names[lot]}：没有出货记录，需要补去向" for lot in missing] or ["没有断点。"]),
    ]
    return finish(status, f"批次影响 · {len(reached)} 个成品", summary,
                  [{"label": "查询批号", "value": query}, {"label": "受影响成品", "value": str(len(reached))},
                   {"label": "去向断点", "value": str(len(missing)), "tone": "bad" if missing else "good"}],
                  sections, "批次影响清单.csv", ["lot", "item", "type", "destination"], rows_out)
