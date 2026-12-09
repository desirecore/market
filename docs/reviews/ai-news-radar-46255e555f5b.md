# AI News Radar: reviewed upstream reader changes not adopted

The Market package remains a local MIT derivative of LearnPrompt/ai-news-radar.
The exact upstream comparison used for the tracked record is
[`3c663ddab7da78e62365e1ee0e58f34cc9cef09a` to `46255e555f5b0c3b2f1fb8b0aa2bcc906585c49c`](https://github.com/LearnPrompt/ai-news-radar/compare/3c663ddab7da78e62365e1ee0e58f34cc9cef09a...46255e555f5b0c3b2f1fb8b0aa2bcc906585c49c).
The reviewed upstream versions of the two shipped reader pages include an
analytics beacon. Neither shipped local reader adopts it. The tracked map records
the reviewed upstream HTML hashes and keeps the existing installed HTML hashes.
The existing jsDelivr GSAP dependency is unchanged.

The packaged notice retains its pre-#482 bytes and original attribution. This
repository-only note preserves the explanation from #482 without adding it to
the package. The re-audit compares the previously admitted package with the
corrected payload, not with the intermediate #482 payload. It is not a
retrospective claim about the bytes delivered by #482 or about users' installations.

上游新版阅读页加入了统计脚本，Market 保留两个不含该脚本的本地阅读页。
保留原有 jsDelivr GSAP 依赖以及包内原始归属声明；本说明仅存于仓库，不随技能安装。
