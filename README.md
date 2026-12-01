# Batch Tag

**批次流向。登记原料批次、混批、成品和出货去向；从一个原料批号向下追，断点单独列出，补录后报告立即刷新。**

v0.1.5 在 v0.1.4 的 AI 字段草稿之上，新增批次影响判断、解释和可编辑处置备忘录：先读当前批号摘要，有断点时读取断点和处置依据，再给出风险等级、来源和待核实项；备忘录保存走 revision 校验，旧页面返回 409。模型不改台账、不改发货单，也不把空单号写成已出货。

## 真实样例（内置台账）

内置台账是本地种子数据，不是客户批次，也不是效果图：

- 3 个原料批次：`R-261120-A` 高筋面粉 25 kg、`R-261120-B` 发酵黄油 12 kg、`R-261121-C` 细砂糖 20 kg。
- 2 次混批：`M-261122-01` 投入面粉 18 kg + 黄油 6 kg，产出 `F-261122-BREAD` 全麦面包 96 个；`M-261122-02` 投入细砂糖 14 kg，产出 `F-261122-CAKE` 黄油蛋糕 48 个。
- 2 条去向：面包 `ORD-1001` 青禾便利店 80 个，已核实；蛋糕单号为空、数量 0，保留为断点。

查 `R-261120-A` 得到 1 个受影响成品、0 个断点、`已核实`；查 `R-261121-C` 得到 1 个受影响成品、1 个断点、`部分记录`；查未知批号显示 `未登记`，而不是把它当成合法批次。

真实导出的内容在 `assets/evidence/`：种子影响清单和一条从空白工作台实际走完的 `R-UI-01 → M-UI-01 → F-UI-01 → ORD-UI-01` 链路。

## 跑起来

```powershell
uv sync --locked
uv run python -m batch_tag web --port 8000
```

打开 `http://127.0.0.1:8000`。数据库默认 `data/batch-tag.db`，可用 `BATCH_TAG_DB` 覆盖。CLI 仍保留 `uv run python -m batch_tag demo` 跑旧 CSV 样例。

## 主流程

1. 打开样例工作台，或新建空白台账。
2. 录原料批号：批号唯一、日期 ISO、数量为正。
3. 登记混批：投入批号必须已在台账，产出批号不能重复，投入和产出不能同批号。
4. 追一个原料批号：页面沿混批关系展开原料、成品、出货和断点。
5. 补录去向：已有空单号可直接补；补完报告与导出同步刷新。
6. 需要 AI 时，在工作台粘贴原文，选择“原料 / 混批 / 成品去向”，核对带入的字段并勾选确认，再走同一张表单保存。
7. 打开 AI 复核：有断点时先看断点和可放行范围，再看判断、解释和工具轨迹；检查处置备忘录后保存或导出 Markdown。
8. 打开影响范围报告，导出 CSV / Markdown，或直接打印。

## 工作台细节

- **批次流向树**：原料 → 混批 → 成品 → 出货。断点用文字和边框同时标出，不只靠颜色。
- **revision 校验**：每个表单带 `base_revision`；旧页面提交返回 409，不会覆盖新数据。
- **AI 草稿**：工作台内选择目标表单，模型只提候选字段；草稿带入对应表单后必须勾选“我已核对”才能提交，服务端再次校验草稿类型和确认标记。
- **AI 复核**：从当前批号读取 `trace_context`；有断点时读取 `breakpoints` 和 `disposition_basis`，无断点时直接结束。判断、解释和备忘录都保留来源与待核实；保存备忘录带 `expected_revision`，旧页面 409，本次编辑回填当前 revision。
- **待办**：工作台显示未连混批的原料、无有效出货的成品、空单号去向。
- **影响范围报告**：以原料批号为起点，列出成品、混批、客户、出货数量、日期和状态；空单号、空客户、缺失出货记录都保留为断点，不做推断。
- **旧版兼容**：`/app/run` 仍接收 v0.1.1 的 CSV 字段，旧记录继续可在 `/app/records` 查看。

## 页面

| 页面 | 路径 | 用途 |
| --- | --- | --- |
| 落地页 | `/` | 产品用途、种子样例、开始入口 |
| 追踪台 | `/app` | 种子概览、当前任务、最近工作台、旧 CSV 入口 |
| 工作台 | `/app/sessions/{id}` | 流向树、AI 草稿、AI 复核入口、待补事项、台账、三个补录表单 |
| AI 复核 | `/app/sessions/{id}/review`、`/app/reviews/{id}` | 判断、解释、工具轨迹、处置备忘录、409 恢复、Markdown |
| 影响范围报告 | `/app/sessions/{id}/report` | 指标、逐批表、断点、打印 |
| CSV / Markdown | `/app/sessions/{id}/report.csv`、`.md` | 与页面同源的导出 |
| 记录列表 | `/app/records` | 工作台与旧版记录 |
| 旧版 AI 助手 | `/app/assistant` | 旧 CSV 字段草稿；新版追踪台在工作台内带目标表单 |
| 模型设置 | `/app/settings/ai` | OpenAI 兼容配置、Key 掩码、测试连接 |
| 个人主页 / 设置 | `/app/me`、`/app/settings` | 本机身份与偏好 |
| 帮助 | `/help` | 数据位置、失败恢复、作者 |

## AI 边界

新版追踪台的 AI 入口支持原料、混批、成品去向三张表单。模型只按白名单提取候选，草稿存本机；带入表单后每个字段仍可手改，提交时必须勾选“我已核对”，服务端再校验草稿类型、确认标记和 `base_revision`。AI 复核只开放四个只读工具（`trace_context`、`impact_edges`、`breakpoints`、`disposition_basis`），最多 5 步；判断、解释和备忘录可引用 `summary`、`metric:`、`raw:`、`run:`、`finished:`、`dispatch:`、`breakpoint:`、`tool:`，解析不到的来源进入待核实。保存备忘录带 `expected_revision`，旧页面返回 409，不覆盖已保存版本。旧版 CSV 字段入口保留在 `/app/assistant`。未配置、鉴权失败、限流、超时或 JSON 不合法时保留原文，用户可手填继续；不用本地规则假装 AI。Key 以 Fernet 密文本机保存，页面只显示末四位。CI 不调用第三方模型；v0.1.5 的 UI 证据使用本地 OpenAI 兼容测试桩，报告里明确标注“不是语言模型”，没有把它写成真实模型输出。

## 工程与验证

FastAPI + Jinja + SQLite + SQLAlchemy + Alembic + Pydantic + Typer，Python ≥3.10。分层为 `domain/`、`app/`、`ports/`、`adapters/`、`iface/`；Web 和旧 CLI 共用应用层。

```powershell
uv run ruff check .
uv run mypy batch_tag
uv run pytest
uv run alembic upgrade head
```

本机验证状态：

- `ruff` 通过。
- `mypy batch_tag` 通过，21 个源文件无问题；CI 的 `Package mypy` 步骤跑同一条命令。
- `pytest` 33/33 通过，覆盖种子追踪、未知批号、空台账、补录、revision 409、报告导出、旧 CSV 兼容、AI 草稿三张表单映射、确认拦截、类型/工作台不匹配、AI 复核判断/解释/生成、空单号不计已出货、引用过滤和同决策器分支。
- 6 张 v0.1.5 Edge + Playwright 截图，桌面 1280、手机 390；全部无页面横向溢出。截图是浏览器视口证据，不是实体手机或真实用户。
- 实际导出 `assets/evidence/batch-tag-v0.1.5-review.md`（1,497 bytes，SHA-256 `e3135cf2…`）；分支证据 `batch-tag-v0.1.5-plan-branches.json` 记录 `breakpoint_count=1 → breakpoints → disposition_basis` 与 `=0 → finish`。
- v0.1.5 master CI `46749682614` / job `143009000214` success，artifact `15541123476`，JUnit 33/33、0 failures；文档/证据 CI `46750113868` / job `143010559018` success；tag/Release 证据见 `docs/V0.1.5-VERIFICATION.md`。

## 已知边界

- 本地单机版，无多用户登录；身份与偏好存 `data/settings.json`。
- 样例是合成种子台账；真实用户试用、真实客户批次和收费假设尚未验证。
- 未接文件上传；旧版 CSV 入口只保留兼容。
- AI 复核的 UI 证据使用本地 OpenAI 兼容测试桩；外部真实模型、弱网、实体手机键盘展开均未实测。
- 测试桩不是语言模型，只能证明规划、判断、解释、保存、409 和导出链路；换成真实 OpenAI 兼容服务后仍需重新验收判断与生成质量。

## 界面证据

以下截图由 Edge + Playwright 在本地实跑生成；桌面和手机均为浏览器视口，不代表实体设备。

![AI 复核 1280](assets/shots/batch-tag-v0.1.5-review-1280.png)

![AI 复核手机 390](assets/shots/batch-tag-v0.1.5-review-390.png)

![AI 原料草稿 1280](assets/shots/batch-tag-v0.1.4-ai-raw-draft-1280.png)

![AI 走完的完整链路 1280](assets/shots/batch-tag-v0.1.4-ai-complete-1280.png)

![模型设置手机 390](assets/shots/batch-tag-v0.1.4-settings-390.png)

完整清单见 `docs/UI-EVIDENCE-v0.1.4.md`、`docs/V0.1.5-VERIFICATION.md` 和 `assets/evidence/batch-tag-v0.1.5-review-ui.json`。

## 许可

MIT。

## 作者

Burkhard Kellie · 邮箱 BurkhardKellie@outlook.com
