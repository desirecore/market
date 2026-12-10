# impeccable 上游更新专项复核（`2fc5e1459efb` → `2c8eadfe116f`）

- 复核日期：2026-12-10
- 上游仓库：`https://github.com/pbakaus/impeccable.git`
- 旧 pin：`2fc5e1459efbbf06d92c7306517c286bf12490cf`
- 新 pin：`2c8eadfe116fd49e53ac8bc7e0b90495758335e5`
- 安装范围：`plugin/skills/impeccable`
- 关联草稿 PR：#465

## 1. 许可证与根声明复核

- 仓库根 `LICENSE`（Apache-2.0，SHA-256 `02bb8c3b4e70190e3986c0404ad2fd8d639b4f534252d82379cc1b502b6d1812`，10766 字节）逐字节未变。
- 仓库根 `NOTICE.md`（SHA-256 `01bf53e5d24d64e19e9e1c33b24c37cef0d314323df7bf678c6ba22d4528a115`，1731 字节）逐字节未变。

## 2. 依赖清单变化复核

- `package.json`（规范化摘要 `9300cfcb5290bdbeb9ddc99d78968d64ab41b5d3f6944e7728d97c281cdf8c5d`）：版本 `4.11.1` → `4.13.1`，`optionalDependencies` 中 5 个平台包 `@impeccable/cli-*` 由 `0.1.31` 升级至 `0.1.35`，新增开发脚本 `try-branch`，无新增外部运行时依赖。
- `Cargo.toml`（blob `8e4e1834cf459b41c04b5bc7a63ca11e615d5231`）：workspace 版本 `0.1.31` → `0.1.35`，新增两个仓库内部 workspace crate（`crates/shot`、`crates/distill`）。
- `Cargo.lock`（blob `fa7e07aebbe96ab2b604c49e37fe71e07b4fbb6e`）：仅将内部 workspace crate 版本升级至 `0.1.35` 并登记上述两个内部 crate，无第三方依赖图变化。

## 3. 安装子树（`plugin/skills/impeccable`）只读内容复核

- `SKILL.md`：仅 `version` 由 `4.11.1` 升级至 `4.13.1`，其余稳定 frontmatter 未变。
- `scripts/VERSION` 与 `scripts/engine-checksums.txt`：同步更新至 `0.1.35` 对应 5 平台二进制 SHA-256 校验值，维持 fail-closed 校验。
- `scripts/impeccable` 与 `scripts/impeccable.cmd`：
  - 新增对 `~/.impeccable/bin/impeccable` 版本探测一致性校验（避免升级技能后静默运行旧版二进制）；
  - Windows 启动脚本新增 `NoDefaultCurrentDirectoryInExePath=1` 与 `where $PATH:...` 隔离，加固防护当前目录劫持（#1735）。
- `scripts/live-browser.js`：新增 5 行 toast 提示处理服务端 `manual_edit_apply_unavailable` 响应。
- `reference/{audit,audit.native,critique,foundations,init,live}.md`：常规评审/审计参考文档微调。
- `scripts/data/font-index.json`：维持既有排版数据文件预算豁免。

本次复核为静态源码只读审阅，不执行上游代码，不代表软件安全认证或运行验收。

## 4. 官方 DesireCore `v10.0.220` 双通知实装回读

- 客户端制品：`desirecore/agent-os` 官方 `DesireCore_arm64_10.0.220.zip`（SHA-256 `503847696dac2e9a01b0c327f1e3b61438b5ec0744886c88321ad24e49ba40b5`），对应源码标签 `v10.0.220`（`clientCommit: 109679f985346a1b01837a48cb3ee930a76c9d71`，`clientTree: f23ce58f991b00e9c294f733642640fdc8b5d990`）。
- 观测时间：`2026-12-10T14:15:56Z`（干净独立 `DESIRECORE_HOME` 目录）。
- 安装响应：`POST /api/market/skills/impeccable/install` → `HTTP 200 {"success":true,"installedVersion":"4.13.1"}`。
- 落盘与 `skills.lock` 回读：
  - `sourceRef`: `2c8eadfe116fd49e53ac8bc7e0b90495758335e5`
  - `contentDigest`: `faf583fa5f55e107b59b79bef13147cb024d1d5866cd17b1f41460782bf3e6e3`
  - `LICENSE`：`sha256=02bb8c3b4e70190e3986c0404ad2fd8d639b4f534252d82379cc1b502b6d1812`（10766 字节，无重名冲突）
  - `NOTICE.md`：`sha256=01bf53e5d24d64e19e9e1c33b24c37cef0d314323df7bf678c6ba22d4528a115`（1731 字节，无重名冲突）
- 两份目录元数据（`entry.json`、`catalog-metadata.v1.json`）均同步设置 `requiredClientVersion: "10.0.220"`，并声明 `governance.compliance.noticePath: "NOTICE.md"`。该双通知接受仅绑定当前精确 pin，不跨 pin 延续。
