# blog-chart 快照复审（`354442348815` → `cb1e6b6006a9`）

旧 pin：`354442348815a7f0327077ad89af2c43cf4b4ab4`；目标 pin：`cb1e6b6006a902424e72820e25b5a5b37ab25825`。
审核人：`mashagua`。复审日期：`2026-12-10`。上游仓库：`AgriciDaniel/claude-blog`。

## 1. 根 LICENSE 与 NOTICE

- 根 `LICENSE` 在两个 pin 上逐字节相同：1,074 bytes，SHA-256 `1ed335ede0a9219040a4c72bfe8d9a8fe4d7315b0e99b9e23ce240d267ce82a9`。文本是完整 MIT 许可，版权人为 AgriciDaniel。
- 根 `NOTICE` 由 4,270 bytes 增至 5,026 bytes。SHA-256 从 `d55d027b4e159c562dc7d96a6413174730dcdbd8bbf912829a4b65091d8ab4f8` 变为 `18d9dd8799d951a5e797db486fa5db0b78b0599616728bc39f9629a307d8f999`。差异只在文末贡献说明之前插入一节：README 场景 SVG（`assets/readme/*.svg`）嵌入 Geist、Geist Mono、Silkscreen、Pixelify Sans 的子集，并指向仓内 `assets/readme/OFL.txt` 的 SIL Open Font License 1.1。原有 impeccable、last30days-skill 与 FLOW 归属段落都保留。
- 这些字体文件不在 `skills/blog-chart` 安装范围内。`NOTICE` 仍是仓库根上的产品归属文件，本次接受的是新文件的完整哈希，不是删除或改写旧归属。

## 2. 根依赖清单

- `pyproject.toml` blob `f825ec6fd1d299d0a7be4be9daea05e5eab0273c` → `eb495bae546eaeb6653bef7c0a4b835015df63d3`：项目版本 2.3.1 → 2.4.0，`requires-python` `>=3.11` → `>=3.11.5`，`presentation` 与 `dev` 额外依赖里的 Pillow 下限 12.3.0 → 13.0.0。
- `uv.lock` blob `fdd7cda8ca0592408f7fccf577898016f79c4443` → `0a1026a3b229b7ffcd95d32882e6ae762dfc6dba`。包版本变化为 brotli 1.2.0 → 1.2.1、brotlicffi 1.2.0.2 → 1.2.1.0、certifi 2026.7.22 → 2026.10.23、claude-blog 2.3.1 → 2.4.0、filelock 4.0.12 → 4.2.4、nltk 3.10.3 → 3.10.4、oauthlib 4.0.0 → 4.0.1、opentelemetry-api 1.45.1 → 1.45.2、pillow 12.3.0 → 13.0.0、pyasn1 0.6.4 → 0.6.5、setuptools 84.0.0 → 84.2.1、soupsieve 2.10 → 4.1.3。
- `requirements.txt` blob 未变。`requirements.lock` 不在审核依赖文件名集合内；它的 20 行差异是编译目标注释改为 Python 3.11.5，以及 nltk、setuptools、soupsieve 的哈希与上面锁文件同向。`skills/blog-chart` 内没有这些清单。图表脚本使用 Python 标准库。

## 3. 安装副本回读

2026-12-10T07:17:28Z，对目标 pin 的 `skills/blog-chart` 检出目录执行 DesireCore `109679f985346a1b01837a48cb3ee930a76c9d71`（tree `f23ce58f991b00e9c294f733642640fdc8b5d990`，发行版 `v10.0.220`）里 `attachRootNoticeFiles` 的附加步骤：先附加目录声明的 `LICENSE`，再附加 `NOTICE`。附加前顶层只有 `SKILL.md`、`references`、`scripts`。附加后得到普通文件：

- `LICENSE`，`sourceName=LICENSE`，SHA-256 `1ed335ede0a9219040a4c72bfe8d9a8fe4d7315b0e99b9e23ce240d267ce82a9`
- `NOTICE`，`sourceName=NOTICE`，SHA-256 `18d9dd8799d951a5e797db486fa5db0b78b0599616728bc39f9629a307d8f999`

没有重名，因此没有改名。这是该已核验附加函数对这个 pin 的安装副本回读，不是许可例外，也不延伸到以后的 pin。目录因此要求客户端 `10.0.220`，并声明 `compliance.noticePath` 为 `NOTICE`。

## 4. 安装范围差异

`SKILL.md` 的 frontmatter `description` 未变。正文只把一处命令示例的双引号改成单引号。`scripts/generate_chart_svg.py` 增加 MDX 花括号转义，并在写入时拒绝符号链接。文件名未落入授权/凭据/配置/网络门禁。未执行该脚本。

## 5. 审核边界

未执行上游代码，不构成安全认证或运行验收。
