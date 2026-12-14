# impeccable 上游更新专项复核（`2c8eadfe116f` → `6a5c946804d4`）

- 复核日期：2026-12-13
- 审核人：`mashagua`
- 上游仓库：`https://github.com/pbakaus/impeccable.git`
- 旧 pin：`2c8eadfe116fd49e53ac8bc7e0b90495758335e5`
- 新 pin：`6a5c946804d4429fbc04662917b5f1d1cd276be9`
- 安装范围：`plugin/skills/impeccable`
- 关联旧草稿 PR：#527

## 1. 许可证与根 `NOTICE.md` 变更复核

- 仓库根 `LICENSE`（Apache-2.0，SHA-256 `02bb8c3b4e70190e3986c0404ad2fd8d639b4f534252d82379cc1b502b6d1812`，10,766 字节）逐字节未变。
- 仓库根 `NOTICE.md`（SHA-256 `8c71f64b2cfcfedcb927ae7e3ef2220279f5c516611d3f5487b291add8cc1308`，1,966 字节）：保留既有 `platform-design-skills`（MIT）、`Albert Sans` / `Alumni Sans`（SIL OFL 1.1）与浏览器扩展 `extension/walks/consent-rules.js` 的 DuckDuckGo `autoconsent`（MPL-2.0，不在 `plugin/skills/impeccable` 安装子树内，且声明仓库其余部分仍为 Apache-2.0），仅在 `extension/fonts/` 段落新增 `JetBrains Mono`（SIL OFL 1.1）字体归属说明。

## 2. 依赖清单与安装子树只读复核

- `package.json`（去版本规范化摘要 `85572bd8ec96d3f08792bd98af16204425755837c7bd44d297f230daebfb3caf`）：包版本 `4.13.1` → `4.13.8`，5 个平台可选二进制包 `@impeccable/cli-*` 由 `0.1.35` 升至 `0.1.42`。
- `Cargo.toml`（blob `bafc20e1bbe3459ecaa561bd2ed2580f2b293b8f`）与 `Cargo.lock`（blob `dc445981240382618292b0026279f03f2aa858b2`）：workspace 版本同步升至 `0.1.42`。
- `plugin/skills/impeccable`：
  - `SKILL.md`：`version` `4.13.1` → `4.13.8`，其余稳定 frontmatter（含 `description`）未变。
  - `scripts/VERSION` 与 `scripts/engine-checksums.txt`：同步更新至 `0.1.42` 对应各平台 SHA-256 校验值，维持 fail-closed 摘要校验。
  - `scripts/impeccable` 与 `scripts/impeccable.cmd`：新增受限沙箱/离线环境下的只读 `PRODUCT.md`/`DESIGN.md` 上下文回退提示，以及仅在用户显式确认后才执行的 Codex hooks 安装提示，未自动下载或放宽二进制校验。
  - `scripts/data/font-index.json`：维持既有排版数据文件预算豁免。

## 3. 官方 DesireCore `v10.0.220` 双通知实装回读

- 客户端制品：`desirecore/agent-os` 官方 `DesireCore_arm64_10.0.220.zip`（SHA-256 `503847696dac2e9a01b0c327f1e3b61438b5ec0744886c88321ad24e49ba40b5`），对应 `v10.0.220`（`clientCommit: 109679f985346a1b01837a48cb3ee930a76c9d71`，`clientTree: f23ce58f991b00e9c294f733642640fdc8b5d990`）。
- 观测时间：`2026-12-13T13:38:23Z`（干净独立 `DESIRECORE_HOME`）。
- 安装响应：`POST /api/market/skills/impeccable/install` → `HTTP 200 {"success":true,"installedVersion":"4.13.8"}`。
- 落盘与 `skills.lock` 回读：
  - `sourceRef`: `6a5c946804d4429fbc04662917b5f1d1cd276be9`
  - `contentDigest`: `c67cca916944e92cd76aef51a9efee04a1829408044a68d973e58be009ab67fc`
  - `LICENSE`：`sha256=02bb8c3b4e70190e3986c0404ad2fd8d639b4f534252d82379cc1b502b6d1812`（10,766 字节，无重名冲突）
  - `NOTICE.md`：`sha256=8c71f64b2cfcfedcb927ae7e3ef2220279f5c516611d3f5487b291add8cc1308`（1,966 字节，无重名冲突）
- 该双通知回读仅绑定当前精确 pin，不跨 pin 延续。本复核未执行上游代码，不构成软件安全认证。
