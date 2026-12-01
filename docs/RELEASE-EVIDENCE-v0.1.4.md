# Batch Tag v0.1.4 发布证据

## 发布对象

- 代码提交 / tag target：`ae08d74f281e98c3f3f406fb773a7595f2f8d428`
- annotated tag：`v0.1.4`，tag object `cdcc396f8dff4710f23e345caef9de83fb85d996`
- Release：`464783043`，https://github.com/wushiyi105-jpg/batch-tag/releases/tag/v0.1.4
- published：`2026-12-01T13:04:11Z`

## 同提交 CI

- master push：run `46651084620`，job `142655143202`，success
- tag push：run `46651689162`，job `142657294203`，success
- 两套 run 均通过 `uv sync --locked`、`ruff`、`Package mypy`、`pytest with JUnit`、`Test counts`、`JUnit log`、`alembic upgrade head`。

## 本地验证

- `ruff check .`：All checks passed。
- `mypy batch_tag`：20 个源文件 0 问题。
- `pytest`：29/29，0 failures，0 errors，0 skipped，2.946s。
- `uv lock --check`、`uv sync --locked`：通过。

## 资产

10 个资产全部下载复算，API size、下载字节和 SHA-256 与本地一致，0 不一致。

| 资产 | 字节 | SHA-256 |
| --- | --- | --- |
| `batch-tag-v0.1.4-ai-impact.csv` | 268 | `de4ec093d409b2ed51acab08e7cdf3614938121dd9d8dc983c01504a9e633138` |
| `batch-tag-v0.1.4-ai-impact.md` | 540 | `7ac135fc8df8c6f7733f2ab2c18dc7dcb5a2f4bba7d3ca74936d9f00f6312eed` |
| `batch-tag-v0.1.4-ci.json` | 5,284 | `642cbb5191fb0de42eb152948465fae89a124cff16a4306778c512b4c876a5ca` |
| `batch-tag-v0.1.4-pytest.log` | 1,182 | `a67c38be7d7c36f2a35cc402369d14866fbd92bfcc55ae175b781ce81e514acb` |
| `batch-tag-v0.1.4-pytest.xml` | 3,292 | `1bca46a0cbe695e1b43165d48d6333da96cac72bdcdcb075e37953d702e79982` |
| `batch-tag-v0.1.4-stub-requests.jsonl` | 1,712 | `b80491aaf8c072397ab25225522c57cab9475d10a5f38488e6e05e4c37aaeed0` |
| `batch-tag-v0.1.4-ui-shots.zip` | 1,337,256 | `6a3598eb294580ef7511ecaec2c184a1cdbe4462df41a3d4e59ae1a841db1c4d` |
| `batch-tag-v0.1.4-ui.json` | 6,174 | `ac8315867657d1ee3c5d1bab67b88a2b36eadef3881ca893c098867e224d9c8d` |
| `batch-tag-v0.1.4-verification.md` | 3,664 | `3684f97bf27ef8d4bdb41223bb19608dc56d71e92a3c67df34fc3eb3e0ed4182` |

`batch-tag-v0.1.4-sha256.txt` 979 bytes，覆盖以上 9 个内容资产；自身不计入。

## UI 证据

12 张 Edge + Playwright 截图，桌面 1280×900、手机 390×844；全部 `scroll_width <= client_width`。覆盖设置未配置/保存/测试连接/刷新保留、原料 AI 草稿 7 个候选、未勾选确认被拦截、确认写入 revision 2、混批与去向预填、三张表单走完 revision 4、旧草稿 409、手机设置页和工作台。

## 边界

UI 证据使用本地 OpenAI 兼容测试桩，不是语言模型；外部生产 Key、真实模型抽取质量、弱网、实体手机键盘展开未实测。截图是浏览器视口，不是真实用户或真实客户批次。本机无 Docker。
