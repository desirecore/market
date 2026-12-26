# Third-Party Notices

This repository's own content (DesireCore-authored skills and metadata) is licensed
under the MIT License (see `LICENSE`). Some bundled skills are derived from or
authored by third parties and are governed by their own terms, noted below. The
`license` / `redistribution` fields on each entry are the source of truth per skill.

## Anthropic skills (`anthropics/skills`)

The local Office adaptations retain their historical source-available designation
and `verify-package-terms` policy. Their original imports did not record an upstream
commit. Each notice identifies the reviewed local revision, the comparison
snapshot, the applicable historical license file and its digest.

- [Word documents](skills/docx/NOTICE.md)
- [PDF documents](skills/pdf/NOTICE.md)
- [PowerPoint presentations](skills/pptx/NOTICE.md)
- [Spreadsheets](skills/xlsx/NOTICE.md)

The [historical terms](https://github.com/anthropics/skills/blob/98669c11ca63e9c81c11501e1437e5c47b556621/skills/docx/LICENSE.txt)
restrict copying, modification and distribution. Verify the rights for your use
before proceeding. Anthropic [later changed the upstream license](https://github.com/anthropics/skills/commit/2c5958ecac7cee2b583967a2c4981d0f4a75c579).
Some files in these adaptations are absent from that revision. This catalog
review grants no new permissions.

The [frontend-design adaptation](skills/frontend-design/NOTICE.md) ships with
the [Apache License 2.0](skills/frontend-design/LICENSE.txt). Retain applicable
attribution and identify local modifications.

## Other bundled skills

- [Presentation Forge](skills/presentation-forge/NOTICE.md) retains its upstream MIT license.
- [Guizang PPT](skills/guizang-ppt/NOTICE.md) retains its upstream AGPL-3.0 license.
- [AI News Radar](skills/ai-news-radar/UPSTREAM.md) documents the local packaging and upstream MIT license.
- The [Douyin video download contribution](https://github.com/desirecore/market/pull/293)
  declares MIT. Its author is credited in the [skill metadata](skills/douyin-video-download/SKILL.md).
  The skill license grants no rights to third-party media or services.
- The local [workforce optimization instructions](skills/workforce-optimization/SKILL.md)
  and accompanying documentation use the repository license. MindOpt is separate
  software requiring its own license and deployment.

## Dublin Core XML schemas

Office core-property validation includes DCMI XML schemas in the `docx`, `pptx`,
and `xlsx` skills. XML schemas Copyright © 2011 [DCMI](https://www.dublincore.org/),
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [DCMI Schema Use Notice](https://www.dublincore.org/about/copyright/).

Original authors and annotations are retained; imports are adapted to local paths
for offline use. Each skill includes a `scripts/office/schemas/NOTICE.md` with the
original URLs, source digests, and adaptation details, so attribution also travels
with an independently installed skill.

## External / pointer skills

Skills described only by an `entry.json` pointer (no vendored source) are
maintained by their respective upstreams and governed by each upstream's license.
See the `license` and `redistribution` fields in each `skills/<id>/entry.json`.
Entries with `redistribution: source-pointer-only` or `verify-package-terms` are
not redistributed here; their content is fetched from the upstream at install time.
