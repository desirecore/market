# dingtalk-cli 合集上游更新专项复核（`d16ee1e45caf` → `f3d1119d551c`）

- 复核日期：2026-12-13
- 审核人：`mashagua`
- 上游仓库：`https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli.git`
- 旧 pin：`d16ee1e45cafd9a3b60dea8d4b2fcac5e941ad7c`
- 新 pin：`f3d1119d551cc561875e8f449e5a2f4204d0a423`
- 安装范围：16 个 `skills/multi/dingtalk-*` 合集子技能
- 关联旧草稿 PR：#524

## 1. 许可证、合集成员与安装子树只读复核

- 仓库根 `LICENSE`（Apache-2.0，SHA-256 `1d951e8ca1019e1ad6fc14b8450df1b7ba788b9f242002873ca79df70ee376fd`，10,098 字节）与根 `NOTICE`（SHA-256 `b7d8a7d7c3c61cb0d4d78fa422fb81028c76d0e7ff1a23b1be68f058a9920d80`，5,474 字节）均逐字节未变；`skills/multi/dingtalk-aicard` 子目录自带 `LICENSE` 与 `NOTICE` 亦逐字节未变。
- 合集成员集合保持 16 项不变，安装子树内仅更新 Markdown 指引文档（无可执行脚本变更），其中仅 2 个子技能的 `SKILL.md` frontmatter `description` 发生变化：
  1. `skills/multi/dingtalk-event`：新增监听宜搭审批/普通表单变化，以及会议开始/入会/结束/邀请事件（附 `references/event-meeting.md`、`references/event-yida.md`）；
  2. `skills/multi/dingtalk-minutes`：新增读取语音备忘、AI 通话、AI 对话和对讲记录的触发场景说明。
- 已在 `collection-child-overrides.json`、`entry.json` 与 `catalog-metadata.v1.json` 中同步更新该两项的中英文 `shortDesc`/`summary`，并在 `acceptedDescriptionAndLocales` 精确绑定。

## 2. 官方 DesireCore `v10.0.220` 全量 16 子项实装通知回读

- 客户端制品：`desirecore/agent-os` 官方 `DesireCore_arm64_10.0.220.zip`（SHA-256 `503847696dac2e9a01b0c327f1e3b61438b5ec0744886c88321ad24e49ba40b5`，包含已核验合集通知附带实现 `clientCommit: 28128a15b3abd76e1529b983ca8a921bdfe9ff30`，`clientTree: e8c1321e6a098eb905f4646b2027bc7b2259ca6b`）。
- 观测时间：`2026-12-13T13:39:04Z`（干净独立 `DESIRECORE_HOME`）。
- 安装响应：`POST /api/market/skills/dingtalk-cli/collection/apply`（全选 16 个子技能）→ `HTTP 200`。
- 落盘与 `skills.lock` 逐项回读：
  - 15 个无自带许可文件的子技能落盘均附带根 `LICENSE`（`1d951e8ca1019e1ad6fc14b8450df1b7ba788b9f242002873ca79df70ee376fd`）与根 `NOTICE`（`b7d8a7d7c3c61cb0d4d78fa422fb81028c76d0e7ff1a23b1be68f058a9920d80`）；
  - `dingtalk-aicard` 完整保留自身 `LICENSE` 与 `NOTICE`，同时无冲突附带 `LICENSE.collection-root` 与 `NOTICE.collection-root`；
  - 全部 16 项 `sourceRef = f3d1119d551cc561875e8f449e5a2f4204d0a423` 与各自 `contentDigest` 均记录于 `special-review.v1.json`（不跨 pin 自动延续）。
- 本复核未执行上游程序；`dws` CLI 安装与钉钉 OAuth 登录仍由使用者自行完成，不构成软件安全认证。
