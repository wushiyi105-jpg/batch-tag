# Batch Tag

**批次流向。登记原料批次、混批、成品和出货去向；从一个原料批号向下追，断点单独列出，补录后报告立即刷新。**

v0.1.3 不再是单次 CSV 清单，而是一个本地批次追踪工作台：同一份台账快照同时供页面流向树、影响范围报告、CSV 和 Markdown 使用。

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
6. 打开影响范围报告，导出 CSV / Markdown，或直接打印。

## 工作台细节

- **批次流向树**：原料 → 混批 → 成品 → 出货。断点用文字和边框同时标出，不只靠颜色。
- **revision 校验**：每个表单带 `base_revision`；旧页面提交返回 409，不会覆盖新数据。
- **待办**：工作台显示未连混批的原料、无有效出货的成品、空单号去向。
- **影响范围报告**：以原料批号为起点，列出成品、混批、客户、出货数量、日期和状态；空单号、空客户、缺失出货记录都保留为断点，不做推断。
- **旧版兼容**：`/app/run` 仍接收 v0.1.1 的 CSV 字段，旧记录继续可在 `/app/records` 查看。

## 页面

| 页面 | 路径 | 用途 |
| --- | --- | --- |
| 落地页 | `/` | 产品用途、种子样例、开始入口 |
| 追踪台 | `/app` | 种子概览、当前任务、最近工作台、旧 CSV 入口 |
| 工作台 | `/app/sessions/{id}` | 流向树、待补事项、台账、三个补录表单 |
| 影响范围报告 | `/app/sessions/{id}/report` | 指标、逐批表、断点、打印 |
| CSV / Markdown | `/app/sessions/{id}/report.csv`、`.md` | 与页面同源的导出 |
| 记录列表 | `/app/records` | 工作台与旧版记录 |
| AI 助手 | `/app/assistant` | 文本 → 字段草稿，用户确认 |
| 模型设置 | `/app/settings/ai` | OpenAI 兼容配置、Key 掩码、测试连接 |
| 个人主页 / 设置 | `/app/me`、`/app/settings` | 本机身份与偏好 |
| 帮助 | `/help` | 数据位置、失败恢复、作者 |

## AI 边界

助手通过 OpenAI 兼容的 `/chat/completions` 提取旧版 CSV 字段候选，每条标“待确认”；保存仍走原表单校验。未配置、鉴权失败、限流、超时或 JSON 不合法时保留原文，用户可手填继续；不用本地规则假装 AI。Key 以 Fernet 密文本机保存，页面只显示末四位。真实模型连接需要用户自己的 Key 验证，CI 不调用第三方模型。

## 工程与验证

FastAPI + Jinja + SQLite + SQLAlchemy + Alembic + Pydantic + Typer，Python ≥3.10。分层为 `domain/`、`app/`、`ports/`、`adapters/`、`iface/`；Web 和旧 CLI 共用应用层。

```powershell
uv run ruff check .
uv run pytest
uv run alembic upgrade head
```

本机验证状态：

- `ruff` 通过。
- `pytest` 24/24 通过，覆盖种子追踪、未知批号、空台账、补录、revision 409、报告导出和旧 CSV 兼容。
- 16 张 Edge + Playwright 真实浏览器截图，桌面 1280、手机 390、窄屏 360、390×520；全部无页面横向溢出。截图是 CSS 视口下的桌面浏览器证据，不是实体手机或真实用户。
- 实际导出 4 份文件：种子 CSV/Markdown、完整链路 CSV/Markdown，均在 `assets/evidence/`。
- v0.1.3 的 CI、tag 和 Release 由本次交付提交生成，不在本地自测阶段预填结论。

## 已知边界

- 本地单机版，无多用户登录；身份与偏好存 `data/settings.json`。
- 样例是合成种子台账；真实用户试用、真实客户批次和收费假设尚未验证。
- 未接文件上传；旧版 CSV 入口只保留兼容。
- AI 助手仍面向旧 CSV 字段，新工作台表单以手工补录为准。
- 真实模型连接、弱网、实体手机键盘展开均未实测。

## 界面证据

以下截图由 Edge + Playwright 在本地实跑生成；桌面和手机均为浏览器视口，不代表实体设备。

![追踪台 1280](assets/shots/batch-tag-v0.1.3-workbench-1280.png)

![已核实工作台 1280](assets/shots/batch-tag-v0.1.3-session-verified-1280.png)

![部分记录工作台 390](assets/shots/batch-tag-v0.1.3-session-partial-390.png)

![影响范围报告 1280](assets/shots/batch-tag-v0.1.3-report-seed-1280.png)

完整清单见 `docs/UI-EVIDENCE.md` 和 `assets/evidence/batch-tag-v0.1.3-ui.json`。

## 许可

MIT。

## 作者

大钊 · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · 17382987315
