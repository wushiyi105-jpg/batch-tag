# UI 证据 · v0.1.3

16 张真实浏览器截图，由 Playwright 驱动 Microsoft Edge 无头模式、按 CSS 视口尺寸截取。截图是桌面浏览器下的视口证据，不是实体手机、真机或真实用户。

## 截图清单

| 文件 | 视口 | 页面 / 状态 |
| --- | --- | --- |
| `assets/shots/batch-tag-v0.1.3-landing-1280.png` | 1280×900 | 落地页，种子样例 |
| `assets/shots/batch-tag-v0.1.3-workbench-1280.png` | 1280×900 | 追踪台，待办与最近工作台 |
| `assets/shots/batch-tag-v0.1.3-session-verified-1280.png` | 1280×900 | 工作台，R-261120-A 已核实 |
| `assets/shots/batch-tag-v0.1.3-session-partial-1280.png` | 1280×900 | 工作台，R-261121-C 部分记录 + 1 断点 |
| `assets/shots/batch-tag-v0.1.3-blank-1280.png` | 1280×900 | 空白台账 |
| `assets/shots/batch-tag-v0.1.3-stale-409-1280.png` | 1280×900 | 旧页面提交，409「页面已更新（2）」 |
| `assets/shots/batch-tag-v0.1.3-entry-dispatch-1280.png` | 1280×900 | 去向补录表单展开，revision 3 |
| `assets/shots/batch-tag-v0.1.3-session-complete-1280.png` | 1280×900 | 空白台账走完三步，revision 4，已核实 |
| `assets/shots/batch-tag-v0.1.3-report-complete-1280.png` | 1280×900 | 完整链路报告 |
| `assets/shots/batch-tag-v0.1.3-report-seed-1280.png` | 1280×900 | 种子影响范围报告 |
| `assets/shots/batch-tag-v0.1.3-workbench-390.png` | 390×844 | 追踪台手机单列 |
| `assets/shots/batch-tag-v0.1.3-session-partial-390.png` | 390×844 | 部分记录工作台手机单列 |
| `assets/shots/batch-tag-v0.1.3-report-seed-390.png` | 390×844 | 种子报告手机单列 |
| `assets/shots/batch-tag-v0.1.3-workbench-360.png` | 360×800 | 窄屏追踪台 |
| `assets/shots/batch-tag-v0.1.3-duplicate-400-390.png` | 390×844 | 重复批号 400，错误留在表单上方 |
| `assets/shots/batch-tag-v0.1.3-focus-390x520.png` | 390×520 | 去向表单聚焦，输入框 3px 焦点环 |

## 已核对的交互

- 落地页 → 样例工作台：真实 303 跳转，种子流向、指标和报告同源。
- 切换原料批号：`R-261120-A` 已核实；`R-261121-C` 部分记录、1 断点。
- 空白台账 → 录原料 → 登记混批 → 登记去向：revision 1→2→3→4，最终 `已核实`、断点 0。
- 旧页面提交：409「页面已更新（2），请刷新后再提交」，新数据未被覆盖。
- 重复原料批号：400「原料批号重复：R-261120-A」，错误用文字显示。
- 导出：种子 CSV 2 行、完整链路 CSV 含 `ORD-UI-01`；Markdown 含 `R-UI-01`。
- 所有 16 张截图的 `scrollWidth <= clientWidth`，页面无横向溢出；表格横滑提示在手机显示。
- 手机主操作按钮实测 48px 高；桌面去向提交按钮 46px。

## 证据文件

- `assets/evidence/batch-tag-v0.1.3-ui.json`：截图哈希、尺寸、交互检查、导出哈希。
- `assets/evidence/batch-tag-v0.1.3-seed-impact.csv` / `.md`：种子报告实际导出。
- `assets/evidence/batch-tag-v0.1.3-complete-impact.csv` / `.md`：完整链路实际导出。

## 未覆盖

- 真实用户试用 0、真实客户批次 0、真实模型连接 0。
- 实体手机、实体平板、弱网、系统键盘展开、触控手势尚未实测。
- 截图中的手机宽高由浏览器 CSS 视口模拟，不能当作真机证据。

## 真实路由截图（D5）

- 截图不是离线模板渲染：同提交启动 uvicorn，SQLite 中创建真实暂停任务，Playwright 访问 `/app/review-tasks/{task_id}`。
- 宽度：1280 / 768 / 390 / 360；证据 JSON 同时记录取消 POST、恢复 POST 与完成态页面检查。
