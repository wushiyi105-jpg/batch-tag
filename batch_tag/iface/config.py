"""产品配置：文案、字段、样例和主题只在这里改。"""

from typing import Any

PRODUCT: dict[str, Any] = {
  "name": "Batch Tag",
  "scope": "local",
  "slug": "batch-tag",
  "pkg": "batch_tag",
  "cn": "批次流向",
  "kicker": "原料批号影响清单",
  "headline": "一个批号，追到它去过的每一箱。",
  "deck": "登记原料、混批、成品和出货去向；从一个原料批号向下追，断点单独列出，补录后报告立即刷新。",
  "action": "追踪影响范围",
  "steps": [
    "录原料和成品",
    "登记混批关联",
    "追批号查断点",
    "导出影响范围"
  ],
  "fields": [
    {
      "name": "lot",
      "label": "要追的原料批号",
      "rows": 1,
      "placeholder": "L-A"
    },
    {
      "name": "lots",
      "label": "批次表（lot,item,date）",
      "rows": 5
    },
    {
      "name": "links",
      "label": "生产关联（from_lot,to_lot）",
      "rows": 5
    },
    {
      "name": "shipments",
      "label": "成品去向（lot,order,qty）",
      "rows": 5
    }
  ],
  "sample": {
    "lot": "L-A",
    "lots": "lot,item,date\nL-A,面粉,2026-11-20\nL-B,黄油,2026-11-21\nL-C,糖,2026-11-21\nF-1,成品面包,2026-11-22\nF-2,成品吐司,2026-11-22",
    "links": "from_lot,to_lot\nL-A,F-1\nL-B,F-1\nL-C,F-2",
    "shipments": "lot,order,qty\nF-1,ORD-1,120"
  },
  "theme": {
    "bg": "#f3f0ea",
    "surface": "#fffdf8",
    "ink": "#24302b",
    "muted": "#6d766f",
    "line": "#d8d2c6",
    "accent": "#b23a2f",
    "accent2": "#386b55",
    "radius": "6px",
    "font": "system-ui, sans-serif",
    "serif": "Georgia, serif"
  },
  "layout": "tree",
}

# 新版追踪台三张写入表单的 AI 字段白名单。name 是模型侧键名，form 是对应表单字段。
TRACE_TARGETS: dict[str, dict[str, Any]] = {
  "raw": {
    "label": "原料批号",
    "fields": [
      {"name": "raw_lot", "label": "原料批号", "form": "lot", "hint": "R-YYYYMMDD-A"},
      {"name": "raw_item", "label": "物料", "form": "item", "hint": "高筋面粉"},
      {"name": "raw_received_on", "label": "接收日期", "form": "received_on", "hint": "YYYY-MM-DD"},
      {"name": "raw_qty", "label": "数量", "form": "qty", "hint": "25"},
      {"name": "raw_unit", "label": "单位", "form": "unit", "hint": "kg"},
      {"name": "raw_supplier", "label": "供应商", "form": "supplier", "hint": "北仓面粉"},
      {"name": "raw_note", "label": "备注", "form": "note", "hint": "开袋、冷链或异常"},
    ],
  },
  "run": {
    "label": "混批关联",
    "fields": [
      {"name": "run_id", "label": "混批号", "form": "run_id", "hint": "M-YYYYMMDD-01"},
      {"name": "run_date", "label": "混批日期", "form": "date", "hint": "YYYY-MM-DD"},
      {"name": "run_input_lot_1", "label": "投入批号 1", "form": "input_lot_1", "hint": "R-..."},
      {"name": "run_input_qty_1", "label": "投入量 1", "form": "input_qty_1", "hint": "18"},
      {"name": "run_input_lot_2", "label": "投入批号 2（可选）", "form": "input_lot_2", "hint": "R-..."},
      {"name": "run_input_qty_2", "label": "投入量 2（可选）", "form": "input_qty_2", "hint": "6"},
      {"name": "run_input_unit", "label": "投入单位", "form": "input_unit", "hint": "kg"},
      {"name": "run_output_lot", "label": "成品批号", "form": "output_lot", "hint": "F-..."},
      {"name": "run_output_item", "label": "成品品名", "form": "output_item", "hint": "全麦面包"},
      {"name": "run_output_qty", "label": "产量", "form": "output_qty", "hint": "96"},
      {"name": "run_output_unit", "label": "成品单位", "form": "output_unit", "hint": "个"},
      {"name": "run_note", "label": "备注", "form": "note", "hint": "混批批次或损耗说明"},
    ],
  },
  "dispatch": {
    "label": "成品去向",
    "fields": [
      {"name": "dispatch_finished_lot", "label": "成品批号", "form": "finished_lot", "hint": "F-..."},
      {"name": "dispatch_order", "label": "出货单号（可空）", "form": "order", "hint": "ORD-1001"},
      {"name": "dispatch_customer", "label": "客户", "form": "customer", "hint": "青禾便利店"},
      {"name": "dispatch_qty", "label": "数量", "form": "qty", "hint": "80"},
      {"name": "dispatch_shipped_on", "label": "出货日期", "form": "shipped_on", "hint": "YYYY-MM-DD"},
      {"name": "dispatch_unit", "label": "单位", "form": "unit", "hint": "个"},
      {"name": "dispatch_note", "label": "备注", "form": "note", "hint": "冷链、余量或补单"},
    ],
  },
}
