# last30days 5.1.0 变更复核

[上游差异](https://github.com/mvanhorn/last30days-skill/compare/38a6cfb52081aa77c3bf9264cc254bc959d3903a...827d1080b3dfde26158dc8705176d3dfbef8061c) · [市场 PR #632](https://github.com/desirecore/market/pull/632)

本次只读对比 5.0.1 和 5.1.0 的源码和元数据。根目录 MIT 许可证未变，SHA-256 为 `31803213a789825dc419de43542381e1d570b4408cf2bcf2e8a9947a6d3fd2ab`。仓库根目录的 pyproject.toml 只更新了版本号。原有 assets 排除范围内的 5 个文件对象未变，安装器仍可能复制它们。

## 授权、配置和网络

下表路径相对 `skills/last30days/scripts/`。对检查标出的 11 个 Python 文件比较差异，并在去掉注释和文档字符串后比较语法树。

| 文件 | 核对结果 |
| --- | --- |
| lib/agentcookie.py、lib/cookie_extract.py、lib/safari_cookies.py | 语法树一致。浏览器登录态仍须用户授权。 |
| lib/chrome_cookies.py | 移除两个常量和一层辅助函数。未新增读取入口。 |
| lib/http.py、lib/reddit_envelope.py、lib/shortform_envelope.py、lib/x_envelope.py、test_device_auth.py | 去掉注释和文档字符串后语法树一致。 |
| lib/env.py | 新增 DataForTok、FXMacroData、Threads 等配置。DataForTok 和 Threads 凭据也加入系统凭据存储查找清单。支持禁用配置文件及关闭星标提示。 |
| lib/permission_preflight.py | 新增 DataForTok 和 Threads 凭据是否存在的提示，并披露可能计费的 TikTok 请求、本地计数文件与 GitHub 查询。 |

## 新增的外部操作

- `lib/juejin.py` 和 `SKILL.md` 描述可选的中文平台检索。哔哩哔哩、微博、知乎直接接收查询词，抖音通过 DuckDuckGo 和 Startpage 搜索。选择数据源前需确认查询内容可以外发。
- `lib/fxmacrodata.py` 通过 api.fxmacrodata.com 获取数据。仅按需发送币种和日期，非美元查询无密钥时跳过。
- `lib/threads.py` 支持官方 API、ScrapeCreators 或未登录的 Playwright 浏览器。使用 uv 时可能下载依赖。`lib/shortform_oss.py` 在配置 DataForTok 时先向 api.datafortok.com 提交公开 TikTok 链接，可能计费。需要用户自己的授权和额度。
- `lib/quality_nudge.py` 在符合条件的交互运行中维护本地 star-prompt.json。至少 3 个活跃来源、10 条结果的成功运行才计入。跨两天累计至少 5 次后，可通过 gh 查询一次上游仓库的星标状态及当前账号。可设置 `LAST30DAYS_NO_STAR_PROMPT=1` 关闭提示与查询。
- `references/followups.md` 要求先取得明确同意，再调用带账号校验的星标操作。拒绝、沉默和超时均不授权。`last30days.py` 提供独立的写入命令，账号参数在命令行层面可选。调用方须确认授权并传入已确认账号，不能把只读查询视作写入许可。

本次未运行上游程序，未调用这些服务或测试真实账户。上述记录仅覆盖本次差异，不代替独立审核、安装验收或安全认证。
