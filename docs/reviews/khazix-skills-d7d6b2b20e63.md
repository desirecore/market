# khazix-skills 上游更新专项复核（`76fc0f8e8245` → `d7d6b2b20e63`）

- 复核日期：2026-12-11
- 上游仓库：`https://github.com/KKKKhazix/khazix-skills.git`
- 旧 pin：`76fc0f8e8245b40a809d8eed89b27f04cbcf81bb`
- 新 pin：`d7d6b2b20e6372e9be012d57897b7113d49b4f96`
- 安装范围：合集 7 个子技能（`agent-cast`、`aihot`、`hv-analysis`、`khazix-writer`、`leader`、`neat-freak`、`storage-analyzer`）
- 关联草稿 PR：#513

## 1. 许可证与合集结构复核

- 仓库根 `LICENSE`（MIT，SHA-256 `b7f53d07ea4ae2eef26a4f8b28cb7d4df95586e2aa713df408f1ffde9f5a0fea`，1078 字节，Copyright 2026 数字生命卡兹克）逐字节未变。
- `aihot/LICENSE`（MIT，SHA-256 `0fa36ff9f01aaa76bce32e5ebe7aa131efb315d1505822e7c11010855f218658`，Copyright 2026 Virxact）逐字节未变。
- 合集新增第 7 个子技能 `agent-cast`（原 6 个子技能均保留）。已在 `skills/khazix-skills/collection-child-overrides.json` 补齐 `agent-cast` 中英文简介并由 `scripts/gen-collection-children.py` 同步生成子项列表。
- 原位于 `neat-freak/evals/` 下的评测夹具（含此前需要 `excludePaths` 的 5 个 `AGENTS.md` 软链接，以及触发 `authorization-config-network-review` 的 4 个静态评测夹具路径 `neat-freak/evals/fixtures/eval-2-memory-conflict/workspace/notesapp/src/auth.ts`、`eval-3-cold-start/workspace/analytics_dashboard/.env`、`eval-4-cross-project/workspace/auth-center/.env.example`、`eval-5-governance/workspace/pdf-tools/.env`）已整体迁移至安装范围之外的 `tests/evals/neat-freak/`。因旧快照 `76fc0f8e8245` 仍包含上述 5 个软链接，本次过渡更新暂时保留 `excludePaths` 供旧快照树遍历，新快照安装范围内已无任何软链接；同时在行为复核中确认该 4 处路径为从安装范围移除的评测夹具。

## 2. 新增与变更内容只读复核

- **`agent-cast`（新增子技能）**：
  - `SKILL.md` / `README.md` / `scenes/*.md` / `references/extend.md`：按需编排本机已安装的其他 AI 编程助手（Claude、Codex、Gemini、ACP 工具等），明确要求仅在用户点名或同意时调用其他助手。
  - `agents.json`：声明 15 个常见本地 CLI 成员的可执行文件探测名称与默认启动参数。
  - `cast.py`（2059 行，纯 Python 标准库）：无 `urllib`/`http`/`socket`/`shell=True`/`eval`/`exec`/`os.system`；配置存于本机 `~/.config/agent-cast/config.json`（不存密钥）；可选用户指定 `--env-file` 时若权限过宽会提示改为 `chmod 600`；子进程一律采用列表参数启动并具备超时与进程组清理。
- **`aihot`**：`SKILL.md` 仅补充 `curl` 请求需带 `--compressed` 参数（避免 406），稳定 frontmatter 未变；`manifest.sha256` 同步更新。
- 其余 5 个子技能（`hv-analysis`、`khazix-writer`、`leader`、`neat-freak` 核心说明与脚本、`storage-analyzer`）稳定 frontmatter 均未变更。

本次复核为静态源码只读审阅，不执行上游代码，不代表软件安全认证或运行验收。

## 3. 官方 DesireCore `v10.0.220` 合集实装回读

- 客户端制品：`desirecore/agent-os` 官方 `DesireCore_arm64_10.0.220.zip`（SHA-256 `503847696dac2e9a01b0c327f1e3b61438b5ec0744886c88321ad24e49ba40b5`），包含已核验合集附带通知实现 `28128a15b3abd76e1529b983ca8a921bdfe9ff30`（`tree: e8c1321e6a098eb905f4646b2027bc7b2259ca6b`）。
- 观测时间：`2026-12-11T02:56:13Z`（干净独立 `DESIRECORE_HOME` 目录）。
- 安装响应：`POST /api/market/skills/khazix-skills/collection/apply`（选齐全部 7 个子项）返回 `HTTP 200`，7 项均安装成功。
- 落盘与 `skills.lock` 回读（全部 7 项 `sourceRef = d7d6b2b20e6372e9be012d57897b7113d49b4f96`）：
  - `agent-cast`：附带 `LICENSE`（`b7f53d07…`），`contentDigest: 2720976622db49ad0ba8c5766aea15da76c9a7c9edee0d9415563722e8bd1fd6`
  - `aihot`：保留自有 `aihot/LICENSE`（`0fa36ff9…`），无冲突附带 **`LICENSE.collection-root`**（`sourceName: LICENSE`，`sha256: b7f53d07…`），`contentDigest: b2c4b4c95d8965cdda092e75ee64be53d78e7872db2c1d0d57fc80cb38970b72`
  - `hv-analysis`：附带 `LICENSE`（`b7f53d07…`），`contentDigest: d5dd7ad6f03827ce16838e3f5c3fe910a828b18216d5462d693bf22f60136429`
  - `khazix-writer`：附带 `LICENSE`（`b7f53d07…`），`contentDigest: 5d6ca13e44c68a5e11b8c7dd7659f54f454f1a0940b61ff4e1d2517d664b75c0`
  - `leader`：附带 `LICENSE`（`b7f53d07…`），`contentDigest: b14abb20bc6224b3e3e937968522fd7fcab56d918673a676777beba357871e70`
  - `neat-freak`：附带 `LICENSE`（`b7f53d07…`），`contentDigest: 385fe04478b36e29befd5faba9eb3b225960675362ea56884973d6995101ddb9`
  - `storage-analyzer`：附带 `LICENSE`（`b7f53d07…`），`contentDigest: bdaf1c75f018724d99c138a6f82a3b1ad53631b084cbe1ae3f2ea548353a04ae`
- 因 `aihot` 存在自有 `LICENSE` 重名处理，本回读不启用 `allowCarryForwardWhenUnchanged`，仅绑定当前精确 pin。
