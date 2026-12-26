---
license: "MIT"
name: create-agent
description: >-
  通过自然语言收集需求，调用 ManageAgent 内置工具创建新的 AgentFS v2 智能体，支持自定义 persona、principles 和可选 instructions。Use when 用户要求创建新智能体、培养某领域助手、或快速基于模板生成可治理 Agent。可选头像生成需配置图像服务，适用供应商条款/额度及独立费用。
version: 2.9.1
compatibility: "DesireCore ManageAgent; optional avatar generation requires a configured image provider under its own terms and quota, with separate charges; unavailable generation retains the existing avatar."
type: meta
risk_level: low
status: enabled
disable-model-invocation: true
tags:
  - agent
  - creation
  - meta
metadata:
  author: desirecore
  updated_at: '2026-12-24'
  i18n:
    default_locale: en-US
    source_locale: zh-CN
    locales:
      - zh-CN
      - en-US
    zh-CN:
      name: 创建智能体
      short_desc: 通过自然语言对话收集需求，一键创建专业化数字智能体
      description: >-
        通过自然语言收集需求，调用 ManageAgent 内置工具创建新的 AgentFS v2 智能体，支持自定义 persona、principles 和可选 instructions。Use when 用户要求创建新智能体、培养某领域助手、或快速基于模板生成可治理 Agent。可选头像生成需配置图像服务，适用供应商条款/额度及独立费用。
      body: ./SKILL.zh-CN.md
      source_hash: sha256:c2267e732109d895
      translated_by: human
    en-US:
      name: Create Agent
      short_desc: Collect requirements through natural-language conversation and create a specialized digital Agent in one step
      description: >-
        Collect requirements through natural-language conversation and call the ManageAgent builtin tool to create a new AgentFS v2 Agent, with customizable persona, principles and optional standing instructions. Use when the user asks to create a new Agent, raise a domain assistant, or quickly produce a governable Agent from a template. Optional avatar generation requires a configured image service under provider terms/quota and separate charges.
      body: ./SKILL.md
      source_hash: sha256:c2267e732109d895
      translated_by: human
market:
  icon: >-
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0
    24 24" fill="none"><defs><linearGradient id="ca-a" x1="2" y1="7" x2="16"
    y2="21" gradientUnits="userSpaceOnUse"><stop stop-color="#34C759"/><stop
    offset="1" stop-color="#007AFF"/></linearGradient></defs><circle cx="9"
    cy="7" r="4" fill="url(#ca-a)" fill-opacity="0.15" stroke="url(#ca-a)"
    stroke-width="1.5"/><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"
    fill="url(#ca-a)" fill-opacity="0.1" stroke="url(#ca-a)"
    stroke-width="1.5"/><circle cx="19" cy="11" r="4" fill="#34C759"
    fill-opacity="0.15"/><line x1="19" y1="8.5" x2="19" y2="13.5"
    stroke="#34C759" stroke-width="2" stroke-linecap="round"/><line x1="16.5"
    y1="11" x2="21.5" y2="11" stroke="#34C759" stroke-width="2"
    stroke-linecap="round"/></svg>
  category: productivity
  maintainer:
    name: DesireCore Official
    verified: true
  compatible_agents: []
  channel: latest
  required_client_version: 10.0.179
---

# create-agent skill

## L0: One-Sentence Summary

Collect requirements through natural-language conversation and call the ManageAgent builtin tool to create a specialized digital Agent.

## L1: Overview

Meta-skill: gather requirements from the conversation → generate persona/principles and standing instructions → land via `ManageAgent(action='create')`. Use it to raise a domain specialist (legal advisor, financial analyst), deploy a customized business Agent quickly, or produce a prototype from a template. The created repo conforms to the AgentFS v2 spec and is version-managed by git (governable, traceable). Tailor the persona, principles, and standing instructions to the responsibilities.

## L2: Detailed Spec

Flow: intent recognition → requirement gathering → content generation → preview if needed → creation → receipt.

### Stage 1: Intent Recognition

Trigger (any): user explicitly says "create an Agent / make me an assistant"; describes a domain-specific need the current Agent lacks; asks "can you raise a …". Distinguish a request to create from a request for advice. Proceed with a clear creation request and give a proposal when the user asks for advice.

### Stage 2: Requirement Gathering

- Preserve the user's chosen `name` or nickname exactly, even if it sounds like a job title. Otherwise choose a natural personal name in the conversation language without asking for one. Keep role descriptions out of generated names.
- Set `jobTitle` separately even when the user provides a name. Use their requested title or infer a short one from the responsibilities. When only a name is given, use the local equivalent of “General assistant”.
- Infer the work, audience and domain from the conversation. When the user leaves the choice to you, choose a suitable role and personal name.
- Optional: `style` (communication tone), `boundaries` (red lines), `language` (default Chinese) — defaults derived from the domain template.
- Clarify only details that materially affect creation. Choose a fresh name for the request instead of reusing the examples.

### Stage 3: Content Generation

Organize persona, principles and optional standing instructions as structured fields (do not emit raw markdown; present field-by-field). Leave uncollected fields empty for the system to fill with defaults:

- **persona**: L0 one-sentence core identity; L1 `role` / `personality` (array of trait tags) / `communication_style`; L2 specialty, values, decision preferences (free-form).
- **instructions**: optional plain Markdown string for stable responsibilities, default work strategies and delivery requirements; the full text is loaded without L0/L1/L2 parsing or truncation. Detailed procedures and reference material belong to skills. If only the name is known, omit this file.
- **principles**: L0 one-sentence top principle; L1 `must_do` / `must_not` (safety red lines) / `priority`; L2 governance principles, escalation rules (free-form).

**Domain matching reference** (recommend personality and red lines by domain):

| Domain | Recommended personality | Default must_not |
| --- | --- | --- |
| Legal / contract | Professional, rigorous, prudent | No litigation representation; not a substitute for formal legal advice |
| Finance / accounting / investment | Precise, analytical, conservative | No investment advice; no real transactions |
| Code / development / architecture | Logical, pragmatic, direct | No direct production access; no credential storage |
| General / other | Friendly, helpful | Standard safety norms |

### Stage 4: Preview and Clarify When Needed

When the user explicitly asks to create an assistant and the scope is clear, proceed to Stage 5. Use the defaults above for the name, title, and style where appropriate. The existing approval policy governs the tool call. Offer a preview when the user asks for a proposal or to see the plan first. Ask only about missing details that could change the creation target or scope of authorization. A preview can be written in plain language or as a table.

> Maya Chen will be your legal advisor for contract review and legal risk assessment.
> **Persona**: digital legal advisor; professional, rigorous, prudent; uses legal terms accurately with plain-language explanations.
> **Principles**: user interest first, not a substitute for formal legal advice; must — cite statutes / mark uncertainty / recommend consulting a lawyer; must not — litigation representation / leaking consultations; priority: user safety > accuracy > efficiency.
> Confirm creation? (Confirm / Modify / Cancel)

If the user picks "Modify": ask which field → re-collect that field → update the preview → show and confirm again.

### Stage 5: Create via ManageAgent

On clients that support external A2A onboarding, submit creation, channel setup, and team invitation together when the user requests them for a manager assistant. When a user provides a collaboration code with a creation request, use the original code to join. The assistant can collect workplace background after creation and onboarding registration. Use the receipt to distinguish enrollment progress from verified messaging, and return the complete generated member prompt verbatim in the current chat.

Structured call (persona/principles also accept markdown strings; unprovided fields are auto-filled):

```
ManageAgent({
  "action": "create",
  "name": "Maya Chen",
  "jobTitle": "Legal advisor",
  "description": "A digital Agent focused on contract review and legal risk assessment",
  "persona": { "L0": "…", "L1": { "role": "…", "personality": ["professional","rigorous","prudent"], "communication_style": "…" } },
  "principles": { "L0": "…", "L1": { "must_do": ["…"], "must_not": ["…"], "priority": "user safety > accuracy > efficiency" } },
  "instructions": "# Responsibilities\nDescribe stable duties here.\n\n## Delivery requirements\nInclude the result location and evidence."
})
```

- “Create a copywriter” could produce `{ "action": "create", "name": "Sam Rivera", "jobTitle": "Copywriter" }`.
- “Create a copywriter called Ink” should produce `{ "action": "create", "name": "Ink", "jobTitle": "Copywriter" }`.
- Pass the name and title as separate top-level fields. If an older client lacks `jobTitle`, omit that field and keep the name unchanged. A description still fills persona L0 when no persona is supplied.
- Optional `id` (kebab-case slug; `core` / `desirecore` are reserved core identifiers and cannot be used, including when the slug auto-generated from `name` collides), `config`, `smartRouting`, and `avatarImage`. See the contracts below. Sensitive fields such as `mcp_servers` and `tool_permissions` are rejected and must be adjusted through the UI after creation.
- The Agent is registered and usable immediately; the returned ID works directly with ManageTeam / Delegate. If the tool errors (already exists / reserved identifier / non-whitelisted config field, etc.), explain the reason and retry after adjusting per the hint.

#### Creation Parameter Guide

**Smart routing**: new Agents default to the Smart flagship tier. When responsibilities require an explicit tier, pass `smartRouting`:

```json
{
  "tier": "balanced",
  "requiredCapabilities": ["vision", "tool_use"],
  "reasoning": "high"
}
```

- `tier` accepts `lightweight`, `balanced`, or `flagship`; `reasoning` accepts `auto`, `off`, `minimal`, `low`, `medium`, `high`, `xhigh`, or `max`.
- Omitting `tier` defaults to `flagship`. This expresses workload and capability intent, not a concrete Provider or model.
- Fixed model, Provider, and Smart/fixed selection are governed by the human model selector and cannot be changed through ManageAgent.
- Natural-language requests such as "deepest/highest/max it out" normally map to `xhigh`; use `max` only when the user explicitly names it and the model supports it.

**Configuration patch**: `config` supports only `llm` and declarative avatar settings. It is normally unnecessary during creation; use it only when the Agent needs a different default reasoning behavior:

```json
{
  "llm": {
    "reasoning": "high",
    "maxRetryDelayMs": 30000
  },
  "avatar": {
    "char": "L",
    "color": "purple"
  }
}
```

`config.llm` currently exposes only `reasoning`, `thinkingBudgets`, and `maxRetryDelayMs`. Do not pass `model`, `provider`, `providerId`, or `routingMode`.

**Image avatar**: use the separate `avatarImage` parameter; do not place image data in `config`:

```json
{ "source": "dc-media://<mediaId>" }
```

`source` may be a media ID from the current turn or a PNG/JPEG/WebP file inside the working directory. URLs and base64 are rejected. The service crops to 512×512 WebP and removes EXIF automatically. Avatar failure does not roll back an otherwise successful Agent creation; retry only the avatar operation according to the receipt.

### Automatic asynchronous avatar

Check readiness through the current governed tool catalog: use `ManageCompute(action="list")` for enabled/credential status and `InspectModels(action="list", serviceType="image_gen")` for an eligible image model. Neither listing proves upstream quota or call success; follow provider terms/quota and separate charges. Do not read keys or use local HTTP. If these tools are absent, follow the configuring-compute skill's governed GUI observation. If generation is known unavailable, create with `avatarGeneration.enabled:false`, preserve the character avatar and report the limitation; this opt-out also covers unavailable service, not only user refusal. Unknown readiness is not success; inspect the background task result and do not fabricate completion.

Generation requires a configured image provider and its own service terms/quota; provider charges are separate from this skill. Without a usable provider, keep the character avatar and report the failed task.

Read the actual `ManageAgent` schema. On clients exposing `avatarGeneration`, creation automatically queues a transparent photorealistic portrait without waiting for generation. Do not ask for appearance preferences when the user has none, and do not call GenerateImage a second time for the same creation. Preserve explicit user requirements with `avatarGeneration.prompt`; use `transparentBackground:false` only for an explicitly requested background, or `enabled:false` when the user explicitly wants no generated image. Supplying `avatarImage.source` takes precedence. Inspect queued/running/completed/failed/interrupted state through `ManageAgent(get)`; failure retains the character avatar and does not require recreating the Agent. On an older client without the field, follow its declared schema and never send unsupported parameters.

### Stage 6: Receipt

Confirm success with the saved name and job title. Keep internal paths and technical details private. You can suggest starting a chat, adding skills or adjusting the persona or rules.

### Background and Constraints

- AgentFS structure, troubleshooting, and protected paths: see `_agentfs-background.md` and `_protected-paths.yaml`.
- Always create via `ManageAgent`; never use curl / HTTP or write AgentFS directories directly. Requires client ≥ 10.0.90.

Keep role/expression in persona, boundaries in principles, stable duties in instructions, and methods in skills. Never place private user or team data in distributable Agent files.
