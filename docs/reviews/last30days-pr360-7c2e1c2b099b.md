# PR360 实际安装范围许可与安全加固复审（`last30days`）

旧 pin：`331025e662756ca51e86dfddcf59969f6dba25a0`；目标 pin：`7c2e1c2b099b13abd4397910168c4f53e638bb21`。
审核人：`mashagua`。复审日期：`2026-11-29`。

## 1. 主项目根许可交付核验（绑定已发布客户端 `v10.0.214`）
- 客户端 [desirecore#6429](https://github.com/desirecore/desirecore/pull/6429) squash `85fba4abf4c60c5704557b2c76568a3da3323967`（tree `4e38063a01a6d8b9e7b7fc549bbc2716b7d45a81`）已合入 `dev`，并已随正式版 **[DesireCore v10.0.214](https://github.com/desirecore/agent-os/releases/tag/v10.0.214)**（commit `b92537657ea2ff8717e0c3000edb1104292b0225`）发布。经比对，`85fba4ab...v10.0.214` 期间 `skill-staging.ts`、`market-install.ts`、`source-fetch.ts` 零变更。
- 固定目标 pin `7c2e1c2b099b13abd4397910168c4f53e638bb21` 核对结果：
  - 主项目根 `LICENSE`（Matt Van Horn，MIT）：1070 字节，SHA-256 `31803213a789825dc419de43542381e1d570b4408cf2bcf2e8a9947a6d3fd2ab`。
  - 安装范围 `skills/last30days` 顶层无同名 `LICENSE` 冲突；原第三方 `scripts/lib/vendor/bird-search/LICENSE`（Peter Steinberger）位于嵌套路径并保持不变。
  - `special-review.v1.json` 已按 [market#379](https://github.com/desirecore/market/pull/379) 合约写入 `acceptedClientAttachedNotices`。

## 2. 安装范围内行为与安全加固差异复审
`331025e6 → 7c2e1c2b` 共 43 个提交（安装范围 `skills/last30days/` 变更 132 个文件），配套 `changelog.d/` 安全记录与 `tests/` 安全回归测试确认本次升级以安全收敛为主，无新增静默提权或未授权数据外传：

| 审查项 | 涉及文件 | 复审结论 |
| --- | --- | --- |
| 浏览器 Cookie 与同意门控 | `scripts/lib/agentcookie.py`、`chrome_cookies.py`、`cookie_extract.py`、`permission_preflight.py` | **安全收敛**：macOS Chromium 解密改为进程内实现（不再经 `openssl` argv 暴露主密钥，并固定 `/usr/bin/security`）；Firefox/Chromium SQLite 临时副本先关 fd 再清理，严格按 host/expiry（含 Firefox 142+ ms）/path/partition 隔离；CDP 强制 loopback-only、无代理、无重定向；`agentcookie.is_disabled()` 同时尊重 config 与环境变量拒绝，且显式 `FROM_BROWSER` pin 不自动启用 sidecar。 |
| 凭据与 Token 安全 | `scripts/lib/auth_safety.py`（新增）、`scripts/lib/env.py` | **安全收敛**：新增 `auth_safety.py` 校验请求头 token（拒绝控制字符与非 ASCII）并脱敏异常中的 Bearer/Basic/Token/x-api-key；`env.py` 过滤未替换的 `${user_config.*}` 占位符，拒绝不可信 `.claude/last30days.env` 符号链接与非法键泄漏，增加 `load_secret_stores` 策略开关。 |
| 外部通道与子进程边界 | `scripts/lib/reddit_envelope.py`、`x_envelope.py`、`vendor/bird-search/lib/cookies.js` | **安全收敛**：Reddit 登录态改为公开 subreddit 白名单放行，文件读取增加受保护凭据目录拦截与 `O_NOFOLLOW \| O_NONBLOCK` + `fstat` TOCTOU 校验；X/Bird 强制 `--` 参数分隔、脱敏错误路径中的 session cookie 并加固 HTML 实体清洗。 |
| 扫描排除清单 | `skills/last30days/.skillignore` | **合理**：仅新增 `.env`、`.env.*`、`.claude/`、`*.pem`、`*.key`、`__pycache__/`、`*.pyc`、`scripts/setup-keychain.sh`、`scripts/setup-pass.sh`、`scripts/x_lane_parity.py`，未隐藏核心运行时入口。 |
| 依赖清单 | `pyproject.toml`、`uv.lock` | 已由既有 `acceptedDependencyIdentities` 精确绑定新 tree blob 哈希，无新增未声明依赖。 |

## 3. 审核边界
本复审为只读源码与元数据核验，未执行上游脚本或真实外部账号/浏览器调用；不构成软件安全认证，也不自动延伸到未来快照。
