# UI/UX Pro Max 可安装准入复核（`ff766afaf358`）

- 复核日期：2026-12-25
- 审核人：`mashagua`
- 授权：`mashagua` 于 2026-12-25 明确授权将 `skills/ui-ux-pro-max` 从 listing-only 改为 installable
- 上游仓库：`https://github.com/nextlevelbuilder/ui-ux-pro-max-skill.git`
- 固定 pin：`ff766afaf358fc23462bc1c59a0a94839bfcdee4`
- 安装范围：合集 7 个子技能（`.claude/skills/banner-design`、`brand`、`design`、`design-system`、`slides`、`ui-styling`、`ui-ux-pro-max`）

## 1. 许可证与合集结构

- 仓库根 `LICENSE` 是完整 MIT 文本，1,075 bytes，SHA-256 `738f69dfa83db5c347c678fb9d90e560877059f0de93a327c39001bff92dc014`，版权行 `Copyright (c) 2024 Next Level Builder`。
- 7 个入选子目录在上游树中都没有这份完整 MIT 通知。合集发现保留 `.claude/skills` 路径；`cli/assets/skills` 中 6 个重复 ID 由生成器跳过。
- `ui-styling/LICENSE.txt` 是 Apache-2.0 全文，SHA-256 `58d1e17ffe5109a7ae296caafcadfdbe6a7d176f0bc4ab01e12a689b0499d8bd`，附录版权持有人仍是未填写的 `[yyyy] [name of copyright owner]`。
- `ui-styling/canvas-fonts` 有 54 个 TTF、27 个 OFL 文本。29 个字体家族中，`IBMPlexSerif` 与 `InstrumentSerif` 没有对应 OFL 文件。这些第三方字体与 Apache 文本随 `ui-styling` 安装，根 MIT 不能替代它们自己的通知。
- 上游结构、演示/预览资源、字体和 LICENSE 文件均未改动。

## 2. 官方 DesireCore `v10.0.220` 合集实装回读

- 客户端制品：官方 Linux `DesireCore_amd64_10.0.220.deb`，版本 `10.0.220`。合集附带通知实现绑定已核验提交 `28128a15b3abd76e1529b983ca8a921bdfe9ff30`（tree `e8c1321e6a098eb905f4646b2027bc7b2259ca6b`）。
- 观测时间：`2026-12-25T05:06:27Z`（干净独立 `DESIRECORE_HOME`）。
- 安装响应：`POST /api/market/skills/ui-ux-pro-max/collection/apply` 选齐全部 7 个子项，返回成功，7 项均安装。
- 落盘与 `skills.lock` 回读：全部 7 项 `sourceRef = ff766afaf358fc23462bc1c59a0a94839bfcdee4`，安装副本均出现根 MIT `LICENSE`（SHA-256 `738f69dfa83db5c347c678fb9d90e560877059f0de93a327c39001bff92dc014`）。
  - `banner-design`：附带 `LICENSE`，`contentDigest: 9f9b2457504d8a07d5f4455c25c6278f3f48c716a62f8b0ac7842ce0e107b0f5`
  - `brand`：附带 `LICENSE`，`contentDigest: fca24237b7cbc7c3e7d8cc94eef55efdccc9fd0a8510f223a2e8869f5855ce1d`
  - `design`：附带 `LICENSE`，`contentDigest: 019b7613d427c0fa3c3073e840db0f8c6d1f15c1cc4a931cf3fed1219734015c`
  - `design-system`：附带 `LICENSE`，`contentDigest: 27219806abd3905380f7e8e1732696140572b706ee069ef487d8297ec47f8d25`
  - `slides`：附带 `LICENSE`，`contentDigest: 6671265a3b8a9ea2e86dca5be4396817b8466fa4ca210b93b936822f36a9e42c`
  - `ui-styling`：保留自有 `LICENSE.txt`，并附带根 `LICENSE`（无重名改名），`contentDigest: f8007fbe79445dea9705f33cd04cacdf2bc766be62693833f4370a2c723765a0`
  - `ui-ux-pro-max`：附带 `LICENSE`，`contentDigest: be5f48543ecf421caee55fa5dca18bce3fad59ed8aac10fc4f48e315b4a147cb`
- 因 `ui-styling` 自带 `LICENSE.txt`，本回读不启用 `allowCarryForwardWhenUnchanged`，只绑定当前精确 pin。
- 目录要求客户端 `10.0.220`。

本次复核记录安装通知交付与许可缺口，不执行上游技能代码，不构成安全认证或运行验收。

## 3. 按子项复验与字体通知（2026-12-26）

在隔离目录使用 v10.0.220 标签源码的 `stageMarketSkillDirectory` 和 `commitStagedSkillDirectory` 分别复制 7 个子项，每项从空目标开始。逐个重读安装目录，7 个内容摘要和所附文件均与第 2 节一致。未写入用户目录或客户端锁文件，未运行技能代码。单独选择能完成文件安装，但执行 design-system 仍需另选 brand 和 ui-styling。单独安装时须先检查同级技能，缺少依赖的操作应停止。

对照固定快照逐字节检查安装副本的 `ui-styling/canvas-fonts`，54 个 TTF 和 27 份 OFL 文本均保留。27 份文本均含 OFL 1.1 的许可条件、终止和免责声明。两个没有独立同名通知的家族可用字体信息查看器查看 OpenType `name` 表的 0、13、14 字段。

| 文件 | 数量 | 内嵌版权与许可 |
| --- | ---: | --- |
| IBMPlexSerif | 4 | Copyright 2020 IBM Corp. All rights reserved. · SIL Open Font License 1.1 |
| InstrumentSerif | 2 | Copyright 2022 The Instrument Serif Project Authors · SIL Open Font License 1.1 |

这 6 个文件均保留上述版权、许可版本和链接。同目录可阅读完整的 OFL 1.1 条文（例如 `InstrumentSans-OFL.txt` 中的许可正文，文件头的署名只适用于对应字体）。参阅 [OFL 1.1 第 2 条](https://openfontlicense.org/open-font-license-official-text/)。应保留原字体元数据及随附条款，单独提取或再分发时需重新核对。未新增授权，也未用根 MIT 替代第三方条款。
