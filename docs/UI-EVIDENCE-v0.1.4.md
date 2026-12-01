# UI 证据 · v0.1.4

v0.1.4 补的是“AI 草稿真的接进新版追踪台”这条链路。截图由 Edge + Playwright 在隔离的本地服务上生成，桌面视口 1280×900、手机视口 390×844；页面高度是 full-page 高度。

**模型说明：** 本轮没有可用的外部生产 Key。UI 证据接的是 `scripts/local_openai_stub.py`，一个本地 OpenAI 兼容测试桩，**不是语言模型**。它返回固定字段，用来验证真实的 HTTP 适配器、草稿落库、表单预填、确认拦截和 409；不能证明真实模型的抽取质量。

| 截图 | 尺寸 | 说明 |
| --- | --- | --- |
| `assets/shots/batch-tag-v0.1.4-settings-unconfigured-1280.png` | 1280×912 | 初始设置页，状态“未配置完整” |
| `assets/shots/batch-tag-v0.1.4-settings-saved-1280.png` | 1280×912 | 保存 Base URL / 模型 / Key 后，Key 只显示 `••••1234` |
| `assets/shots/batch-tag-v0.1.4-settings-tested-1280.png` | 1280×912 | 测试连接通过；刷新后仍保留配置和掩码 |
| `assets/shots/batch-tag-v0.1.4-ai-raw-draft-1280.png` | 1280×2341 | 原料表单草稿：7 个候选、全部“待确认”，表单已预填 |
| `assets/shots/batch-tag-v0.1.4-ai-raw-confirm-required-1280.png` | 1280×2341 | 未勾选确认时浏览器原生 `required` 拦截，未提交 |
| `assets/shots/batch-tag-v0.1.4-ai-raw-saved-1280.png` | 1280×2127 | 勾选确认后原料写入，revision 2 |
| `assets/shots/batch-tag-v0.1.4-ai-run-draft-1280.png` | 1280×3350 | 混批草稿预填 `M-AI-UI-01`；`input_lot_2` 缺失列在待补 |
| `assets/shots/batch-tag-v0.1.4-ai-dispatch-draft-1280.png` | 1280×2866 | 成品去向草稿预填 `F-AI-UI-01`、`ORD-AI-UI-01`、客户 40 个 |
| `assets/shots/batch-tag-v0.1.4-ai-complete-1280.png` | 1280×2073 | AI 三张表单走完，revision 4，已核实，0 断点 |
| `assets/shots/batch-tag-v0.1.4-ai-stale-409-1280.png` | 1280×2227 | 另一页面把 revision 从 2 推到 3，旧 AI 草稿提交返回 409 |
| `assets/shots/batch-tag-v0.1.4-settings-390.png` | 390×1568 | 设置页手机单列，无横向溢出 |
| `assets/shots/batch-tag-v0.1.4-session-390.png` | 390×3426 | 完整链路工作台手机单列，AI 面板可见 |

## 交互检查

- `settings_initial_unconfigured=true`
- `settings_saved_notice=true`
- `settings_key_masked=true`
- `settings_key_not_plain=true`
- `settings_test_ok=true`
- `settings_persisted_after_refresh=true`
- `settings_persisted_key_mask=true`
- `raw_draft_prefilled=true`
- `raw_confirm_unchecked=true`
- `raw_confirm_required=true`
- `run_draft_prefilled=true`
- `dispatch_draft_prefilled=true`
- `dispatch_customer_prefilled=true`
- `complete_status=true`
- `complete_no_break=true`
- `complete_revision_4=true`
- `stale_409=true`
- `stale_409_revision=true`
- `mobile_ai_panel_visible=true`

## 实际导出

- `assets/evidence/batch-tag-v0.1.4-ai-impact.csv`：268 bytes，2 行（表头 + 1 条链路），`de4ec093…`。
- `assets/evidence/batch-tag-v0.1.4-ai-impact.md`：540 bytes，`7ac135fc…`。
- `assets/evidence/batch-tag-v0.1.4-stub-requests.jsonl`：4 次实际 `/chat/completions` 草稿请求（原材料、混批、去向、过期草稿；测试连接不计入）。

完整哈希和截图尺寸在 `assets/evidence/batch-tag-v0.1.4-ui.json`。

## 边界

- 不是实体手机，不是真实用户，不是真实客户批次。
- 外部真实模型未接；UI 证据不能替代真实模型抽取质量验收。
- 截图里的模型名 `local-openai-stub` 是测试桩标识，报告和 Release 说明均按此标注。
