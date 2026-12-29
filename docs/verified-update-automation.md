# Verified upstream updates

This is update automation, not automatic first admission, runtime acceptance or a
security certification. The issue tracker remains enabled and is independent of
admission evidence. No credentials, private feeds or user tokens belong here.

## Trusted inputs and scope

* The daily upstream-health job still checks Git pointers. The Git proposer uses
  exact old/new SHA, the existing delta auditor and the old admitted evidence.
* `config/verified-updates.v1.json` adds explicit tracking for non-pointer/local
  sources. Currently registered: the owner-qualified ClawHub AMap package and
  the local AI News Radar edition. No unregistered source is guessed.
* `clawhub` verifies the registered owner, gets an explicit stable latest version,
  downloads its version-specific ZIP and verifies the old pinned digest again.
  Registry MIT-0 metadata is **not** permission to override package MIT evidence.
* `github-file` resolves a configured repository/branch/path to an immutable
  commit, then retrieves that exact raw file. This is the Web discovery adapter.
* `github-release` selects one explicitly configured asset from an actual stable
  GitHub release, never an inferred version string. Mutable assets whose old
  bytes no longer match the admitted digest are blocked.
* Automatic artifact auditing currently supports root-layout packages. A nested
  install scope needs an explicitly reviewed layout adapter. Arbitrary hosts,
  symlinks, executable ZIP entries, path traversal, duplicate/case-colliding
  names, encrypted archives and over-budget artifacts fail closed.
* A new hash is identification only. Old/new bytes undergo the existing license,
  notice, dependency, frontmatter and metadata delta audit. Receipts name the
  actual SHA-256/upstream SHA; temporary Git objects only transport comparisons.

For a new Web source, add a reviewed tracking entry such as:

```json
{"adapter":"github-file","repo":"example/project","branch":"main","path":"SKILL.md"}
```

A release ZIP uses `adapter: github-release`, `repo`, and an exact `asset` name.
The old market pointer/digest/admission must already be valid. These examples do
not enable first-time installs or authorize any unreviewed source.

## Local editions

The local-git map records the exact upstream SHA, upstream path/hash, installed
path/hash/mode, and every market-only wrapper. No newly discovered files are
silently imported. Missing/moved files, added upstream license/notice obligations,
changed permissions and mapping drift block advancement. Unmodified imported
files can be replaced; a file changed by both upstream and market is a conflict,
never a blind overwrite. Market wrappers/translations remain intact.

AI News Radar tracks the actual upstream `master` branch. Its existing generator
and the five previously reported alerts are not changed by this tooling PR.
Real read-only discovery currently detects a conflict in locally formatted CSS
(`assets/styles.css`); the safe result is a draft/manual reconciliation, not
an overwritten wrapper or a claim that the newer upstream already passed.

## Publication and merge authority

Both publishers verify the maintainer credential (`MARKET_MAINTAINER_TOKEN`)
for `mashagua` before publishing. Commits and pushes keep that identity. Only
`gh pr create` uses the job's separate `github.token` (`MARKET_PR_TOKEN`).
A missing maintainer credential leaves discovery in audit-only mode. A failed
bot creation never falls back to opening the PR as the reviewer.

The repository must allow GitHub Actions to create PRs in **Settings → Actions
→ General → Workflow permissions**. If GitHub asks for **Approve workflows to
run**, authorize CI after inspecting the proposed changes. That action does
not submit a review. On new `github-actions[bot]` updates, `mashagua` is
requested when ready and must approve using the current run summary. The gate
checks numeric IDs, account types and current repository access. Existing
human-authored PRs keep their author and require a different reviewer.

The merge workflow runs after CI, reviewer requests and review events, hourly
at minute 47, and manually. It only checks out **current main**, not PR files or
workflow artifacts; it never runs PR/upstream code. Labels and PR JSON are not
trust roots. For each trusted same-repository update PR it:

1. Independently rediscovers/re-fetches the target and recomputes the complete
   allowed proposal using trusted-main policy and special-review records.
2. Requires the complete PR diff to equal that result. Tooling/workflow changes,
   changed review exceptions, foreign paths or forged receipts cannot enter.
3. Independently proves byte/mode-identical installed payloads and top-level
   `SKILL.md` semver-only changes (all other bytes, inventory and modes identical).
   This is not a behavioral security audit: instructions, scripts, dependencies,
   license/NOTICE and install-scope changes are not covered by that proof.
   Every automatic upstream merge additionally requires an **APPROVED human
   maintainer review on the exact head and audited current base**, with the line
   `market-reviewed-update: <full-head-SHA> <full-base-SHA>`. Substantive
   installed-content changes still need the existing additional line
   `market-reviewed-no-expansion: <full-head-SHA>` on such an approval.
   The reviewer must be a different non-bot user with write/maintain/admin access;
   the collaborator-permission response must identify that exact numeric user.
   Ambiguous login/type observations, stale, dismissed, pending and self reviews do not count. Independent source
   audits still run; clearance cannot waive license, dependency, inventory,
   permission, special-review or receipt failures.
4. Requires all applicable checks, statuses and workflow runs to be successful
   on the exact final head, including validate, translate, the upstream
   request and the mandatory `market/upstream-review` commit status. Current Market has an active official
   CodeQL dynamic default-setup workflow; require the actual successful
   aggregate CodeQL Advanced Security check and exact official dynamic run.
   The provider's complete successful run-attempt job inventory determines
   applicable language jobs: every selected job must have its corresponding
   genuine completed-success check and suite. Do not require all three
   language names on every run; missing/empty/incomplete CodeQL evidence is
   not proof of nonapplicability. The upstream request's actual check must
   belong to the exact official current-head workflow and the actual successful
   request job of its current run attempt; an old green check is not enough
   after a rerun. These new requirements
   apply to future gate evaluations, not retroactive claims about historical
   request scheduling. The review status normally requires an authentic
   Copilot `APPROVED` decision and the human approval above. A missing review,
   timeout, ordinary comment or failed invitation never counts as approval.
   See [Review recovery](#review-recovery) for the narrow quota exception.
5. Requires current-base ancestry, a clean server state, and active strict
   server-side up-to-date rules for validate/translate to close the base race.
   Fresh reviews, permissions, checks and head/base identity are re-read before
   the merge API binds the expected head, uses squash, and has no bypass.
   Structured eligibility/held reports identify exact head, base and reason.
   They describe this trusted auto-merge route only; **a successful workflow or
   report is not a server-side required check on its own**. Repository maintainers
   need to configure and protect a trustworthy exact-candidate required check
   or equivalent approval rules separately to enforce review for every merge
   route. This source change creates no Check Run, changes no repository rules
   or credentials, and does not characterize historical manual merges as bypass.
6. Merges at most one PR per run, then stops because main has advanced. Behind
   branches remain held for a normal merge update and new final-head checks.

Thus this does **not** promise unreviewed autonomous merging of arbitrary changed
skill scripts/prompts. A real exact-head human no-expansion review is the
additional behavioral authority; automation does not invent that attestation. This mechanism PR itself is outside the allowed diff and must
be reviewed/merged separately by a maintainer.

### Review recovery

For trusted same-repository PRs on `updates/` and `tracked-updates/`,
review submissions, edits and dismissals wake the trusted workflow. The event
job has no permissions and supplies no review evidence. The trusted job uses
the repository token with `statuses: write` to refresh `market/upstream-review`
from live reviews **before** checking mergeability. Missing reviews remain
pending without occupying a runner. The hourly scan catches missed events.
Only changed decisions are posted. An approval can be withdrawn again.
The merge step rechecks reviews and permissions independently of this status.

If the latest official Copilot review on this head reports insufficient quota,
the designated reviewer can perform the review instead. After inspecting the diff, submit **one Approve review** after the
quota response with both lines from the **Merge verified upstream updates**
run summary (full SHAs, numeric Copilot review ID):

```text
market-reviewed-update: <head> <base>
market-reviewed-quota-fallback: <head> <base> <quota-review-id>
```

Behavioral changes still require `market-reviewed-no-expansion: <head>` on
the same approval. A new head, base or quota receipt requires fresh evidence.
Unrecognized responses stay pending. Existing failed checks on pre-migration
heads are not waived. Update those branches to current main and review the
new head. Ordinary PRs and manual repository rules are unchanged.

Daily discovery is scheduled for 09:20 Asia/Singapore (GitHub can delay execution).
Git and configured-source publishers each default to unlimited Ready PRs and
30 new blocked drafts, ordered by oldest catalog update first.

### Builtin Skill review after squash

`Market validation` runs `catalog-i18n` and the read-only `builtin-review`
workflow independently. Both must succeed for the required `validate` status.
The separate `translate` requirement is unchanged.

* A missing or off-branch reference is reported as historical on a PR only
  if the whole Skill tree (including metadata), bootstrap membership and
  diagnosis match the base. Manual full audits still flag these references.
* Commit new content first, review it, then bind both references to that
  exact commit in a subsequent commit. New drift, invalid evidence and
  lost review scope fail validation. Check the job summary for affected IDs.
* A squash may leave the reviewed commit outside main history. The repair
  workflow runs on Skill pushes to main or by manual dispatch. In an isolated
  clone it looks up full SHA references from the base in the official Market
  repository only. The offline audit never fetches or executes Skill code.
  At most 12 missing commits are fetched per run, with a 30 second limit each.
* Only identical paths, file types, modes and Git blobs (including LICENSE,
  NOTICE and nested metadata) qualify. Only the two root metadata references
  change. The workflow checks the resulting commit and proposes a repair PR
  for manual review. It never overwrites branches or auto-merges repairs.
  If the original snapshot is unavailable, a maintainer must review the
  files again, bind the current base or a newer snapshot to both fields and
  record a later review time in both timestamps. CI checks the declaration
  and file identity. It cannot establish that a human performed the review.

### Local source watches

The optional `localWatches` list in `config/verified-updates.v1.json` is read-only.
Each group fetches one repository and compares the selected paths, file modes
and root license/notice files. A missing source or path is reported separately.
Guizang PPT and Presentation Forge use their recorded `pinnedRef`. The five
Anthropic paths named in [third-party notices](../THIRD_PARTY_NOTICES.md) use
an `observedRef` because the original import revisions are unknown. This detects
changes **after** that observation and makes no claim that local copies match it.
Unchanged watches remain in `tracked-results.json` without individual issue rows.
Review changes and reconcile local adaptations before advancing the baseline.
Watches never grant admission, modify skill files or consume PR quotas.

### Shared Git updates

Up to eight installable Git pointers with distinct skill paths, the same repo,
branch and target commit can share one Ready PR and one quota slot. The branch
is `updates/group/<sorted-ids-joined-by-+>-<12-hex-pin>`. Held entries, collections
and blocked audits stay out. A failed combined validation falls back to individual
handling before any push. Publication failures never trigger duplicate submissions.
The verified merge job rebuilds every member and checks the whole diff, pins and
receipts. The general green-PR queue may refresh a branch but cannot merge a group.
Existing grouped PRs stay untouched. Closed group pins are also suppressed when
processing a subset using the latest 1,000 closed PRs.

### Individual proposals

An existing
open PR for a skill is preserved, not overwritten; the same closed candidate is
not recreated. When an existing **bot-authored Draft PR** for the exact same
target SHA passes fresh re-audit under updated `main` policy/special-review
records (with zero manual human commits/files on the draft branch), the proposer
merges `main` normally (no rebase/force-push), re-runs all catalog/i18n
validators, updates the receipt/body, and marks the PR Ready (`gh pr ready`).
When upstream has moved to a newer SHA that passes fresh re-audit and the older
open Draft PR is bot-authored only (no manual edits), the proposer closes the
stale Draft PR with a comment and opens a fresh Ready PR for the new SHA (with an
expanded re-audit budget of `max(limit * 4, 25)` so open Drafts do not starve).
Non-installable entries (`availability != "installable"`, such as `listing-only`)
are reported as `governance-blocked` in coverage rather than opening doomed Draft
PRs. For single-file size budgets, non-executable raster images (`.png`, `.jpg`,
`.jpeg`, `.webp`) are permitted up to 5 MiB while scripts, code, SVGs, docs, and
other files remain strictly capped at 1 MiB. When the only audit blocker is a skill name, description, or other frontmatter
declaration change, the proposer syncs catalog metadata and bilingual listing
descriptions, writes `special-review.v1.json` evidence bound to the exact old and
new pins (`reviewedBy: automated:static-diff-review`), reruns the audit plus
catalog, i18n and translation checks, and opens a normal ready-for-review PR if
all of that passes. The resulting PR is for human review and is not auto-merged.
If the sync or any check fails, or if the description change appears with any
other blocker, the existing draft behavior is kept. Adding or removing any
physical `SKILL.md` in the upstream repository, including files outside the
declared collection paths, counts as a collection membership change and stays a
draft for human review. Discovery/audit/validation
failures otherwise retain old admission and become drafts/manual findings.
Nothing automatically promotes listing-only.

## Offline checks

```sh
uv run scripts/catalog/validate_catalog_metadata.py --require-complete
uv run scripts/i18n/validate-i18n.py
uv run scripts/i18n/translate.py --check
uv run --with pytest --with jsonschema --with pyyaml --with 'lxml>=5.3,<7' --with 'defusedxml>=0.7' python -m pytest scripts
```

`uv run scripts/catalog/publish_tracked_updates.py` performs real discovery and
audit planning without publication. `merge_verified_updates.py` defaults to
verification-only and must run from current main; `--merge` additionally requires
the maintainer credential, collaborator-permission read access and every gate above. Do not run publishing/merge flags
as a smoke test against real PRs.

## Direction-review correction (2026-11-25)

The original implementation incorrectly required every CodeQL language job on
all updates, including JSON-pointer changes that do not schedule those jobs.
Only baseline jobs are mandatory by name; every latest applicable returned check,
status and workflow run must still succeed. No CodeQL failure is ignored.
The byte-change gate was also too broad: an independently proven SKILL version-only
change is now automatic. This deliberately does not promise that metadata checks
can prove arbitrary upstream script/instruction behavior safe. Expanding that
coverage needs a real behavioral review mechanism, not deletion of the safeguard.
Identity verification, trusted-main re-audit, local-patch preservation, finite
budgets, exact-head binding, strict server rules and no-admin/no-force stay intact.

## Special-review and release-gate requirements (2026-11-29)

Three additional gates learned from manual PR reviews (`#368`, `#358`, `#360`) are
now encoded in `schemas/special-review.v1.schema.json` and
`scripts/catalog/audit_skill_update.py`:

1. **Client release gate for `acceptedClientAttachedNotices`**: Binding a verified
   client source commit/tree (`CLIENT_COLLECTION_NOTICE_IMPLEMENTATIONS` or
   `CLIENT_STANDALONE_NOTICE_IMPLEMENTATIONS`) proves the implementation, not that
   users have received it in a public build. Before clearing Draft on a notice-delivery
   update, confirm the verified implementation is shipped in an official client release
   (e.g. `DesireCore v10.0.214`) with no unverified drift in `skill-staging.ts`,
   `market-install.ts`, or `source-fetch.ts`. Record the release tag in
   `acceptedClientAttachedNotices.clientReleaseTag` when bound to a shipped build.
2. **Exact-pin non-inheritable license exceptions (`acceptedExactPinLicenseException`)**:
   Entries without a standalone `LICENSE` file (such as `follow-builders`, which relies
   on a one-line `README.md` MIT declaration) never inherit a previous human exception
   across commits. Each new pin requires an explicit exact-`fromRef`→`toRef` review
   record binding the unchanged evidence SHA-256, updated bilingual catalog descriptions,
   and a dated review document under `docs/`.
3. **Behavioral security review gate (`acceptedBehavioralSecurityReview`)**:
   When an upstream snapshot modifies credential/environment loading, browser cookie or
   consent gating, authorization/network boundaries, or `.skillignore` inside the
   install scope (such as `last30days`), matching dependency hashes alone is insufficient.
   A read-only behavioral review document under `docs/reviews/` must be committed and
   bound to the exact `fromRef`→`toRef` pair and `reviewedPaths` in `special-review.v1.json`.
   This remains a read-only review boundary, not a security certification or runtime acceptance.

### Diagnostic scope boundaries (false-positive fixes, no new exemptions)

`scripts/catalog/update_diagnostics.py` keeps every fail-closed gate, but no longer
blocks on facts that cannot affect the installed payload:

1. **Single-path installs list only what they read.** When an entry has a
   `source.path` and no `children`, diagnostics list the selected subtree, root-level
   files, declared license/notice evidence paths and `.claude-plugin`/`.codex-plugin`
   manifests instead of the whole repository. A monorepo with more than 20,000
   unrelated files (for example `openclaw/openclaw`) therefore reaches its real gates
   instead of stopping at `independent-static-diagnostics: not_checked`. Whole-tree
   and collection installs still list the complete tree.
2. **Historic malformed fixtures outside every member scope are informational.**
   `frontmatter-parse` stays `blocked` for a newly added or in-member unparseable
   `SKILL.md`. Only a file that was already unparseable at the old pin and lies
   outside every declared/discovered member scope (such as an upstream test fixture
   that is malformed on purpose) is reported as `info`, with `insideMemberScope: false`.
3. **`acceptedBehavioralSecurityReview` is honored by diagnostics.** A valid review
   bound to the exact `fromRef`→`toRef` whose `reviewedPaths` cover every changed
   authorization/credential/configuration/network path turns
   `authorization-config-network-review` into `info`. Missing paths are listed in
   `unreviewedPaths` and keep the row `manual_review`; an invalid or other-pin review
   is reported in `behavioralReviewError`.
4. **Images named after a license are not license evidence.** `protected_audit_path`
   ignores image extensions (`.png`, `.jpg`, `.jpeg`, `.webp`, `.svg`, `.gif`, `.ico`,
   `.bmp`, `.avif`), so an icon such as `license.svg` can sit inside an `excludePaths`
   directory. `LICENSE*`/`NOTICE*`/`COPYING*` text files and dependency manifests stay
   protected.

Root `NOTICE` delivery depends on the install type, because the verified client
implementations differ:

- **Standalone installs** attach only the catalog license evidence file
  (`governance.license.evidencePath`). A client-attach review cannot clear
  `installed-notice-delivery` for a separate root `NOTICE`, even if a readback lists one.
- **Collection child installs** attach every root `LICENSE*`/`NOTICE*`/`COPYING*` file
  (`attachNoticeFilesFrom` → `listRootNoticeFiles`). When the valid
  `acceptedClientAttachedNotices` readback for a child scope lists the root notice with
  `sourceName` equal to its path and the SHA-256 of its bytes at the new pin, the row is
  `info`. A missing entry or a stale hash keeps it `blocked`.

### Audited carry-forward rules (reducing repetitive Drafts without skipping checks)

To prevent routine updates from repeatedly falling back to Draft when the underlying
risk surface has not changed, two opt-in carry-forward hooks are supported in
`special-review.v1.json` — **both still run full automated audits on every new commit**:

1. **Client-attached notice carry-forward (`acceptedClientAttachedNotices.allowCarryForwardWhenUnchanged: true`)**:
   - Requires a valid shipped `clientReleaseTag` (e.g. `v10.0.214`) in addition to the
     verified `clientCommit`/`clientTree`.
   - On every new upstream commit, the auditor still verifies: (a) the root notice file
     is byte-identical to `noticeSha256` and passes `mit_grant` when MIT; (b) install
     scopes match `scopes` exactly; and (c) no install scope introduced a colliding
     top-level `LICENSE`/`NOTICE`/`COPYING` file.
   - All other audits (dependencies, frontmatter/description, file budget, nested licenses)
     and merge-time human no-expansion reviews for substantive code changes remain active.
2. **Data-only license exception carry-forward (`acceptedDataOnlyLicenseException`)**:
   - For entries such as `follow-builders` that refresh JSON feed files daily without a
     standalone `LICENSE`, allows specifying explicit exact `allowedDataPaths` (no globs,
     no `SKILL.md`, no scripts/manifests/licenses).
   - On every new upstream commit, the auditor verifies: (a) `evidencePath` is byte-identical
     to `evidenceSha256`; (b) **zero** files outside `allowedDataPaths` were added, removed,
     or modified; and (c) every changed data file parses as a JSON object with an identical
     top-level key set (`requireValidJson: true`, default). Any deviation immediately blocks
     for human review.
