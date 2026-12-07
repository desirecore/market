---
license: "MIT"
name: migrate-from-openclaw
description: >-
  把本机 OpenClaw 数据目录（~/.openclaw/）中的智能体与技能迁移到 DesireCore：按固定映射（SOUL.md→persona.md、AGENTS.md→principles.md、USER.md/MEMORY.md→memory/、workspace skills→智能体私有技能）经 ManageAgent 创建智能体并复制技能，迁移后逐项核对。Use when 用户要求从 OpenClaw 导入、迁移或搬家智能体与技能（migrate / import from OpenClaw）。需要本机已有 OpenClaw 数据目录；不安装、不运行 OpenClaw。
version: 1.1.0
compatibility: "Requires an existing local OpenClaw data directory (~/.openclaw); this Skill only reads it and does not install, license or operate OpenClaw. Uses DesireCore ManageAgent, ImportLocalSkill, file tools and FileDigest; reading outside the DesireCore data directory follows the current approval mode."
type: meta
risk_level: medium
status: enabled
disable-model-invocation: true
tags:
  - agent
  - migration
  - import
  - openclaw
metadata:
  author: desirecore
  updated_at: '2026-12-06'
  i18n:
    default_locale: en-US
    source_locale: zh-CN
    locales:
      - zh-CN
      - en-US
    zh-CN:
      name: 从 OpenClaw 迁移
      short_desc: 把本机 OpenClaw 的智能体与技能迁移到 DesireCore
      description: >-
        把本机 OpenClaw 数据目录（~/.openclaw/）中的智能体与技能迁移到 DesireCore：按固定映射（SOUL.md→persona.md、AGENTS.md→principles.md、USER.md/MEMORY.md→memory/、workspace skills→智能体私有技能）经 ManageAgent 创建智能体并复制技能，迁移后逐项核对。Use when 用户要求从 OpenClaw 导入、迁移或搬家智能体与技能（migrate / import from OpenClaw）。需要本机已有 OpenClaw 数据目录；不安装、不运行 OpenClaw。
      body: ./SKILL.zh-CN.md
      source_hash: sha256:d066bffc342aaa71
      translated_by: human
    en-US:
      name: Migrate from OpenClaw
      short_desc: Move local OpenClaw agents and skills into DesireCore
      description: >-
        Migrate agents and skills from the local OpenClaw data directory (~/.openclaw/) into DesireCore using a fixed mapping (SOUL.md→persona.md, AGENTS.md→principles.md, USER.md/MEMORY.md→memory/, workspace skills→agent-private skills): create agents with ManageAgent, copy skills, then verify every item. Use when the user asks to import or migrate agents or skills from OpenClaw. Requires an existing local OpenClaw data directory; does not install or run OpenClaw.
      body: ./SKILL.md
      source_hash: sha256:d066bffc342aaa71
      translated_by: human
market:
  icon: >-
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none"><defs><linearGradient id="mo-a" x1="2" y1="4" x2="22" y2="20" gradientUnits="userSpaceOnUse"><stop stop-color="#007AFF"/><stop offset="1" stop-color="#AF52DE"/></linearGradient></defs><rect x="2" y="5" width="8" height="14" rx="2" fill="url(#mo-a)" fill-opacity="0.12" stroke="url(#mo-a)" stroke-width="1.5"/><rect x="14" y="5" width="8" height="14" rx="2" fill="#34C759" fill-opacity="0.12" stroke="#34C759" stroke-width="1.5"/><path d="M8 12h8m-2.5-2.5L16 12l-2.5 2.5" stroke="#34C759" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
  category: productivity
  maintainer:
    name: DesireCore Official
    verified: true
  compatible_agents: []
  channel: latest
  required_client_version: 10.0.220
---

# migrate-from-openclaw Skill

## L0: One-line summary

Migrate the agents and skills in the local OpenClaw data directory (`~/.openclaw/`) into DesireCore: read the source, create agents with a fixed mapping, copy skills, then verify every item.

## L1: Overview

This Skill is operating knowledge only: how to read the source directory, where each file goes, how to handle name conflicts, and how to verify the result. Always create agents with `ManageAgent(action="create")` and import skill directories with `ImportLocalSkill`; read or copy other files with the file tools available in the current session. The platform handles permissions and approvals for every step according to the current approval mode; never try to bypass them or switch to HTTP endpoints.

Migration is a **copy**: never modify or delete anything under `~/.openclaw/`, and never overwrite existing DesireCore agents or skills.

Prerequisite: an existing OpenClaw data directory on this machine. This Skill does not install or run OpenClaw and does not contact any OpenClaw network service. If the directory is missing, tell the user and stop.

## L2: Detailed specification

### 1. Locate the source

- Source root: `.openclaw/` in the user's home directory (`~/.openclaw/` on macOS/Linux, `%USERPROFILE%\.openclaw\` on Windows). It lies outside the DesireCore data directory, so reading it may show an approval card or require authorizing the directory with `ManageWorkDirs(action="add")` first. Follow the prompt; do not retry with a different path.
- Configuration file: `.openclaw/openclaw.json`. Structure (only these fields are used):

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

- Global skills directory: `.openclaw/skills/<directory>/SKILL.md`. Subdirectories without `SKILL.md` are not skills; skip them.
- Missing source root: tell the user "No OpenClaw data directory was found" and stop without creating anything. Missing or invalid `openclaw.json`: report 0 agents with the reason and still scan skills.

### 2. Parse each agent

For every entry in `agents.list[]`:

| Item | Rule |
| --- | --- |
| Workspace | `workspace` → otherwise `agents.defaults.workspace` → if neither exists the entry cannot be migrated. A leading `~` or `~/` means the user's home directory; `~otheruser/...` is not expanded and is treated as missing |
| Display name | The value on the `- **Name:** <value>` line of the workspace `IDENTITY.md` → entry `name` → entry `id` |
| Emoji | The value on the `- **Emoji:** <value>` line of `IDENTITY.md`; empty if absent |
| Description | The first non-empty line of `SOUL.md`, trimmed, at most 200 characters; empty if there is no `SOUL.md` |

Example of the two `IDENTITY.md` lines:

```markdown
- **Name:** Night Owl
- **Emoji:** 🦉
```

If the workspace directory does not exist, record the agent as "cannot migrate: workspace not found <path>" and continue with the others.

### 3. File mapping

| OpenClaw (inside the workspace) | DesireCore (inside the new agent directory) | Method |
| --- | --- | --- |
| `IDENTITY.md` | `name` (and optional `avatar.char`) in `agent.json` | Parsed and passed as `ManageAgent` parameters |
| First line of `SOUL.md` | `description` in `agent.json` | `ManageAgent` `description` |
| `SOUL.md` | `persona.md` | Full text, unchanged, as the `ManageAgent` `persona` string |
| `AGENTS.md` | `principles.md` | Full text, unchanged, as the `ManageAgent` `principles` string |
| `USER.md` | `memory/USER.md` | Byte-for-byte copy after creation |
| `MEMORY.md` | `memory/MEMORY.md` | Byte-for-byte copy after creation |
| Each skill subdirectory of `skills/` | `skills/<subdirectory name>/` (the agent's private skills) | Imported one by one after creation; see "Importing a skill directory" in section 5 |

- Skip a target when its source file does not exist; never invent content. When `SOUL.md` or `AGENTS.md` is missing, omit the `persona` / `principles` parameter so the platform generates its default template, and mention it in the receipt.
- Pass `persona` / `principles` as Markdown strings whose content is **exactly** the source file: do not rewrite, summarize, translate, or add an L0/L1/L2 structure.
- Global skill `.openclaw/skills/<directory>/` → DesireCore global skills directory `<DesireCore data directory>/skills/<target directory>/`, imported as a whole directory (including scripts and resources).
- Skill directories (private and global) are always imported with `ImportLocalSkill`: the platform copies them into a temporary directory in the same parent directory, checks `SKILL.md`, publishes by renaming, and deletes the temporary directory on failure. Never copy skill directories file by file with the shell or file tools.
- **Global skills only**: after a successful import, when the published `SKILL.md` frontmatter has no version (neither top-level `version` nor `metadata.version`), add `1.0.0` with `Edit`: write `metadata.version` if the frontmatter has a `metadata` object, otherwise a top-level `version`. Change nothing else. If `Edit` is refused (for example, a restricted file-access profile does not allow writing the global skills directory), do not retry or work around it; record the item as "imported, version not added", not as a failure. Agent-private skills are imported as they are, with no version added.

Determine the DesireCore data directory from the current environment (for example from the agent directory returned by `ManageAgent(action="get")`); do not assume it is `~/.desirecore`.

### 4. Name conflicts

- **Agents**: do not pass `id`. `ManageAgent` derives the directory ID from the name and appends `-2`, `-3` when it is taken; use the ID in the result. The display name stays the OpenClaw name.
- **Global skills**: the target directory name defaults to the source directory name; when `ImportLocalSkill` returns `status=conflict`, try `skill_id=<name>-openclaw`, `<name>-openclaw-2`, `<name>-openclaw-3`, … until there is no conflict. The tool itself never overwrites or merges an existing directory.
- **Private skills**: a newly created agent rarely has a clash; if `conflict` comes back, stop and ask instead of renaming.

### 5. Procedure

1. **Scan**: read `openclaw.json`, each workspace's `IDENTITY.md` / `SOUL.md`, and list the global skills directory. An interrupted run of version 1.0.0 of this Skill may have left `.<name>.openclaw-import-<random>` directories in the DesireCore global skills directory (or in the `skills/` of agents created by an earlier migration): check once by listing dot-directories with the shell (macOS/Linux: `ls -a <directory>`; Windows PowerShell: `Get-ChildItem -Force -LiteralPath <directory>`); tell the user, delete them once the user agrees, and record them as "cleaned up" in the receipt. Never delete dot-directories with any other prefix.
2. **Preview and confirm**: show a table of migratable agents (name, emoji, description, which mapped files the workspace has, number of private skills) and global skills (name, description, target directory name, whether renamed, files that will be skipped). Detect agent conflicts with `ManageAgent(action="list")`; check each global skill with `ImportLocalSkill(action="check", scope="global")`, pick the next name per section 4 on `conflict` and check again, and mark `rejected` items with their reason. Let the user choose what to migrate; create nothing before the user has chosen explicitly.
3. **Create agents** (one at a time):

```
ManageAgent({
  "action": "create",
  "name": "<display name>",
  "description": "<description>",
  "persona": "<full text of SOUL.md>",
  "principles": "<full text of AGENTS.md>",
  "avatarGeneration": { "enabled": false }
})
```

   - `avatarGeneration.enabled:false` keeps parity with the source (OpenClaw has no image avatar); drop it only when the user explicitly asks for a generated avatar.
   - When there is an emoji you may add `"config": { "avatar": { "char": "<emoji>" } }`; if the parameter is rejected, retry without it and say so in the receipt.
   - Record the returned agent ID. If one agent fails, record the reason and continue with the next.
4. **Copy memory and import private skills**: copy `USER.md` and `MEMORY.md` into the new agent's `memory/` (macOS/Linux: `cp <source> <target>`; Windows PowerShell: `Copy-Item -LiteralPath <source> -Destination <target>`; without a shell, Read + Write). If a target file already exists, stop and ask; never overwrite. Import each subdirectory of the workspace `skills/` into the new agent one by one, as described in "Importing a skill directory" below (`scope="agent"`, with `agent_id` set to the ID returned in step 3); entries in `skills/` that are not directories are not imported and are listed in the receipt. Leave imported private skills unchanged (no version added).
5. **Import global skills**: pick the target directory name per section 4, import as described in "Importing a skill directory" below (`scope="global"`), then add the version per section 3.
6. **Verify**: for every copied or written file, compare the SHA-256 of the source and the target with `FileDigest` (except a `SKILL.md` that received a version; read it instead and confirm the version is the only addition); for skill directories, verify only the files outside the import receipt's `skipped` list. Use `ManageAgent(action="get")` to confirm each new agent exists with the right name and description. On any mismatch, name the file; never claim success.
7. **Receipt**: list each item's result in a table together with where it was written. For every skill directory state one of: **succeeded** (published to …, with the new name if it was renamed and the files that were skipped), **rejected** (the receipt's `reason` and message; when `staging.removed` is `true` say the temporary directory was deleted, when it is `false` give its location), **cleaned up** (leftover temporary directories listed in the receipt's `staleStaging` with `state=removed`). For other items: migrated / skipped with reason / failed with reason. Remind the user that the new agents are ready to chat and that the original OpenClaw directory is untouched; whether to clean it up is the user's decision.

#### Importing a skill directory

`ImportLocalSkill` is not in the default tool set; load it with `LoadTools(names=["ImportLocalSkill"])` before first use. Handle each skill directory (each global skill; for private skills, each subdirectory of the workspace `skills/`) and finish one before starting the next:

```
ImportLocalSkill({
  "action": "import",
  "source_path": "<absolute path of the source skill directory>",
  "scope": "global",
  "skill_id": "<target directory name>"
})
```

For a private skill, set `scope` to `"agent"` and add `"agent_id": "<new agent ID>"`; `skill_id` may be omitted when it equals the source directory name.

- The receipt is JSON: `imported` means success; handle `conflict` per section 4; `rejected` carries a `reason`; do not retry with the same arguments, and record it in the receipt. On `reason=invalid_skill_id` (the source directory name has characters other than letters, digits, `-` and `_`), retry once with a valid `skill_id` and give the new name in the receipt. `import` goes through approval according to the current approval mode.
- When the source is outside what the current session may read (`reason=read_scope_denied`), authorize the directory that holds the source skill with `ManageWorkDirs(action="add")` first and retry: `.openclaw/skills/` for global skills, and the agent's workspace for private skills (a workspace may be configured outside `.openclaw/`).
- The tool does not copy symbolic links, `.git`, `node_modules`, local runtime state such as `.venv`, or likely credential files such as `.env` and private keys; the receipt's `skipped` lists each one. Do not copy those files separately.

### 6. Boundaries

- Only read `~/.openclaw/`; never write, move, or delete anything in it.
- Migrate only the files in the mapping above. Do not copy other workspace files (for example `HEARTBEAT.md`, `TOOLS.md`, session logs, credential or token files); if the user asks for them, explain where each would go and confirm item by item. If a file looks like a credential, only mention that it exists; do not read it.
- Do not create or change MCP servers, tool permissions, model providers, or credentials; the user configures those separately in the interface.
- Always create agents with `ManageAgent`; never use curl / HTTP endpoints, and never create an agent directory or `agent.json` by hand.
