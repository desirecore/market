# AWS Agent 工具包合集的目录复核与安装副本核验

2026-12-26，`codex:static-review` 对照 [AWS 上游差异](https://github.com/aws/agent-toolkit-for-aws/compare/e8c630949189f03b3dd77388c86b06a7f2f911a9...554ab0a7d67c5f12181c09873c1cf19afa3b270a)，复核了 [139 个子技能](../../skills/aws-agent-toolkit/entry.json)。下列结果仅适用于 `554ab0a7d67c5f12181c09873c1cf19afa3b270a`。

## 清单和依赖

- 从 `skills/` 目录发现 139 项，排除 `plugins/` 副本。原有 118 项中移除 5 个旧 ID，保留 113 项，其中 `aws-amplify` 移至 `skills/core-skills/`。新增 26 项。90 项有可归一的顶层版本，其余 49 项按合集生成规则保持未知。
- 检查了新增项的说明、依赖和安装范围，并同步了这 26 项及 29 项上游简介有变的原有技能的中英文摘要。核对了 `entry.json`、`collection-child-overrides.json` 与 [目录元数据](../../skills/aws-agent-toolkit/catalog-metadata.v1.json) 的镜像。可运行 `uv run scripts/gen-collection-children.py --check aws-agent-toolkit` 重验。
- 子目录可能包含可执行脚本。Spark 诊断依赖专用 MCP 服务，评估器迁移需要独立工具链，计费、账号注册、策略提交与资源变更需要确认授权和费用。市场条目不提供账号、外部软件许可或服务。

## 文件范围和自动审核限制

完整上游树有 6,160 个文件，共 79,725,086 字节，低于客户端默认的 100,000 项与 200 MiB 检出上限。139 个子目录共 2,308 个普通文件、29,987,993 字节，不含 `skills/README.md`。这一文件数超过 `scripts/catalog/audit_skill_update.py` 的 2,000 文件自动审核上限。本次没有调整预算、排除安装文件或生成自动审核成功回执。

按 `git ls-tree -rlz` 读取固定提交中所有子目录，将仓库相对路径映射到 `[mode, blob ID, 字节数]`，按 Python 的 `json.dumps(manifest, sort_keys=True).encode()` 序列化。清单 SHA-256 为 `a798b1d047c5f70a4d6d9cdd7b5fedbd84aa8cf5f0cb5ad1ce2c2a6d58242dd1`。

## 安装副本和根通知

使用 DesireCore `v10.0.220` 标签源码（提交 `109679f985346a1b01837a48cb3ee930a76c9d71`），登记最低客户端版本为 `10.0.220`。在 [专项记录](../../skills/aws-agent-toolkit/special-review.v1.json) 中，`clientCommit` 标识已核验的合集安装实现 `28128a15b3abd76e1529b983ca8a921bdfe9ff30`，已确认该提交是实测标签的祖先。

1. 对每个子项，以固定上游的子目录和临时目标路径调用 `stageMarketSkillDirectory`。将 `sourceRef` 设为固定提交，将 `attachNoticeFilesFrom` 设为上游仓库根目录。
2. 用 `commitStagedSkillDirectory` 落盘到隔离目录，以空回调替代用户安装记录写入。调用 `computeCapabilityInstalledContentDigestAsync` 回读每项摘要，与暂存结果核对。专项记录中的 `scopes` 保存了 139 项结果，观测时间为 `2026-12-26T00:35:03Z`。
3. 逐项比对落盘相对路径、字节数和 Git blob ID。全部 2,586 个文件（31,407,044 字节）与 2,308 个源文件及 278 份附加通知一致，未发现遗漏、额外文件或重名冲突。每项均核对了以下两个文件的 SHA-256，根文件与旧提交逐字节一致。

| 根文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `LICENSE`（Apache-2.0） | 10,142 | `09e8a9bcec8067104652c168685ab0931e7868f9c8284b66f5ae6edae5f1130b` |
| `NOTICE` | 67 | `d4290ed64c2edd0fce1d84e3f9dfb2881240fe534def76b8cd29ed6af683e287` |

专项记录通过 Draft 7 结构检查和 `accept_client_attached_notices` 范围核对。此次核验没有调用桌面安装界面或 HTTP 接口，没有读写用户的 `skills.lock`，也没有执行上游代码、访问云账户或验证业务结果。静态复核不构成软件安全认证，通知证据不跨提交延续。
