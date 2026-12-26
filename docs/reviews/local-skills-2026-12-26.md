# 本地技能来源与许可复核

2026-12-26，`codex:static-review` 从 [市场基线 6e7da73](https://github.com/desirecore/market/tree/6e7da730f7cfbf7e09d2a598157601bc2f931822) 检查了缺少复核记录的 45 个本地技能。此次检查覆盖来源、文件、许可材料、条目维护归属及目录一致性。未运行第三方技能或签发人工授权。已存在独立审核回执的 `ai-news-radar` 保持原状。

## 复核范围和复现

- 43 个目录使用本地内容基线。对每个条目，在上述提交上查找最近一次修改该目录中非 `catalog-metadata.v1.json` 文件的提交。逐项确认该提交可达，且至基线之间除目录元数据外没有文件差异。每项保留具体 Git 提交和路径。此后添加的许可材料、署名和维护者信息在本次 PR 中单独可查。
- 另两个目录有独立上游固定提交。`guizang-ppt` 和 `presentation-forge` 的 `_desirecore/upstream.json` 与目录中的来源一致。通过 Git 对象对照原始许可，随包 LICENSE 分别与固定版本的 AGPL-3.0 和 MIT 文件逐字节一致。市场适配与上游署名分别见[归藏说明](../../skills/guizang-ppt/NOTICE.md)和 [Presentation Forge 说明](../../skills/presentation-forge/NOTICE.md)。
- 复核时间只表示本次检查。原始发行时间、来源观察时间、客户端信任上下文以及软件授权不由此推断。更改技能有效负载时须重新核对所引用的内容版本及适用条款。

可在完整 Git 历史中按以下方式复核本地来源。把 `skill` 改为待查的本地技能 ID，再将输出的提交与该条目的 `provenance.content.ref` 比较。最后一条命令应无差异。

```bash
base=6e7da730f7cfbf7e09d2a598157601bc2f931822
skill=manage-teams
dir="skills/$skill"
ref=$(git log -1 --format=%H "$base" -- "$dir" ":(exclude)$dir/catalog-metadata.v1.json")
printf '%s\n' "$ref"
git diff --exit-code "$ref" "$base" -- "$dir" ":(exclude)$dir/catalog-metadata.v1.json"
```

## 许可和维护者

- 本仓库原创内容按[根许可证](../../LICENSE)分发，随包提供本地副本。人效与资源优化的[初次提交](https://github.com/desirecore/market/commit/20b29df7a48d0335573e5a9bcf5398fcb96c7ce0)已包含同一根许可。该条目仅含技能说明与参考文档，MindOpt 授权与费用须另行确认。
- [原始贡献 #293](https://github.com/desirecore/market/pull/293) 明示原创内容、MIT 及维护者。核对了 PR 作者、合并提交、技能作者和仓库管理权限。验证仅适用于市场条目，不表示第三方平台背书。
- [manage-teams 的迁移记录](https://github.com/desirecore/market/commit/79929fb35f25811a08612279c7e1a4ee6e65c0f7)与官方作者、内置技能索引一致。[Presentation Forge 的引入记录](https://github.com/desirecore/market/pull/83)与随包覆盖层表明市场方维护分发副本。原作者署名保留，上游身份仍未标记为已验证。
- Office 四项及 frontend-design 的本地调整和历史比对记录见[第三方说明](../../THIRD_PARTY_NOTICES.md)。原始引入提交未记录精确上游版本，历史比对点不能代替原始引入版本。Office 四项保留使用前核对适用条款的要求。
