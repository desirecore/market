<!-- locale: zh-CN -->

# migrate-from-openclaw 技能

## L0：一句话摘要

把本机 OpenClaw 数据目录（`~/.openclaw/`）里的智能体与技能迁移到 DesireCore：读取来源、按固定映射创建智能体、复制技能，最后逐项核对。

## L1：概述

本技能只是操作知识：来源目录怎么读、文件映射到哪里、重名怎么处理、迁移后怎么核对。创建智能体一律经 `ManageAgent(action="create")`，读取与复制文件使用当前会话可用的文件工具；每一步的权限与审批由平台按当前审批模式处理，不要尝试绕过或改用 HTTP 接口。

迁移是**复制**：不修改、不删除 `~/.openclaw/` 下的任何文件；已存在的 DesireCore 智能体与技能也不覆盖。

前提：本机已有 OpenClaw 的数据目录。本技能不安装、不运行 OpenClaw，也不访问它的网络服务；目录不存在时如实告知用户并结束。

## L2：详细规范

### 1. 定位来源

- 来源根目录：用户主目录下的 `.openclaw/`（macOS/Linux 为 `~/.openclaw/`，Windows 为 `%USERPROFILE%\.openclaw\`）。它在 DesireCore 数据目录之外，读取时平台可能弹出审批卡或要求先用 `ManageWorkDirs(action="add")` 授权该目录；按提示处理，不要换路径重试。
- 配置文件：`.openclaw/openclaw.json`。结构（只用到这些字段）：

```json
{
  "agents": {
    "defaults": { "workspace": "~/.openclaw/workspace" },
    "list": [
      { "id": "main" },
      { "id": "writer", "name": "Writer", "workspace": "~/.openclaw/workspace-writer" }
    ]
  }
}
```

- 全局技能目录：`.openclaw/skills/<目录名>/SKILL.md`。没有 `SKILL.md` 的子目录不是技能，跳过。
- 根目录不存在：告诉用户「未检测到 OpenClaw 数据目录」并结束，不要创建任何东西。`openclaw.json` 缺失或不是合法 JSON：智能体部分记为 0 个并说明原因，技能部分照常扫描。

### 2. 解析每个智能体

对 `agents.list[]` 的每一项：

| 要素 | 规则 |
| --- | --- |
| 工作区 | `workspace` → 缺省用 `agents.defaults.workspace` → 都没有则该项不可迁移。开头的 `~` 或 `~/` 指用户主目录；`~其他用户/...` 不展开，按不存在处理 |
| 显示名称 | 工作区 `IDENTITY.md` 中 `- **Name:** <值>` 一行的值 → 配置项 `name` → 配置项 `id` |
| 表情 | `IDENTITY.md` 中 `- **Emoji:** <值>` 一行的值；没有则为空 |
| 描述 | `SOUL.md` 第一个非空行，去掉首尾空白，最多 200 个字符；没有 `SOUL.md` 则为空 |

`IDENTITY.md` 两行的格式示例：

```markdown
- **Name:** 赛博牛马
- **Emoji:** 🐂
```

工作区目录不存在时，该智能体记为「无法迁移：工作区不存在 <路径>」，不影响其他项。

### 3. 文件映射

| OpenClaw（工作区内） | DesireCore（新智能体目录内） | 方式 |
| --- | --- | --- |
| `IDENTITY.md` | `agent.json` 的 `name`（及可选 `avatar.char`） | 解析后作为 `ManageAgent` 参数 |
| `SOUL.md` 第一行 | `agent.json` 的 `description` | `ManageAgent` 的 `description` |
| `SOUL.md` | `persona.md` | 全文原样作为 `ManageAgent` 的 `persona` 字符串 |
| `AGENTS.md` | `principles.md` | 全文原样作为 `ManageAgent` 的 `principles` 字符串 |
| `USER.md` | `memory/USER.md` | 创建后逐字节复制 |
| `MEMORY.md` | `memory/MEMORY.md` | 创建后逐字节复制 |
| `skills/`（整个目录） | `skills/`（该智能体私有技能） | 创建后整目录复制 |

- 源文件不存在就跳过对应目标，不要编造内容。`SOUL.md` 或 `AGENTS.md` 不存在时省略 `persona` / `principles` 参数，由平台生成默认模板，并在回执里说明。
- `persona` / `principles` 传 Markdown 字符串，内容与源文件**完全一致**：不改写、不总结、不翻译、不补 L0/L1/L2 结构。
- 全局技能 `.openclaw/skills/<目录名>/` → DesireCore 全局技能目录 `<DesireCore 数据目录>/skills/<目标目录名>/`，整目录复制（含脚本与资源）。
- 只对**全局技能**：`SKILL.md` frontmatter 没有版本号（顶层 `version` 和 `metadata.version` 都没有）时补 `1.0.0`：frontmatter 有 `metadata` 对象就写成 `metadata.version`，否则写顶层 `version`。其他内容不改。智能体私有技能原样复制，不补版本号。

DesireCore 数据目录的位置以当前环境为准（例如通过 `ManageAgent(action="get")` 返回的智能体目录推断），不要假设一定是 `~/.desirecore`。

### 4. 重名处理

- **智能体**：不要传 `id`。`ManageAgent` 会从名称生成目录 ID，已被占用时自动加 `-2`、`-3` 后缀；以返回结果中的 ID 为准。显示名称保持 OpenClaw 中的名称。
- **全局技能**：目标目录名默认与来源目录名相同；已存在时依次改用 `<名>-openclaw`、`<名>-openclaw-2`、`<名>-openclaw-3`……直到不存在。绝不覆盖或合并已有目录。

### 5. 执行流程

1. **扫描**：读取 `openclaw.json`、各工作区的 `IDENTITY.md` / `SOUL.md`，列出全局技能目录。
2. **预览并确认**：用表格列出可迁移的智能体（名称、表情、描述、工作区里有哪些映射文件、私有技能数量）和全局技能（名称、描述、目标目录名、是否改名）。用 `ManageAgent(action="list")` 与列出全局技能目录判断重名，并标出。让用户选择要迁移的项目；用户没有明确选择前不要创建任何东西。
3. **创建智能体**（逐个）：

```
ManageAgent({
  "action": "create",
  "name": "<显示名称>",
  "description": "<描述>",
  "persona": "<SOUL.md 全文>",
  "principles": "<AGENTS.md 全文>",
  "avatarGeneration": { "enabled": false }
})
```

   - `avatarGeneration.enabled:false` 保持与来源一致（OpenClaw 没有图片头像）；用户明确要求生成头像时再去掉。
   - 有表情时可加 `"config": { "avatar": { "char": "<表情>" } }`；参数被拒就去掉重试，并在回执说明未设置。
   - 记录返回的智能体 ID。某个智能体失败时记录原因，继续处理下一个。
4. **复制记忆与私有技能**：把 `USER.md`、`MEMORY.md` 复制到新智能体目录的 `memory/`，把工作区 `skills/` 整目录复制到新智能体目录的 `skills/`。优先用 Shell 整目录复制（macOS/Linux：`cp -R <源> <目标>`；Windows PowerShell：`Copy-Item -Recurse -LiteralPath <源> -Destination <目标>`），没有 Shell 时用 Read + Write 逐个文件复制。目标已存在同名文件时停下询问，不覆盖。私有技能复制后不做任何修改（不补版本号）。
5. **复制全局技能**：按第 4 节确定目标目录名后整目录复制，再按第 3 节补版本号。
6. **核对**：对每个复制或写入的文件，用 `FileDigest` 比较来源与目标的 SHA-256（补过版本号的 `SKILL.md` 除外，改为读取确认只多了版本号），并用 `ManageAgent(action="get")` 确认每个新智能体存在且名称、描述正确。不一致时说明是哪个文件，不要假装成功。
7. **回执**：用表格列出每个项目的结果（已迁移 / 已改名为… / 跳过及原因 / 失败及原因）和产出位置，提醒用户：新智能体可以直接对话；OpenClaw 原目录未改动，确认无误后由用户自行决定是否清理。

### 6. 边界

- 只读 `~/.openclaw/`，绝不写入、移动或删除其中的文件。
- 只迁移上述映射中的文件。工作区里的其他文件（例如 `HEARTBEAT.md`、`TOOLS.md`、会话记录、凭据或令牌文件）不复制；用户另外要求时逐项说明去向并单独确认。发现疑似凭据的文件时只提示存在，不读取内容。
- 不新建或修改 MCP 服务、工具权限、模型提供方或凭据；这些需要用户在界面中另行配置。
- 一律经 `ManageAgent` 创建智能体，不用 curl / HTTP 接口，也不手工创建智能体目录或 `agent.json`。
