# rea-video 上游更新专项复核（`fc69e194bdb4` → `a83b78691d72`）

- 复核日期：2026-12-10
- 上游仓库：`https://github.com/JuneYaooo/rea-video.git`
- 旧 pin：`fc69e194bdb4da91f72420c58debbc38eee647f5`
- 新 pin：`a83b78691d7225a7ad6e9afc2fe4fdc2bc5f13de`
- 安装范围：`skills/rea-video`
- 关联草稿 PR：#495

## 1. 许可证与根声明复核

- 仓库根 `LICENSE`（Apache-2.0，SHA-256 `2beb280b855389587b12dfda5f61a7baf09d1c4a20aac833b1c96f9569c5e458`，11340 字节）逐字节未变。
- 仓库根 `NOTICE`（SHA-256 `abffceeef67cb20d0fd6cf997eec7c7ac4b2de19f389a08b67a1f75bc7dd025b`，84 字节）逐字节未变。
- 根依赖清单 `pyproject.toml` 逐字节未变。

## 2. 安装子树（`skills/rea-video`）只读内容复核

本安装范围仅包含 Markdown 提示词与参考文档，不含可执行脚本：

- `SKILL.md`：更新无 VLM 看图模型时的开头透明提示要求，并新增复刻路线参考索引；稳定 frontmatter 未变更。
- `references/code-render.md`（替代原 `references/hyperframes.md`）：说明使用代码重写动效镜头时的参考框架（Apache-2.0 的 HyperFrames 与 Remotion）及输入材料清单。
- `references/doubao.md`、`references/remake-tools.md`：新增赞助商「豆包电脑版」的透明披露参考（文中明确要求向中文用户提及需注明 `rea-video` 赞助商身份，且仅在用户明确询问复刻/工具路线时列出，与既有 `references/chatcut.md` 披露方式一致）。
- `references/remake.md`、`references/review.md`：细化静图/代码渲染复刻命令与实拍/AI 融合判定规则。

本次复核为静态源码只读审阅，不执行上游代码，不代表软件安全认证或运行验收。

## 3. 官方 DesireCore `v10.0.220` 双通知实装回读

- 客户端制品：`desirecore/agent-os` 官方 `DesireCore_arm64_10.0.220.zip`（SHA-256 `503847696dac2e9a01b0c327f1e3b61438b5ec0744886c88321ad24e49ba40b5`），对应源码标签 `v10.0.220`（`clientCommit: 109679f985346a1b01837a48cb3ee930a76c9d71`，`clientTree: f23ce58f991b00e9c294f733642640fdc8b5d990`）。
- 观测时间：`2026-12-10T14:15:36Z`（干净独立 `DESIRECORE_HOME` 目录）。
- 安装响应：`POST /api/market/skills/rea-video/install` → `HTTP 200 {"success":true,"installedVersion":"0.1.0"}`。
- 落盘与 `skills.lock` 回读：
  - `sourceRef`: `a83b78691d7225a7ad6e9afc2fe4fdc2bc5f13de`
  - `contentDigest`: `6f0a5aad2a9757934592b80626b915f4129c81421de76d31a99aea996310138f`
  - `LICENSE`：`sha256=2beb280b855389587b12dfda5f61a7baf09d1c4a20aac833b1c96f9569c5e458`（11340 字节，无重名冲突）
  - `NOTICE`：`sha256=abffceeef67cb20d0fd6cf997eec7c7ac4b2de19f389a08b67a1f75bc7dd025b`（84 字节，无重名冲突）
- 两份目录元数据（`entry.json`、`catalog-metadata.v1.json`）均同步设置 `requiredClientVersion: "10.0.220"`，并声明 `governance.compliance.noticePath: "NOTICE"`。该双通知接受仅绑定当前精确 pin，不跨 pin 延续。
