# Follow Builders exact-snapshot review / 固定快照复审

Reviewer: mashagua. Review date: 2026-11-29 (Asia/Singapore).

- Previous pin: `669f7f4b5320ac69ac2360fa8278b314834ed34c`
- Accepted target: `91cccf122b7d2420d9268b69534e39cf42558289`
- Install scope: whole upstream repository, unchanged; no repackaging, exclusions or resource removal.
- Policy used: `acceptedDataOnlyLicenseException` from desirecore/market#400 (`e5f31b4c3787a4ee14617bf18143c9b28cf95df4`), not `acceptedExactPinLicenseException`, and not an invented LICENSE file.

| Check / 检查 | Evidence / 证据 | Decision / 结论 |
| --- | --- | --- |
| License exception / 许可例外 | README.md SHA-256 `ed622ec7b1c36417b3b5d684cb995611ce55c2f1987d8a7a6815c314f4447db7`; identical at both pins; ends with License / MIT; no standalone LICENSE | Carry forward the existing catalog-specific one-line-license exception only because the official data-only allowlist and JSON-structure gates passed on this exact new pin. 不自动沿用到未来版本。 |
| License delivery / 许可携带 | README.md lies inside the unchanged whole-repository install scope | No parent-directory notice attachment is required for this entry. Official diagnostics recorded `installed-project-notice` as info after the data-only check passed. |
| Source delta / 来源差异 | `669f7f4b5320ac69ac2360fa8278b314834ed34c..91cccf122b7d2420d9268b69534e39cf42558289` is four `chore: update feeds [skip ci]` commits; exactly the four JSON files below change; all parse as JSON objects and retain their top-level keys | Feed/state data update only; no script, workflow, skill instruction, source configuration, dependency or lockfile changes. |
| Third-party material / 第三方内容 | Feeds contain public posts/transcripts/links | Retain respective rights and service terms; the repository MIT mention is not a grant to relicense all third-party content. |
| Runtime and authority / 运行与授权 | Node.js/npm prerequisites and Telegram/Resend credentials, fees and explicit send/schedule permission remain disclosed | No upstream code or external service executed; not runtime, safety, or actual-delivery acceptance. |

## Changed data hashes

| Path | Previous SHA256 | Target SHA256 | Top-level keys (unchanged) |
| --- | --- | --- | --- |
| `feed-blogs.json` | `2eeaa43ded740708657304cb2feb3b672d0ee9a8e59673acc4322e168d447ad7` | `8d476ee02a9ec1cc48816a73ae77aab059aed8d912938063fe8f45a5a26ae2b0` | `generatedAt`, `lookbackHours`, `blogs`, `stats` |
| `feed-podcasts.json` | `7d750dae02b130b7866c7c4ca22e0886c59b1d92711bac7991c45c43f066d4cf` | `5b9eeffc78e40cbf57e209b8128b6403bfbb4f4ca4ad152e13e76ac0f930f276` | `generatedAt`, `lookbackHours`, `podcasts`, `stats` |
| `feed-x.json` | `dd05d55e10567d0f715a39abff5fe4b79c63476ad39e496b304cf33412832664` | `7e5eee557c7f473947507ea5dde74fe16de3adde229319edaa961985bd8cc210` | `generatedAt`, `lookbackHours`, `x`, `stats` |
| `state-feed.json` | `1f7ce4943974795160dc1913350a0f0fccb12b15325c1e2fe475fa18bce374ca` | `276ce7c10cd2b39794984ba22af56eca84c11479b0c85e6955ad9f8639e69484` | `seenTweets`, `seenVideos`, `seenArticles` |

Unchanged files include `SKILL.md` SHA-256 `c0e801510917befd8efe89b190993472673bad1b79c5c81b95203f0a58c185fa` and `scripts/package.json` SHA-256 `e06010b593051752f71c432318aee9f99e78d0b04254f6ae5d4e32a03bca16bd`. All other upstream files are unchanged according to the exact-pin full diff (`22` installed files).

## Official audit

Command (run from a box copy of desirecore/market at `e5f31b4c3787a4ee14617bf18143c9b28cf95df4`, against a local clone of zarazhangrui/follow-builders containing both pins): `audit_snapshots(repo, entry, sidecar, {ref: 669f7f4b5320ac69ac2360fa8278b314834ed34c, head: 91cccf122b7d2420d9268b69534e39cf42558289}, observed_at=2026-11-29T14:31:28Z, special_review=skills/follow-builders/special-review.v1.json)`.

Result: passed. `inspect_snapshots` produced only info rows (`pin-bound-license-exception`, `installed-project-notice`, `installed-content-delta`); no blocked, manual_review, or not_checked rows. Machine receipt `upstream-audit.v1.json` is attributed to `automated:source-license-metadata-v1` at `2026-11-29T14:31:28Z`; this human review does not impersonate that receipt. `contentManifestSha256` `0a06ba8d4c2e0ecfc684918ac53d9541404af5d85f312a3f3639eb5b68394539`, `fileCount` 22.

The long bilingual catalog descriptions were updated to name this exact new pin before the passing audit rerun; entry `shortDesc` values are unchanged because upstream `SKILL.md` is unchanged.
