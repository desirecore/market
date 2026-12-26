# Obsidian 技能路径迁移复核

2026-12-26，`codex:static-review` 核对了 [上游的两个固定版本](https://github.com/kepano/obsidian-skills/compare/3ccff5338ea700537839b21900aa5358a0402c98...43d0e1faa2c671b07264cfd5e2406d6f5745eba5)。五项分别从 `skills/<id>` 移至 `plugins/obsidian/skills/<id>`，上游的其他技能未加入本次迁移。

| 技能 | 安装范围内的 Markdown 文件数 | 使用前核对 |
| --- | ---: | --- |
| defuddle | 1 | 核实 CLI 和网页访问权限，未授权不安装依赖 |
| json-canvas | 2 | 本地检查节点和引用，预览需兼容查看器 |
| obsidian-bases | 2 | 启用 Bases，[看板要求 Obsidian 1.14+](https://github.com/kepano/obsidian-skills/blob/43d0e1faa2c671b07264cfd5e2406d6f5745eba5/plugins/obsidian/skills/obsidian-bases/SKILL.md#L276-L278) |
| obsidian-cli | 1 | 桌面应用须运行，检查 `obsidian help` 的实际输出和目标库权限 |
| obsidian-markdown | 4 | 本地编辑与实际阅读视图验证分开确认 |

## 安装与通知

用 DesireCore `v10.0.220` 标签源码（`109679f985346a1b01837a48cb3ee930a76c9d71`）的 `stageMarketSkillDirectory` 和 `commitStagedSkillDirectory` 将每个目标子目录单独复制到空白临时目录。按官方目录已审核 Git 子目录的 `requiredRootNotice` 契约附加根 LICENSE。核对了 5 份 SKILL.md、5 份通知和每个落盘目录的内容摘要。根 MIT 文本字节不变。每项的 `special-review.v1.json` 记录实际观察时间、目录摘要和通知摘要。

验证覆盖客户端的文件准备、落盘和回读。未写入真实用户目录或锁文件，未调用应用界面、实际笔记库、CLI 或网页服务。最低客户端版本与此次核验的发行版一致。

## 路径审核边界

`acceptedMarkdownMove` 仅绑定所列旧、新提交及路径。旧位置必须消失，新位置此前必须不存在。新旧文件名集合相同，限不可执行的普通 Markdown 文件，技能名与除简介外的结构化声明保持一致。不得排除文件、放宽单文件预算或延迟取回文件。两侧路径分别参与内容对照。简介变化还需单独核验双语文案和 frontmatter 哈希。

复核时向 `audit_snapshots` 提供实际的旧版来源及审核信息、已核对的双语展示和客户端版本、两个固定提交与本次专项记录。验证器读取两棵 Git 子树，在返回的条目及目录记录中填入新路径和提交。新回执另外保留 `source.previousPath`，不得手工改写旧回执代替重审。该迁移不授权后续换版。下次更新须重新取得安装证据，移除已完成的迁移记录。
