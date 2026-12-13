# Batch-1 `listing-only` -> `installable` Promotion & `DesireCore v10.0.220` Readback (2026-12-13)

- **Reviewed by**: `mashagua`
- **Reviewed at**: `2026-12-13`
- **Official release bundle**: `desirecore/agent-os` `v10.0.220` (`DesireCore_arm64_10.0.220.zip`, SHA-256 `503847696dac2e9a01b0c327f1e3b61438b5ec0744886c88321ad24e49ba40b5`)
- **Candidate staging commit**: `d10540dc465f0dbe2931db24365eda4616cea0f5` (isolated `HOME` & `DESIRECORE_CONFIG_DIR`)

## 1. `nuwa-skill` (`fe037468` -> `f6bd92f9`, `v2.0.2`, whole-repo MIT)

- Installed via `POST /api/market/skills/nuwa-skill/install` (`HTTP 200`, `installedVersion: 2.0.2`).
- `skills.lock#contentDigest`: `e480b4f7565f8a30e3c008f23e46d03483b62fdcb86645aa7110d03fd72dddc9` (`installedAt`: `2026-12-13T04:42:45.625Z`).
- On-disk `LICENSE` (1072 bytes): SHA-256 `d0952e801d7484cc5344f41cc0378567d20a3c996b784eb97460287adde9ab37`.
- Total repo size: 43.0 MiB (within 50 MiB audit budget and 200 MiB client limit); 9 non-code media/promo files >1 MiB listed in `budgetExemptPaths`. Author self-recommendation prompt in `SKILL.md` disclosed in bilingual summaries.
- `upstream-health-hold.json` removed.

## 2. `agent-reach` (`94f06c1969df`, standalone Git subdirectory `agent_reach/skill`, MIT)

- Installed via `POST /api/market/skills/agent-reach/install` (`HTTP 200`).
- `skills.lock#contentDigest`: `0942acc70742a282e0ae528ec1967994b7fa1499b441a832e6b3ef894a601b47` (`installedAt`: `2026-12-13T04:42:50.103Z`).
- On-disk attached `LICENSE` (1067 bytes) and `skills.lock#attachedNotices` match root MIT `LICENSE` SHA-256 `e94c131ac1c2f78cfd8f7e69da354c0ff58e4e54071697703d56856c036de402`.
- CloakBrowser default and Chrome extension cookie-copy behavior explicitly disclosed in bilingual summaries and `compatibility.requirements`.
- Pin stays held at `94f06c1969df` because upstream HEAD `3bf3f000` still ships unrendered `{{VERSION}}` in `SKILL.md` frontmatter `metadata.version`.

## 3. `marketingskills` (`dda3841f0b29`, 50-child collection, MIT)

- Installed all 50 declared children via `POST /api/market/skills/marketingskills/collection/apply` (`HTTP 200`).
- Verified **50 / 50** installed child directories on disk carry `LICENSE` (1069 bytes, SHA-256 `b70d71e24e40fce5da8f4b6f9cd862096a048e433db7f3c8cac5e348e6d34591`) with matching `skills.lock#attachedNotices` and exact `contentDigest` recorded in `skills/marketingskills/special-review.v1.json`.
- Upstream `Verified Partner` commercial mentions explicitly disclosed in bilingual summaries without modifying upstream files.
- Pin stays held at `dda3841f0b29` pending bilingual review of the 50 updated child descriptions and 3 newly added children at upstream HEAD `64d38bd2`.

## 4. `wecom-cli` (Retained as `listing-only`)

- Inspected latest upstream `53445acfa1e3938658e57de9bd42101932c3c04f`: `skills/wecomcli-sheet/scripts/recalc.py` and `references/xlsx-process.md` remain present without attribution/relicense from the non-redistributable Anthropic `xlsx` skill, while the repository declares MIT globally and `gen-collection-children.py --check` requires all 15 discovered children to stay declared. Therefore `wecom-cli` stays `listing-only` pending upstream remediation or an explicit collection-child exclusion decision.

This document records installation-notice delivery readback and disclosure review, not a software security certification.
