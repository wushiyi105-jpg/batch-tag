# F-261122-CAKE 批次处置备忘录

- 原工作台：`e514affeb11a`
- 追踪批号：`R-261121-C`
- 源 revision：1
- 复核时间：2026-12-01 21:29:38
- 模型：stub-model

旧页面这次编辑不能丢。

## 判断

F-261122-CAKE 已产出 48 个，但出货单号为空，不能直接放行。

- 待核实：1 个去向断点尚未补齐，相关成品未计入可放行范围

### 判断依据

- 断点 F-261122-CAKE · message：F-261122-CAKE 黄油蛋糕 的出货单号为空（D-261123-02）。（`breakpoint:F-261122-CAKE.message`）
- 成品 F-261122-CAKE · dispatch_status：partial（`finished:F-261122-CAKE.dispatch_status`）
- 工具 trace_context 第 1 步：批号 R-261121-C：1 个成品，1 个去向断点。（`tool:1`）

## 解释

链路能走到成品，但去向未登记；先补齐出货单号和客户，再确认是否放行。

- 受影响成品为 F-261122-CAKE，产量 48 个。
- 当前已登记的出货去向为 0 个，断点 1 个。

待核实：1 个去向断点尚未补齐

### 解释依据

- 成品 F-261122-CAKE · qty：48（`finished:F-261122-CAKE.qty`）
- 指标 · 去向断点：1（`metric:去向断点`）

## 工具轨迹

1. `trace_context` — 批号 R-261121-C：1 个成品，1 个去向断点。
2. `breakpoints` — 1 个去向断点
3. `disposition_basis` — 可放行成品 0 个，待补断点成品 1 个，去向断点 1 个。
4. `finish` — 根据 disposition_basis 的真实返回继续

停止原因：`finished`
