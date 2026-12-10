# last30days 快照复审（`f9dadcaf1797` → `7b4eb89f7497`）

旧 pin：`f9dadcaf1797cf5ed38f2c1eb50841f37c2d46c7`；目标 pin：`7b4eb89f74979945734c6c8601ef25f78e5ce476`。
审核人：`mashagua`。复审日期：`2026-12-10`。上游提交说明：`feat(podcasts): add search-first YouTube Podcasts source with timestamped quotes`。

## 1. 根许可与依赖清单

- 根 `LICENSE` 在两个 pin 上逐字节相同：1,070 bytes，SHA-256 `31803213a789825dc419de43542381e1d570b4408cf2bcf2e8a9947a6d3fd2ab`。沿用已核验的 DesireCore `v10.0.214` 独立技能附带延续（`allowCarryForwardWhenUnchanged: true`）。安装范围顶层没有同名 `LICENSE`/`NOTICE`/`COPYING`。
- 根 `pyproject.toml` blob `070d7d34a125507e2f2ce513e8c5ad896ecd405a` 与 `uv.lock` blob `2d30c92f2cf71127e6cc3c2afbce4c11008df6a9` 未变。没有新的根依赖身份。
- `skills/last30days/SKILL.md` 的 frontmatter（含 `description` 与 `version` `4.9.0`）未变。上一对 pin 的简介与双语专项复核不能延伸到本对 pin；本对 pin 没有简介变化，因此不新写 `acceptedDescriptionAndLocales`。

## 2. 行为复审

安装范围内文件名命中授权/配置/网络门禁的只有 `skills/last30days/scripts/lib/env.py`。差异是两行：在 `_EXCLUDE_SOURCE_ALIASES` 中为 `podcast` 与 `podcasts` 增加双向别名，与既有 `web`/`grounding` 别名同一结构。不读取新的凭据，不改变同意门控，不新增网络端点。

同一次安装差异里，另外两处与该播客通道相关、但文件名未触发上述门禁，仍按本 pin 对读过：

- `skills/last30days/scripts/lib/youtube_yt.py` 只新增 `isolated_youtube_block_scope()`，为已有的 yt-dlp 阻断标志提供独立 context。
- 新增 `skills/last30days/scripts/lib/podcasts.py`。模块说明写明零新增 API key、零新增依赖。搜索通过既有 `youtube_yt` 的 `yt-dlp`，命令包含 `--ignore-config`、`--no-cookies-from-browser`、`--no-download` 和 `--` 分隔。字幕拉取先经 `_is_allowed_youtube_transcript_url`，再用有超时的 `urllib.request`。这不是安全认证，也不表示播客结果已被真实运行验收。

## 3. 审核边界

本复审只读两个 pin 的 Git 对象，未执行上游脚本，未使用外部账号或浏览器。不构成软件安全认证，也不自动延伸到以后的 pin。
