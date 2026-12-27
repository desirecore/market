# pptx 许可与来源 / License and attribution

© 2025 Anthropic, PBC. All rights reserved.

本地版本沿用 `Anthropic Source Available License` 标识。请阅读
[历史版本的完整许可条款](https://github.com/anthropics/skills/blob/98669c11ca63e9c81c11501e1437e5c47b556621/skills/pptx/LICENSE.txt)。
使用受适用的 Anthropic 协议及附加限制约束，其中包括对复制、制作衍生作品和分发的限制。
本说明不授予许可或例外。使用或再分发前须核实相应权利。

The historical terms above refer to the applicable Anthropic agreement and impose
additional restrictions on copying, adaptations and distribution. This notice
grants no rights or exceptions. Verify authorization before use or redistribution.

- 上游许可文件 / Upstream terms · `skills/pptx/LICENSE.txt`
- SHA-256 · `79f6d8f5b427252fa3b1c11ecdbdb6bf610b944f7530b4de78f770f38741cfaa`

## 来源比对 / Source comparison

[首次导入](https://github.com/desirecore/market/tree/76c4f66698b2c40b9e78e216c26cad67cf850d29/skills/pptx)的 58 个文件中，
56 个与[上游历史对照](https://github.com/anthropics/skills/tree/98669c11ca63e9c81c11501e1437e5c47b556621/skills/pptx)同路径文件的 Git 对象一致。
差异涉及 `SKILL.md` 和 `editing.md`。原始导入未记录上游提交号，对照版本仅用于核验。
[本地内容基线](https://github.com/desirecore/market/tree/36f9a0b2093631c035428ea183db0adcb57b4773/skills/pptx)记录了适配的版本。本地调整编辑说明，增加双语演示文稿工作流、运行环境启动器和离线校验资源；[#710](https://github.com/desirecore/market/pull/710) 进一步新增本仓原创的可选场景图 JSON 校验、可编辑连接线 PPTX 导出与包结构/渲染文本检查脚本及测试（仅依赖 Python 标准库，可选渲染由用户本机已安装的 LibreOffice/Poppler 执行）。

The initial import matches 56 of 58 files by path and Git blob ID in the
historical comparison above. The original upstream revision was not recorded.
Local changes include revised editing guidance, bilingual presentation workflows, a runtime launcher, offline validation resources, and locally authored optional diagram-plan validation, editable-connector PPTX export, and package/rendered-text check scripts (#710, using the Python standard library plus optional locally installed LibreOffice/Poppler).

Anthropic 在[后续提交](https://github.com/anthropics/skills/commit/2c5958ecac7cee2b583967a2c4981d0f4a75c579)中将上游版本改为 Apache-2.0。
本地仍含该版本已移除的 `scripts/office/pack.py` 和 `scripts/office/unpack.py` 等文件。现有证据不足以将整个本地包标为 Apache-2.0。

Anthropic later published the upstream skill under Apache-2.0.
The local adaptation retains files absent from that release, including `scripts/office/pack.py` and `scripts/office/unpack.py`. Coverage of the entire local package under Apache-2.0 has not been established.

另见 [DCMI XML Schema 署名与修改记录 / DCMI schema attribution and modifications](scripts/office/schemas/NOTICE.md)。
