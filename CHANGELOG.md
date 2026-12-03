# 变更记录

## 0.1.6 · 2026-12-03

- 按 R2 增加可恢复 AI 复核任务：每次模型/工具调用成功即写检查点，进程退出或请求中断后从第一个未完成调用继续，已完成步骤不重复执行；任务支持暂停恢复、取消、幂等键、并发 version 条件写、8 次成功模型调用与 15 分钟预算，配置指纹变化需重新确认。
- 按 R8 在确认页与任务页显示本次请求目的地主机和模型名。
- 版本 0.1.6。

## 0.1.5 · 2026-12-02

- 新增 AI 批次复核：`/app/sessions/{id}/review`、`/app/reviews/{id}`，从当前原料批号读取成品、混批、去向和断点。
- 新增四个只读工具 `trace_context`、`impact_edges`、`breakpoints`、`disposition_basis`；先读摘要，有断点读断点与处置依据，无断点直接结束；最多 5 步，不开放任意 SQL/文件路径。
- 新增判断：风险等级、影响类型、理由、可定位引用和待核实；空单号、空客户和缺失出货记录保留为断点，不写成已出货。
- 新增解释：受影响成品、产量/已出货/未出货、可放行范围和待补资料。
- 新增处置备忘录：可编辑、保存、导出 Markdown；保存带 `expected_revision`，旧页面返回 409，首版保留、本次编辑回填，可直接再次保存。
- 新增引用解析：`summary`、`metric:`、`raw:`、`run:`、`finished:`、`dispatch:`、`breakpoint:`、`tool:`；无法定位的来源进入待核实。
- 新增四个提示词 `batch-tag_plan.md`、`_judge.md`、`_explain.md`、`_generate.md`，模型适配器新增对应方法。
- 新增 4 条测试：空单号不计已出货、完整复核与 409 恢复、同决策器按真实工具结果分支、无效引用进入待核实；总测试 33 条。
- 新增 6 张 Edge + Playwright 截图（确认、1280 复核、保存、409、恢复、390 手机）和 `assets/evidence/batch-tag-v0.1.5-plan-branches.json`。
- 边界：UI 证据使用本地 OpenAI 兼容测试桩，不是语言模型；未接真实模型、真实文件上传、条码扫描或外部 WMS/ERP。

## 0.1.4 · 2026-12-01

- 新增新版追踪台 AI 草稿：`/app/sessions/{id}/assistant` 接收原文和目标表单（原料/混批/成品去向），按白名单提取候选并保存草稿。
- 草稿带入对应表单：原料、混批、去向三张表单预填；每条字段仍可手改，未自动提交。
- 新增显式确认：草稿表单必须勾选“我已核对 AI 草稿字段”，服务端校验 `draft_id`、所属工作台、目标类型和 `confirm_ai`；缺确认、跨工作台或类型不符返回 400。
- 保留 revision 冲突：AI 草稿提交仍带 `base_revision`；旧页面提交返回 409，不覆盖新数据。
- 新增 `TRACE_TARGETS` 白名单、`generate_trace_draft()`、`prompts/batch-tag_trace_extract.md` 和 `BATCH_TAG_SETTINGS` 隔离设置文件；`generate_draft()` 会过滤不属于当前目标表单的 `missing` 项。
- 新增包级 mypy：`mypy>=1.11,<2` dev 依赖、`uv run mypy batch_tag` 通过，CI 增加 `Package mypy` 步骤。
- 新增 12 张 Edge + Playwright 截图（设置页桌面/手机、AI 三张表单草稿、确认拦截、409、完整链路）和 2 份实际导出。
- 测试从 24 条扩到 29 条：新增 AI 目标映射、确认拦截、类型/工作台不匹配、缺失过滤、AI 草稿下 409。
- 边界：UI 证据使用本地 OpenAI 兼容测试桩，不是语言模型；没有外部生产 Key，未伪称真实模型抽取质量。

## 0.1.3 · 2026-11-30

- 工作台从“单次 CSV 清单”升级为完整批次追踪：原料批次 → 混批 → 成品 → 出货去向。
- 新增 `domain/trace.py`：种子台账、批号唯一/日期/数量校验、混批投入与产出一致性、出货指向已建档成品；追踪未知批号返回 `未登记` 而不是 400。
- 新增 `report_state`：页面、CSV、Markdown 共用同一份影响范围结果；空单号、空客户、缺失出货都保留为断点。
- 新增工作台 session：`/app/sample`、`/app/blank`、`/app/sessions/{id}`、补录原料/混批/去向、报告与下载路由。
- 新增 revision 校验：每个表单提交带 `base_revision`，旧页面返回 409，不静默覆盖新数据。
- 新增工作台待办：未连混批的原料、无有效出货的成品、空单号去向。
- 新增页面：`workbench.html`、`session.html`、`report.html`、`not_found.html`、`landing.html`、`list.html`；导航改为“追踪台”。
- 保留 v0.1.1 的 `/app/run` CSV 入口与旧记录详情，作为兼容路径。
- 视觉：纸感台账、批次流向树、窄屏纵向流向；桌面 1280、390 手机、360 窄屏重新适配。
- 测试从 9 条扩到 24 条：种子追踪、未知批号、空台账、混批/去向校验、完整链路、revision 409、CSV/Markdown 与旧版兼容。
- 新增 16 张 Edge + Playwright 证据截图、4 份实际导出文件和 `assets/evidence/batch-tag-v0.1.3-ui.json`。
- 边界：真实用户试用 0、真实模型连接 0；截图是 CSS 视口下的浏览器证据，不是实体手机或真实客户批次。

## 0.1.1 · 2026-11-29

- 新增独立模型设置页 `/app/settings/ai`：OpenAI 兼容 Base URL、模型名、Key；Key 以 Fernet 密文本机保存，页面只显示末四位。
- 保存配置不请求模型；测试连接才发一次最小请求，失败码进页面。
- AI 助手改为真实模型适配器：只提出字段候选，每条标“待确认”；无模型/超时/JSON 错误保留原文，不再用本地规则假装 AI。
- 工作台顶部显示最近处理摘要，并加入“让 AI 帮我填”入口。
- CI 使用 `set -o pipefail`，pytest 失败码不被 `tee` 吞掉；同提交 JUnit 写入 job summary 和公开日志。
- 边界：真实模型连接与真实用户试用仍需你用自己的 Key/真实任务验证；不以开发者 Key 代验。

## 0.1.0 · 2026-11-28

- 首个可运行版本：批次流向主流程、Web 工作台、CLI、SQLite 持久化与导出。
- 样例：1 个成品批号。

