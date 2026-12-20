# 从 Agentic Awesome Skills 筛选候选技能

维护者可用 Python 3.10+ 和已登录的 GitHub CLI 在仓库根目录手动运行。
工具只读取 GitHub 的提交和文件目录，以及本地市场条目。它不会安装技能、改动目录或发起 PR。

~~~sh
python3 scripts/catalog/discover_aas_skills.py --filter customer
python3 scripts/catalog/discover_aas_skills.py --ref 8d8669e867541f05c3f4de63ccd7d3a15f497452
~~~

默认将 [上游 main](https://github.com/sickn33/agentic-awesome-skills) 解析为完整提交。
用结果中的 ref 固定快照，再用相同的市场版本复核候选名单。上游目录截断时检查失败。

只列出 skills 下恰好包含 SKILL.md 和 LICENSE 的单层目录。两份文件须为非空、不可执行的普通文件，各不超过 1 MiB。
排除本地技能、已登记入口、合集成员和已收录的同源路径。不同名称下的相似功能仍需人工查重。

## 收录前复核

1. 读取固定提交中的技能正文及目录许可证，追溯原作者、改编来源、授权和 NOTICE。根许可证不能替代逐项核验。
2. 检查指令、工具、网络访问、数据授权、费用和宿主兼容性。证据不足时跳过。
3. 仅提交双语入口和目录元数据，固定仓库、路径与提交，记录审核范围。没有独立版本号的技能保留未知状态。
4. 校验目录与翻译后提交审核。候选名单和静态审核都不代表客户端安装、运行或安全验收。

首批四项的来源包括 [Pawel Huryn 的产品技能](https://github.com/phuryn/product-engineering/blob/8ebb50bb1b28dc9e8bc669199493e6020b808cc6/LICENSE.md)
和 [Ilias Ism 的营销技能](https://github.com/Illyism/seo-skills/blob/a158c36a1c2c84a44ee7a1ae69c009caf73e1a35/README.md#license)。
安装指向 AAS 中逐项带有 MIT 许可证的改编版本。市场同步不触发新技能自动收录。
