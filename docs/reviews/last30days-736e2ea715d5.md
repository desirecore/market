# last30days 快照复审（`930df75c30e1` → `736e2ea715d5`）

- 复核日期：2026-12-16
- 审核人：`mashagua`
- 上游仓库：`https://github.com/mvanhorn/last30days-skill.git`
- 旧 pin：`930df75c30e135cb812d0284cbf1a33d536b7f07`
- 目标 pin：`736e2ea715d52645f14542f448980166d49d5a05`
- 安装范围：`skills/last30days`
- 关联草稿 PR：#593

## 1. 根许可、依赖清单与结构化元数据

- 仓库根 `LICENSE`（MIT，SHA-256 `31803213a789825dc419de43542381e1d570b4408cf2bcf2e8a9947a6d3fd2ab`）逐字节未变，安装子树顶层无同名通知冲突，继续沿用已核验的 DesireCore `v10.0.214` 单通知附带延续（`allowCarryForwardWhenUnchanged: true`）。
- `SKILL.md` frontmatter 与根 `pyproject.toml` / `uv.lock` 未变；同时开启 `allowOutOfScopeRootDependencyCarryForward: true` 以避免范围外根清单刷新误阻断。

## 2. 安装范围内脚本只读复审（含 `x_envelope.py`）

安装范围内共 6 个脚本文件变更，全部按精确 Git 对象逐行只读审阅：
1. `skills/last30days/scripts/lib/x_envelope.py`（命中 `authorization-config-network-review` 文件名门禁）：更新 `_STATUS_URL_RE` 以兼容 `https://x.com/i/web/status/<id>` 形式的状态链接，并在 `_ingest_row` 中将无作者名的 `/i/web/` 链接标识为 `"i"`，保留真实作者字段而不误判为作者不一致；不新增网络请求、凭据读取或外部写入。
2. `skills/last30days/scripts/lib/grok_x.py`：当状态 URL 为 `/i/status/<id>` 时不再把 `"i"` 误当作 `@i` 作者名。
3. `skills/last30days/scripts/lib/reddit_arctic.py`：将包含式 `to_date` 转换为 Arctic Shift API 的次日零点排他上界 `before = parsed_to + 1 day`，补齐窗口最后一天数据。
4. `skills/last30days/scripts/lib/tiktok.py`：新增 `_filter_by_window` 过滤超出查询时间窗的标签与创作者视频，避免消耗付费转写额度。
5. `skills/last30days/scripts/lib/transcript_harvest.py`：兼容新版 Cursor `~/.cursor/projects/*/agent-transcripts/<id>/<id>.jsonl` 路径并保留旧路径回退。
6. `skills/last30days/scripts/lib/html_render.py`：当有序列表被空行或子列表拆分时保留 `<ol start="N">` 起始编号。

本复审仅覆盖固定快照静态代码、许可证与目录元数据，未执行上游代码，不构成软件安全认证，且不自动延伸至后续敏感文件变更。
