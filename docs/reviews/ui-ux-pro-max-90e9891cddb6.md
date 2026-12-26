# UI/UX Pro Max 上游快照复核（`90e9891cddb6`）

- 复核日期：2026-12-26
- 审核人：`mashagua`
- 上游仓库：`https://github.com/nextlevelbuilder/ui-ux-pro-max-skill.git`
- 旧 pin：`ff766afaf358fc23462bc1c59a0a94839bfcdee4`
- 新 pin：`90e9891cddb678badb49465bb1ebf26bdb868f07`
- 安装范围：合集 7 个子技能（`.claude/skills/banner-design`、`brand`、`design`、`design-system`、`slides`、`ui-styling`、`ui-ux-pro-max`）

## 1. 上游差异与许可

完整 Git 对象比较显示，安装范围内只有 6 个路径变化：`design/scripts/cip/render-html.py` 对品牌名和交付文本做 HTML 转义并新增对应测试；`ui-ux-pro-max/scripts/core.py` 支持 CSS 三位数 hex，并避免把「供电商」误匹配为电商；其余为测试与夹具指纹。7 个子项 `SKILL.md` 与 frontmatter 未变。合集仍发现 7 个声明子项，物理 `SKILL.md` 仍为 13 个。

- 仓库根 `LICENSE` 在两个 pin 上逐字节相同：1,075 bytes，SHA-256 `738f69dfa83db5c347c678fb9d90e560877059f0de93a327c39001bff92dc014`。根目录没有新增 `NOTICE*` / `COPYING*`。
- `ui-styling/LICENSE.txt` 仍为 Apache-2.0 全文，SHA-256 `58d1e17ffe5109a7ae296caafcadfdbe6a7d176f0bc4ab01e12a689b0499d8bd`，与旧 pin 逐字节相同。
- 安装范围内依赖清单未变：`ui-styling/scripts/requirements.txt` 与 `ui-styling/scripts/tests/requirements.txt` blob 相同。
- 7 个子目录顶层仍无完整根 MIT 通知；`ui-styling` 顶层仍只有自有 `LICENSE.txt`。

草稿 [#706](https://github.com/desirecore/market/pull/706) 的阻断原因是旧专项复核绑定 `ff766afaf358`，不能自动延伸到新 pin。仅打开 `allowCarryForwardWhenUnchanged` 不能通过：审计把 `ui-styling` 顶层 `LICENSE.txt` 视为需重新人工复核的同名许可文件。因此本次按当前 pin 重新做安装副本回读，不启用跨快照延续。

## 2. DesireCore `v10.0.220` 合集安装副本回读

- 客户端源码标签：`v10.0.220`（`109679f985346a1b01837a48cb3ee930a76c9d71`，tree `f23ce58f991b00e9c294f733642640fdc8b5d990`）。合集附带通知实现仍绑定已核验提交 `28128a15b3abd76e1529b983ca8a921bdfe9ff30`（tree `e8c1321e6a098eb905f4646b2027bc7b2259ca6b`），该提交是 `v10.0.220` 的祖先。
- 先用同一套 `stageMarketSkillDirectory` / `commitStagedSkillDirectory` 回读旧 pin，7 个 `contentDigest` 与既有 `ff766afaf358` 记录完全一致，确认回读方法未漂移。
- 观测时间：`2026-12-26T02:27:36Z`。对每个子项从空目标暂存并落盘，`attachNoticeFilesFrom` 指向固定快照仓库根。未写入用户目录或 `skills.lock`，未运行上游技能代码。
- 7 项安装副本均出现根 MIT `LICENSE`（SHA-256 `738f69dfa83db5c347c678fb9d90e560877059f0de93a327c39001bff92dc014`）：
  - `banner-design`：`contentDigest: 9f9b2457504d8a07d5f4455c25c6278f3f48c716a62f8b0ac7842ce0e107b0f5`
  - `brand`：`contentDigest: fca24237b7cbc7c3e7d8cc94eef55efdccc9fd0a8510f223a2e8869f5855ce1d`
  - `design`：`contentDigest: 65ac2ffa8eba41855fadd4e4f9aca61ed7f02e64ad0ef027b0555083f2fc9a96`
  - `design-system`：`contentDigest: 27219806abd3905380f7e8e1732696140572b706ee069ef487d8297ec47f8d25`
  - `slides`：`contentDigest: 6671265a3b8a9ea2e86dca5be4396817b8466fa4ca210b93b936822f36a9e42c`
  - `ui-styling`：保留自有 `LICENSE.txt`，并附带根 `LICENSE`（无重名改名），`contentDigest: f8007fbe79445dea9705f33cd04cacdf2bc766be62693833f4370a2c723765a0`
  - `ui-ux-pro-max`：`contentDigest: 0c86ce0a4e78cb0ccf9b45300e138af0a1962d5de2d7a14d6a4944605df6ff23`

因 `ui-styling` 自带 `LICENSE.txt`，本回读不启用 `allowCarryForwardWhenUnchanged`，只绑定当前精确 pin。目录仍要求客户端 `10.0.220`。本次复核记录安装通知交付，不执行上游技能代码，不构成安全认证或运行验收。
