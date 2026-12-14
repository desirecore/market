# reverse-engineer-anything 上游更新专项复核（`57f4e3c4bd75` → `22f3292724fd`）

- 复核日期：2026-12-13
- 审核人：`mashagua`
- 上游仓库：`https://github.com/morluto/rea.git`
- 旧 pin：`57f4e3c4bd7577336f344f5ec5b14a5ea0c9ce6b`
- 新 pin：`22f3292724fdc3f0011ceadfdda230f961cbdb59`
- 安装范围：`.agents/skills/reverse-engineer-anything`
- 关联旧草稿 PR：#540

## 1. 根许可证与 `licenses/` 第三方许可目录复核

- 仓库根 `LICENSE`（MIT，SHA-256 `798f9e4d18e49b30bf2f12696c8ced73dc4e1413da375a333d01281543a1ea8b`，1,064 字节）在两个 pin 上逐字节未变。
- 根 `licenses/` 目录（清单摘要 `f88c0f6cf2498f2b380f6d7ce89d94afaf995e7ef4da83b3b02fadfd28c4bc26`）：
  - 新增 `licenses/dotnet-wpf-MIT.txt`（BAML 解码参考来源 MIT 声明）与 `licenses/napi-rs-MIT.txt`（`@napi-rs/lzma` 上游 MIT 声明）；
  - `licenses/protobuf-es-v2.16.0-LICENSE.txt` 随依赖升级重命名为 `licenses/protobuf-es-v2.17.0-LICENSE.txt`（内容不变）；
  - 同步刷新 `licenses/npm-dependencies.txt`、`licenses/npm-runtime-notices.txt`、`licenses/upstream-sources.json` 与 `licenses/README.md`，显式标注缺失原始版权文件的传递依赖缺口。
- DesireCore 市场仅安装 `.agents/skills/reverse-engineer-anything` 技能说明子树，不分发或安装仓库根 npm 依赖、CLI 或 `licenses/` 目录。

## 2. 依赖清单与安装子树只读复核

- `package.json`（去版本规范化摘要 `207be9c4f3f06dd0fd83a67c3a70514d71c738bf82f4be3278e7c0c040806ceb`，包版本 `7.0.0`）与 `package-lock.json`（blob `943549f49285efd51e3d6283686a941a4a29e028`）：Node.js 引擎范围保持 `^22.23.4 || ^24.22.1 || >=26.12.1`，同步把目录 `compatibility.requirements` 中的 `rea-agents` 参考版本更新为 `7.0.0`。
- `.agents/skills/reverse-engineer-anything/`（共 9 个 Markdown 文档，`SKILL.md` 稳定 frontmatter 未变）：仅补充目标失败恢复分级、授权更新命令（须展示计划并获用户批准后才写入）、`--detail complete` 证据保存及 `.NET` BAML / Protobuf / 固件参考说明，无新增可执行脚本。

## 3. 官方 DesireCore `v10.0.220` 实装通知回读

- 客户端制品：`desirecore/agent-os` 官方 `DesireCore_arm64_10.0.220.zip`（SHA-256 `503847696dac2e9a01b0c327f1e3b61438b5ec0744886c88321ad24e49ba40b5`），对应 `v10.0.220`（`clientCommit: 109679f985346a1b01837a48cb3ee930a76c9d71`，`clientTree: f23ce58f991b00e9c294f733642640fdc8b5d990`）。
- 观测时间：`2026-12-13T13:38:01Z`（干净独立 `DESIRECORE_HOME`）。
- 安装响应：`POST /api/market/skills/reverse-engineer-anything/install` → `HTTP 200 {"success":true,"installedVersion":"63.0.0"}`。
- 落盘与 `skills.lock` 回读：`sourceRef = 22f3292724fdc3f0011ceadfdda230f961cbdb59`，`contentDigest = f8b1e0c38019a489b8a04f51f07c685465e9e91f33ce6d8916a86e96224631f0`，落盘 `LICENSE`（1,064 字节）与 `attachedNotices` SHA-256 均为 `798f9e4d18e49b30bf2f12696c8ced73dc4e1413da375a333d01281543a1ea8b`，无同名冲突。
- 因仓库根仅需交付单一 MIT `LICENSE`（无根 `NOTICE`），同步设置 `requiredClientVersion: "10.0.220"` 并开启 `allowCarryForwardWhenUnchanged: true`（仅在根 `LICENSE` 逐字节不变且子树顶层无同名通知冲突时延续）。本复核未执行上游代码，不构成软件安全认证。
