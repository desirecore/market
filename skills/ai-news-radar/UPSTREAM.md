# Upstream provenance and local edition

Source: https://github.com/LearnPrompt/ai-news-radar/tree/3c663ddab7da78e62365e1ee0e58f34cc9cef09a
Immutable source commit: `3c663ddab7da78e62365e1ee0e58f34cc9cef09a`. Local packaging version: `2026.12.01` (not an upstream release).

Copyright (c) 2026 LearnPrompt. The 1,068-byte upstream MIT [LICENSE](LICENSE) is preserved verbatim. This is an independently maintained market packaging, not upstream endorsement.

## Changes and exclusions

- Generator, relevance module, overlap helper, requirements, example feed, glossary, original references and selected reader assets (except the explicitly noted classic-page links and CSS EOF whitespace) are byte-identical to the pinned source. No files come from current upstream HEAD.
- Local bilingual SKILL/README instructions replace repository-development guidance with installed-package usage. The new safe launcher requires external absolute output and disables bytecode writes.
- Imported project/skill guides and development docs have an explanatory reference notice and immutable upstream Markdown links. They are reference material, not installed development workflows.
- All original SKILL direct runtime/doc/UI references are represented below. Private feeds, generated data, giant historical archives/caches, screenshots, upstream tests/workflows and external skill-creator tools are not installed; the local SKILL makes no claim they are. Empty history is supported by the unchanged generator.
- Output JSON paths are generated inside the explicitly selected private output directory, not pre-existing package resources. Optional email, social and paid adapters remain separately configured and authorized.

- The classic reader service-status links are normalized for its existing base href. Optional persona scoring and its three prompt files are included; it requires separately authorized provider configuration and is not part of the offline news-generation test. Legacy reader pages are not shipped.
- The optional reader loads GSAP 3.13.0 from jsDelivr with upstream integrity metadata; this third-party CDN dependency is not vendored and requires network access.

## Reviewed later upstream commits (not adopted)

Upstream was reviewed through `46255e555f5b0c3b2f1fb8b0aa2bcc906585c49c`. Apart from regenerated `data/` snapshots (not installed), the only change after `3c663ddab7da78e62365e1ee0e58f34cc9cef09a` adds a Cloudflare Web Analytics beacon (`static.cloudflareinsights.com/beacon.min.js` with an upstream site token) to `index.html`, `classic/index.html`, `en/index.html` and `legacy/index.html`, plus its upstream test. This edition intentionally does not adopt the beacon so that the local reader pages make no third-party analytics requests. `index.html` and `classic/index.html` therefore stay byte-identical to the versions listed below, and `config/verified-updates.v1.json` records the newer upstream hashes as reviewed while keeping the installed hashes unchanged. All other package files are still byte-identical to the pinned source.

## Imported source manifest

| Upstream path | Package path | Source bytes | Source SHA-256 | Changes |
|---|---|---:|---|---|
| LICENSE | LICENSE | 1068 | 1eef1394cbdc77865323cb153d3ffc241af74184246ee253ce5bcfd65b61cc0b | none |
| assets/app.js | assets/app.js | 102479 | 422a2f567fdea4455467a8d05347db3527568e75fdb01687d80e1a2a6a0eafe7 | none |
| assets/icons/apple-touch-icon.png | assets/icons/apple-touch-icon.png | 27296 | 2a3dbb278f16bf538dbbe29fada7b28dddecc3d51f7506d793964e808850d1b7 | none |
| assets/icons/favicon-32.png | assets/icons/favicon-32.png | 2578 | 70a1aa71a978aafbe06ecb8a78cddf0f1f2c16644b59c5f20ec4a90b3464f6a6 | none |
| assets/icons/icon-192.png | assets/icons/icon-192.png | 28836 | 1a3075115f032bee0005ad02a50dcba0c60006e6fd130caa74816081c001df0c | none |
| assets/icons/icon-512.png | assets/icons/icon-512.png | 77149 | 6b2899f623812c35edc3f3a31a5c942229d6a2369639cd971592f827e24d757f | none |
| assets/logo.svg | assets/logo.svg | 1258 | 89c98d5e8288984f204da770eebb7f0dfc37f3e29daeb58787fd69adfbe9fafd | none |
| assets/motion.js | assets/motion.js | 1281 | b27fae1fd3990aced1c803ce619686eadd888b9059933680b4ffd8e7c5118dcd | none |
| assets/og.png | assets/og.png | 48055 | 21cb49329c88a13b1ff149603dbacd872f206ae9e018e2fc4f86fdf49034f5b1 | none |
| assets/service-status.css | assets/service-status.css | 2130 | cbb4e02f81e4f91d7b97d6c9262bccae8f53e831122d976e90cfd85dc525905d | none |
| assets/service-status.js | assets/service-status.js | 6401 | ac001ed9810421f50b5de821d0443176cee94a4b983f1a7a7499f7c6f63ba3fe | none |
| assets/styles.css | assets/styles.css | 40296 | 8abccc265b3eace1e7cc14cbc3980db19c24da226fdd5e67b4bd5172ce102d16 | none |
| assets/view-mode.js | assets/view-mode.js | 4895 | 735a13ac2a954e9bbc74b73bb93c5968278d871108f736b7b2873a1fe94dfdf0 | none |
| assets/view-switch.css | assets/view-switch.css | 2528 | 05b70dd29586a784674f59472f5c9aa5532ac7fe544510ee82fc711a47a0feab | none |
| feeds/follow.example.opml | feeds/follow.example.opml | 2400 | c8f61d59f098f4e0da0de35356b6eae90eb3c4a794b057afd40048bc6ba42ede | none |
| index.html | index.html | 11165 | 1baa31cfc81f54ce74102b58c2ff354c60c3943e77d17cddd44c874a27805fcf | none |
| requirements.txt | requirements.txt | 88 | f206ef31decbffd0ade3fbfebb513158ad27521ee541969e517535865c629ba8 | none |
| scripts/ai_relevance.py | scripts/ai_relevance.py | 13733 | 97d1ea44d04663d21af8ac60ed3b26bd9ee4b55418e6979a31baeea6df0bb4bb | none |
| scripts/evaluate_source_overlap.py | scripts/evaluate_source_overlap.py | 15274 | 9558f13ffc310d4d8523f22d77280f5a470f2e5df3c1c9d477461ac91f9d8375 | none |
| scripts/update_news.py | scripts/update_news.py | 297344 | f9a38c075e7fd3e9b1ff3ccc7b510fb672bf4184d8b067681923518508a0fec6 | none |
| skills/ai-news-radar/agents/openai.yaml | agents/openai.yaml | 294 | 1fbeab04768ce9d0ea35d8c1ae177f626235c2ec615cf7584688d93ca2606324 | none |
| skills/ai-news-radar/references/source-intake.md | references/source-intake.md | 6737 | 1e18da6313d647924c68b49bdc86873b829fa343c55f0dd727f240f6e820692c | none |
| skills/ai-news-radar/references/v2-method.md | references/v2-method.md | 4218 | f415f236fce6981e6f05e063f463e8a412e4cd9b964550184f1b3db7b2c4e8b7 | none |
| translation-glossary.txt | translation-glossary.txt | 1181 | 8eb25938e8436c0f989dbb9f6bc9721cba83889bb48d26fde867d385e65b8b4a | none |
| README.md | references/upstream-project-readme.md | 29798 | 7dd14865345d3e805c7c5ab563708f9c6f5b3ca9a060882efa7ae9aa32bd7d63 | reference notice and immutable upstream Markdown links |
| README.en.md | references/upstream-project-readme.en.md | 26874 | 73d1258dd1f4727e5aa84fff47eb11db4d3506a48043c8deb4220fe41468a580 | reference notice and immutable upstream Markdown links |
| skills/ai-news-radar/README.md | references/upstream-skill-readme.md | 14882 | cea932f854bbbc8473ec1a7fd58e5018833e338fcd7a645da2a3d9fbe1e6fa64 | reference notice and immutable upstream Markdown links; normalize trailing whitespace |
| docs/GPT_HANDOFF.md | docs/GPT_HANDOFF.md | 4650 | cea73994fee7ed4f4485ddb284d4bc66d55aa862412056ba2831ebeabf71f46e | reference notice and immutable upstream Markdown links |
| docs/ROADMAP.md | docs/ROADMAP.md | 5051 | ae5091f2fd10eed5f9e35d5471e4d5c4c70b6cf2ca445cca1db083edb8115934 | reference notice and immutable upstream Markdown links |
| docs/SOURCE_COVERAGE.md | docs/SOURCE_COVERAGE.md | 18201 | a2da2c18b9df1500f9baa29901e1135794f6906e368c856f7304a8db3462bb99 | reference notice and immutable upstream Markdown links |
| docs/V2_PRODUCT_BRIEF.md | docs/V2_PRODUCT_BRIEF.md | 2129 | ff52e938535276b18d70af846659adfecdf56d105310591bd4c6133a499dd2c3 | reference notice and immutable upstream Markdown links |
| site.webmanifest | site.webmanifest | 563 | 5659abfef2d7f05b9a6ace0a876ef8e4ea44e3cc00b0f82fd8b9626feea1d1b9 | none |
| classic/index.html | classic/index.html | 12243 | 1383f8a4a3443186b9d208e3044cbd97d4098d8833caa0346560696c180d365e | normalize service-status asset links under upstream base href |
| scripts/__init__.py | scripts/__init__.py | 28 | c2bbbed5cc8ac8d07249f7d977b61fe2309393444646d0d449b6d7ce7dcf2434 | none |
| scripts/persona_score.py | scripts/persona_score.py | 16284 | 2076ac04af453de9a8c3704f83941fd8fa47b7c29bd3bc4679ec6ed47f001926 | none |
| classic/assets/app.js | classic/assets/app.js | 125951 | f062cfbc43c50729e3251b977f0d60e09bde26e93a2ad1c46189c65fa24d19db | none |
| classic/assets/motion.js | classic/assets/motion.js | 3185 | 90102cd08928d9389fa78dc83a666d58a423202591a3865dd67d78b1cbd95918 | none |
| classic/assets/styles.css | classic/assets/styles.css | 49684 | 0b40b271f4184db829ddead812a71514ab57a4d2115a0f09b348d8ff336f9e70 | none |
| personas/README.md | personas/README.md | 2379 | 3f751906d12eeec8945c6e4e903fb5407103df0c2106f2d589f1d3ac00f9dafd | none |
| personas/cynic.md | personas/cynic.md | 1611 | 72a3c6e4b8619f1568d56af45c57df8b7ff06f4fc80afd17b264df9d3903d6cb | none |
| personas/paper-police.md | personas/paper-police.md | 1679 | 12080a8c861872a214e8a250b63232dea1be53bb87263ed98ff65bd2deb64911 | none |
| personas/pragmatic.md | personas/pragmatic.md | 1674 | d61315341defc8b786aa435dadc19a3fbacd919aa5520644f68addcfd17a79b9 | none |
| assets/i18n.js | assets/i18n.js | 3010 | 985016135729dda9ec8a003701d484bacd1178f246e63feeb0aa26280620d509 | none |
| assets/i18n/zh.js | assets/i18n/zh.js | 8134 | 205052d1275eda35b46e78034d6d8a9c3465acd5236cafdc253fae471ec176d7 | none |
| assets/i18n/en.js | assets/i18n/en.js | 8414 | e5a4b6be606d4253a5a27a6575b21128c5d6bb121808108ad38a3b26ec99c75d | none |
