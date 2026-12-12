# PR477 实际安装范围依赖与安全加固复审（`last30days`）

旧 pin：`7c2e1c2b099b13abd4397910168c4f53e638bb21`；目标 pin：`f9dadcaf1797cf5ed38f2c1eb50841f37c2d46c7`。
审核人：`mashagua`。复审日期：`2026-12-09`。

## 1. 根许可与依赖清单核验
- 根部 MIT `LICENSE`（1,070 bytes，SHA-256 `31803213a789825dc419de43542381e1d570b4408cf2bcf2e8a9947a6d3fd2ab`）逐字节未变，沿用既有 DesireCore `v10.0.214` 根通知附带延续回执（`allowCarryForwardWhenUnchanged: true`）。
- 根部 `pyproject.toml` 仅将 `project.version` 由 `4.6.0` 递增至 `4.9.0`，未新增第三方运行时依赖；已将 `pyproject.toml` 与 `uv.lock` 的新 blob 标识精确绑定至 `acceptedDependencyIdentities`。

## 2. `authorization-config-network-review` 逐文件行为复审
本次安装范围 `skills/last30days/` 内共 5 个敏感命名文件发生变化，逐行审阅差异后结论如下：

| 文件 | 审查结论 |
| --- | --- |
| `skills/last30days/scripts/lib/chrome_cookies.py` | **仅增浏览器映射**：在 `CHROMIUM_BROWSER_PROFILES` 中新增基于 Chromium 的 Ardia 浏览器配置路径与 Safe Storage 名称，未放宽任何同意门控或解密安全边界。 |
| `skills/last30days/scripts/lib/cookie_extract.py` | **沿用既有同意门控**：新增 `extract_ardia_cookies` 包装函数（复用既有 `_extract_chromium_family_cookies`），并将其加入 macOS 可选浏览器枚举列表。 |
| `skills/last30days/scripts/lib/env.py` | **配置项增量与枚举同步**：新增 3 个可选环境变量（`LAST30DAYS_X_BUDGET_SECONDS` 上限钳制 240s、`LAST30DAYS_NEWS_RSS_SOURCES`、`LAST30DAYS_NEWS_RSS_DB`），并将 `ardia` 同步至 `REDDIT_SETUP_BROWSERS` 与 `COOKIE_BROWSER_NAMES`，未引入静默凭据读取。 |
| `skills/last30days/scripts/lib/http.py` | **安全加固**：新增 `_scrub_log_url()` 在 `get_text` 失败日志中脱敏敏感查询参数；新增 `_is_loopback_http_url()` + `_carries_provider_credential()`，当明文回环地址请求携带 Provider API Key 请求头时自动绕过环境代理（防止凭据经代理外泄）；新增标准 RFC 850 / IMF-fixdate `Retry-After` 解析。 |
| `skills/last30days/scripts/lib/permission_preflight.py` | **透明披露增强**：在 `render_text` 中补充写入范围的文本说明行，未降低前置同意检查。 |

## 3. 上游简介变化复核
- 上游 `skills/last30days/SKILL.md` frontmatter `description` 精简为 `"Research the last 30 days; doctor diagnoses broken sources."`，已同步核对并更新 `entry.json` 与 `catalog-metadata.v1.json` 中英文简介（准确涵盖 30 天调研与 doctor 源诊断能力及既有外部服务/凭据前提）。

## 4. 审核边界
本复审为只读源码与元数据核验，未执行上游脚本或真实外部账号/浏览器调用；不构成软件安全认证或运行验收，也不自动延伸到未来快照。
