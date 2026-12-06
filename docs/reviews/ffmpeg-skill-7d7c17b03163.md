# ffmpeg-skill 上游更新行为复审（`b781b554 → 7d7c17b0`）

旧 pin：`b781b554d9f7df66b5a9ed5d8af388152046bbff`；目标 pin：`7d7c17b031631308c8a0aaefbd5b3e3211b62930`。
审核人：`mashagua`。复审日期：`2026-12-06`。草稿：#463。

## 1. 触发项：`authorization-config-network-review`

诊断按文件名把 `docs/defect-ledger/2026-11-30-gain-envelope-channel-zero.json` 标为“授权/凭据/配置/网络相关实现文件”，原因是文件名中的 `envelope` 命中了规则里的 `env`。

| 文件 | 性质 | 复审结论 |
| --- | --- | --- |
| `docs/defect-ledger/2026-11-30-gain-envelope-channel-zero.json` | 新增的缺陷记录（JSON 文档，字段为 date / issue / class / what / escaped / mechanism） | 只描述“选择 0 号声道并应用 0 dB 增益包络时，渲染核对把单声道与整轨混音比较而误报失败”这一已修复缺陷及其对应测试，不含可执行代码、凭据、配置或网络端点；不被任何脚本加载。与授权、凭据、网络行为无关。 |

## 2. 安装范围内的其他变化

整库安装（无 `source.path`）。上游共 122 个路径变化（新增 41、修改 80、删除 1），主要在 `scripts/`（26%）、`docs/design-decisions.d/`、`docs/defect-ledger/`、`tests/` 与 `.github/`。

- `scripts/` 与 `mcp/` 共 43 个文件、+1605/−297 行，均为 FFmpeg 工具逻辑与共用模块调整（渲染、静音检测、场景、核验等）。新增行中未出现 `urllib`、`requests`、`http.client`、`socket`、`shell=True`、`os.system`、`eval`/`exec`、环境变量读取、token/secret/cookie 等网络或凭据相关调用。
- 根 `package.json` 仅版本 `4.31.0 → 4.40.9` 并在发布文件列表中加入 `references/architecture.md`；仍无任何 dependencies/devDependencies/optionalDependencies/peerDependencies，scripts 与 license 未变。去掉 version 后的身份 SHA-256 `c636be28272f155295be9bf253eda9a6c54dae6fc182bdd3ce5e688222fb59d4` 由 `acceptedDependencyIdentities` 绑定。
- 根 `LICENSE`（MIT，blob `6d76d5f6`）两 pin 相同；`SKILL.md` 与 `skills/ffmpeg-skill/SKILL.md` 只有正文变化，稳定 frontmatter 未变。
- 既有 13 个 `excludePaths` 演示媒体与 `budgetExemptPaths`（`tests/test_contract.py`）沿用。

## 3. 审核边界

本复审为只读源码与元数据核验，未执行上游脚本或 FFmpeg；不构成软件安全认证或转码运行验收，也不自动延伸到未来快照。
