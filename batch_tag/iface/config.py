"""产品配置：文案、字段、样例和主题只在这里改。"""

PRODUCT = {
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
  "layout": "tree"
}
