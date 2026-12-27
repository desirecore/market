# Open Code Review 双模式技能准入与通知回读复审（`6678704e617c`）

- 复核日期：`2026-12-27`
- 复核人：`mashagua`
- 上游仓库：`https://github.com/alibaba/open-code-review.git`
- 固定快照：`6678704e617c22fdfd339dddf45b8a8d2fe8e99e`（`main`）
- 许可证：`Apache-2.0`（根 `LICENSE` SHA-256：`1945665fdb6968a66ea29438ddee0aee23035365c862e5c4a75b62b303340acf`；上游仓库根目录不存在根 `NOTICE` 文件）
- 收录条目：
  - `open-code-review`（`source.path: "skills/open-code-review"`）
  - `open-code-review-delegate`（`source.path: "skills/open-code-review-delegate"`）

## 1. 安装子目录静态审查

1. **`skills/open-code-review`（共 2 个普通文件）**：
   - `SKILL.md`（17,139 字节）：声明 `name: open-code-review`、`license: Apache-2.0`、`metadata.version: "1.0.0"`。定义原生 OCR 混合审查工作流（默认只读输出发现与行为影响分析，仅在用户明确要求修复时才改动代码；当缺少独立 OCR 模型凭证时提示用户本地配置或经用户同意切换至 `open-code-review-delegate`，禁止在对话中索取明文密钥）。
   - `scripts/review_pr.py`（13,797 字节，`SPDX-License-Identifier: Apache-2.0`，仅使用 Python 3 标准库）：仅在评审 GitHub PR 时调用，使用 `gh pr view` 与隔离裸仓库/游离工作树（`~/.cache/open-code-review/pr`）冻结 PR 快照，显式禁用 Git hooks（`core.hooksPath=/dev/null`）、通过稀疏检出剥离 PR 分支自带的 `.opencodereview` 规则、在检测到配置了 MCP Server 或 PR 改动 `.gitignore`/`.gitmodules`/`.gitattributes` 时安全中止，并要求用户明确同意后才执行 `--cleanup`。
2. **`skills/open-code-review-delegate`（共 1 个普通文件）**：
   - `SKILL.md`（12,150 字节）：声明 `name: open-code-review-delegate`、`license: Apache-2.0`、`metadata.version: "1.0.0"`。仅调用本地 `ocr delegate preview` 与 `ocr delegate rule` 获取待审文件列表及多语言规则分组，由当前宿主 Agent 模型完成代码差异审查，无随包脚本，无需单独配置 OCR 模型端点。

## 2. 前置条件与职责边界

- 两项技能均以 ADR-038 第三方源码指针（`entry.json` + `catalog-metadata.v1.json`）收录，不打包或代分发 `@alibaba-group/open-code-review` CLI 二进制。
- 用户需自行准备 Git >= 2.41 及本地 `ocr` CLI（`npm install -g @alibaba-group/open-code-review` 或上游 GitHub Release 二进制）；原生模式需用户在本地配置支持的 LLM 提供商，GitHub PR 模式另需 Python 3 与已登录的 `gh`。

## 3. DesireCore `v10.0.220` 根许可证安装附加回读

在隔离环境使用已核验客户端实现 `v10.0.220`（提交 `109679f985346a1b01837a48cb3ee930a76c9d71`，目录树 `f23ce58f991b00e9c294f733642640fdc8b5d990`）调用 `stageMarketSkillDirectory` + `commitStagedSkillDirectory` 对两个子目录执行真实落盘回读（观察时间 `2026-12-27T08:59:09Z`）：

| 条目 ID | 子目录路径 | `contentDigest` | 落盘 `LICENSE` SHA-256 |
| --- | --- | --- | --- |
| `open-code-review` | `skills/open-code-review` | `01bd1249349cf2730d0c1c1ffb063efa9cda05973af71dff79f8707af982fe29` | `1945665fdb6968a66ea29438ddee0aee23035365c862e5c4a75b62b303340acf` |
| `open-code-review-delegate` | `skills/open-code-review-delegate` | `40c535b6b3feea6b11ffaa8572e210e11a97295abc7e37778be060f45e572df7` | `1945665fdb6968a66ea29438ddee0aee23035365c862e5c4a75b62b303340acf` |

因上游仓库无根 `NOTICE` 文件（仅单根 `LICENSE`），且两个安装子目录均不依赖上游仓库根目录的 Go/npm CLI 构建清单，已在各自 `special-review.v1.json` 中登记 `allowCarryForwardWhenUnchanged: true` 与 `allowOutOfScopeRootDependencyCarryForward: true`。
