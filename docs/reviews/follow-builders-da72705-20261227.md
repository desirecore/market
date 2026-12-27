# Follow Builders 安装范围与第三方信源权利复核（`da72705`）

- 复核日期：`2026-12-27`
- 复核人：`mashagua`
- 关联工单：`desirecore/market#712`（对应 `#703` 合入快照及待处理自动更新 `#718`）
- 固定来源：`https://github.com/zarazhangrui/follow-builders.git` @ `da72705e80b815d08538e3d19afc0e3accf36971`（整仓 22 个跟踪文件，无 `source.path` 子目录）

## 1. 项目自有代码与第三方信源数据的权利边界核对

1. **项目自有指令与脚本**：
   - 仓库包含 `SKILL.md`、`prompts/*.md`、`config/*.json`、`examples/sample-digest.md` 及 `scripts/{prepare-digest.js,deliver.js,generate-feed.js,package.json,package-lock.json}`。
   - 仓库根目录仍**无独立 `LICENSE` 文件**，仅在 `README.md`（Git blob `553608b060f69fa24c130d03e7156d5fcd4626b7`，SHA-256 `ed622ec7b1c36417b3b5d684cb995611ce55c2f1987d8a7a6815c314f4447db7`）末尾保留一行 `## License / MIT`。
   - 上游社区已于 [`zarazhangrui/follow-builders#97`](https://github.com/zarazhangrui/follow-builders/issues/97)（*Licence for the feed files?*）询问能否补齐独立 `LICENSE` 文件以及生成的 `feed-*.json` 是否允许外部项目拉取使用；截至本次复核，该 Issue 仍无上游维护者答复。
2. **安装范围内捆绑的第三方信源快照**：
   - 上游通过 `.github/workflows/generate-feed.yml` 每日将抓取结果直接提交至主分支根目录（以便运行时脚本通过 `raw.githubusercontent.com` 在线读取），共 4 个根数据文件：
     - `feed-podcasts.json`（121,002 字节）：包含第三方播客单集元数据与长篇逐字转录字段（单条 `transcript` 字段达 119,084 字符，经第三方转录服务抓取）；
     - `feed-x.json`（20,078 字节）：包含 15 位创作者简介与近期 X/Twitter 帖文文本；
     - `feed-blogs.json`（122 字节）与 `state-feed.json`（9,092 字节）。
   - `README.md` 的一行 MIT 声明即使涵盖作者自有脚本与提示词，也不能构成对第三方播客完整转录文本或第三方社交帖文的著作权再许可；JSON 顶层键集合不变（原 `acceptedDataOnlyLicenseException` 规则）仅证明数据结构未变，不能作为新增第三方内容已获分发授权的证明。

## 2. 客户端实际安装范围与隔离可行性核对

- 当前 `entry.json` 未设置 `source.path`（因 `SKILL.md` 位于上游仓库根目录，上游未提供仅含代码与提示词的独立子目录）。
- DesireCore 客户端对无 `source.path` 的固定 Git 来源会暂存并复制整个仓库工作树，因此上述 4 个根 JSON 文件会随整仓安装进入本地技能目录；同时本仓库审计脚本中的 `excludePaths` 仅影响仓库侧静态树遍历，客户端安装器当前不会在落盘时按 `excludePaths` 剔除根文件，故不能仅靠审计排除字段宣称已隔离上述数据文件。

## 3. 处置决定与产品边界

1. **撤回自动数据例外并收紧目录准入**：
   - 删除 `skills/follow-builders/special-review.v1.json`（停用 `acceptedDataOnlyLicenseException`，取代旧 `docs/follow-builders-snapshot-review-20261129.md` 的延续例外）及旧自动通过回执 `skills/follow-builders/upstream-audit.v1.json`；
   - 将 `skills/follow-builders/catalog-metadata.v1.json` 的 `governance.availability` 设为 `listing-only`，并将 `entry.json` 与 `catalog-metadata.v1.json` 的 `redistribution` 统一设为 `verify-package-terms`；
   - 新增 `skills/follow-builders/upstream-health-hold.json` 暂缓后续快照推进，并关闭此前由旧规则自动生成的待审更新 PR `#718`；
   - 同步更新中英文目录摘要与详情说明，移除指向旧 `91cccf12` 例外的过期描述。
2. **既有用户数据与客户端入口边界声明**：
   - 本变更仅调整市场目录元数据与自动更新策略，保留既有已安装本地副本和用户配置数据（如 `~/.follow-builders/`），不触发任何自动删除；运行时 Node.js/npm 依赖及 Telegram/Resend 推送仍须用户自备凭据并明确授权。
   - **入口覆盖边界**：将目录设为 `listing-only` 可在普通市场 HTTP 安装路径拦截新安装，并停止每日自动跟进新转录快照；但 Agent 侧 `DiscoverCapabilities` / `InstallCapability` 未复用同一 `availability` 门禁的独立产品缺口仍由 `desirecore/desirecore#9822` 跟进，本记录不宣称所有客户端获取入口均已阻断。
3. **后续恢复 `installable` 的前置条件**：
   - 上游补齐明确许可文件并改为不含第三方转录快照的纯代码/提示词子目录发布（或经核验客户端在安装阶段严格过滤非授权数据文件，且 `desirecore/desirecore#9822` 门禁统一闭环）后，方可针对具体目标快照重新发起准入复审。

_本次复核仅静态检查固定 Git 对象与 JSON 字段结构/长度，未复述第三方转录正文，未执行上游脚本或外部推送。_
