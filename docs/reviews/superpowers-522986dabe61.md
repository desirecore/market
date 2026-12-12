# Readback & Update Review: `obra/superpowers` (`writing-plans`, `brainstorming`, `systematic-debugging`) -> `522986dabe61`

- **Reviewed by**: `mashagua`
- **Reviewed at**: `2026-12-12`
- **Upstream repository**: `https://github.com/obra/superpowers.git`
- **Target pinned commit**: `522986dabe61efd8bee711a6ffe30df679cf6195`
- **Previous pinned commits**:
  - `skills/writing-plans`: `8ca22dba9a94f28898bbce59f2537ff4d87c747d`
  - `skills/brainstorming`: `22f0b463e7a5e579904dd6211a520321035526f7`
  - `skills/systematic-debugging`: `22f0b463e7a5e579904dd6211a520321035526f7`

## 1. Upstream Diff Summary

- **Root license & notices**: Root `LICENSE` (MIT, 1070 bytes) is byte-identical across the old and new commits (SHA-256 `a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400`). No root `NOTICE` file exists.
- **Root dependencies**: `package.json` only bumps `"version"` from `"7.0.2"` to `"7.1.0"`; no runtime dependency changes.
- **`skills/writing-plans`**: Only `SKILL.md` updated (6 lines). Frontmatter unchanged.
- **`skills/systematic-debugging`**: Only Markdown documentation updated (`SKILL.md`, `condition-based-waiting.md`, `defense-in-depth.md`). Frontmatter unchanged.
- **`skills/brainstorming`**: `SKILL.md`, `visual-companion.md`, `scripts/frame-template.html`, `scripts/helper.js` (keyboard/ARIA accessibility for `[data-choice]`), and `scripts/start-server.sh` (missing-flag argument guard + Cursor agent auto-foreground). Frontmatter and telemetry/runtime disclosures unchanged.

## 2. Official Packaged Client Install Readback (`DesireCore v10.0.220`)

- **Release package**: `DesireCore_arm64_10.0.220.zip` (`v10.0.220`, commit `109679f985346a1b01837a48cb3ee930a76c9d71`, tree `f23ce58f991b00e9c294f733642640fdc8b5d990`)
- **Archive SHA-256**: `503847696dac2e9a01b0c327f1e3b61438b5ec0744886c88321ad24e49ba40b5`
- **Market catalog staging branch**: `chore/update-superpowers-522986da` (`4712459170ad8e017fac833d62528e720e9a78d1`, isolated `HOME` & `DESIRECORE_CONFIG_DIR`)
- **Observed at**: `2026-12-12T14:49:00Z`

All three standalone Git-subdirectory skills installed cleanly via `POST /api/market/skills/<id>/install` (`HTTP 200`), attached the exact root MIT `LICENSE` (`1070` bytes, SHA-256 `a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400`) inside the installed directory, and recorded matching `attachedNotices` in `skills.lock`:

| Skill ID | Installed At (UTC) | `contentDigest` (`skills.lock`) | On-Disk `LICENSE` SHA-256 |
| --- | --- | --- | --- |
| `writing-plans` | `2026-12-12T14:48:56.103Z` | `c0270b4e41537f954ff86f7c1ff93385fb74a96d51140d2a024dffacdbc6d8c8` | `a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400` |
| `brainstorming` | `2026-12-12T14:48:58.429Z` | `e890933bf9af03224bc45a1b21dfdaf8ecd854dbf22e67c163b96e8310df1a01` | `a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400` |
| `systematic-debugging` | `2026-12-12T14:49:00.755Z` | `ed4e45bbd67e252f2cdca06c2b47867488654194c950e854d913f21e1e71d46b` | `a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400` |

## 3. Carry-Forward Scope & Limitations

- Because each of the three skills relies solely on the single root MIT `LICENSE` (no separate root `NOTICE`), `allowCarryForwardWhenUnchanged: true` is recorded for `v10.0.220` so subsequent clean upstream updates pass automatically as long as root `LICENSE` remains byte-identical and no colliding top-level notice file is added inside the selected subdirectory.
- This is an installation-notice delivery readback and diff review, not a software security certification.
