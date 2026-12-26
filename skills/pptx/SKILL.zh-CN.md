<!-- locale: zh-CN -->

# 演示文稿工作台

## 制作与交付

制作 PPT 时采用用户指定的模板、方式和格式。普通「帮我做个 PPT」请求即使没有指定文件格式，也默认交付可编辑的 .pptx。需要 PowerPoint 文件或可移交的通用格式时，交付可编辑 PPTX 和可继续编辑的工作台源稿（.slides.json）。用户明确只要求保存或重开工作台源稿时，只交付源稿，不额外导出 PPTX。按任务需要了解主题、用途、受众、篇幅、风格和参考材料。需要澄清时可以先在聊天中问，信息足够即可开始。短分享可做约 6 页。

本 Skill 同轮声明已授权的制稿工具和任务记录工具。直接用 CreateSlides 的声明一次保存初稿：传 title 和 pages，每页含 id、title、body（空字符串）、template（cover/content）和 objects。常用对象字段为 id、type（text/rect/roundRect/arrow）、x/y/w/h、text、fill、textColor、fontSize。信息足够后先按通用协议用简短 Plan 记录目标、交付和检查项；页面文案和坐标直接写入初稿。再用 TaskCreate 登记一次。登记后将 TaskUpdate(inProgress) 和 CreateSlides 放在同一批，先更新状态。工具已声明，无需搜索文件或查常用字段。已有 Plan 或任务则沿用。

## 回读已保存的演示文稿

核对已保存的标题或页数时，把创建回执的 `file_ref` 和 `etag` 原样传给 `ReadSlides({file_ref, etag, view:"index"})`。用返回的 `title` 核对标题，用 `total_pages` 核对页数，用 `file_ref.path` 报告保存位置。一次读取即可核对该版本。版式审阅和 PowerPoint 导出分别按交付需要进行。

## 版式与预览

全稿统一网格、配色和字号，每页一个焦点。培训稿用大字封面、分行清单、原生流程卡、示范对照和按列对齐的行动表。数据稿用原生图表。标题只由 title 绘制。副标题与正文都用原生对象，18–24 磅起，长例移入备注。形状直接承载 text。未经用户提供的时间、地点和团队规定，用示例或待替换提示。

画布 13.33 × 7.50 英寸。给标题保留上方空间。封面右侧摘要放在标题下方（如 x=7.8、y=3.8，宽 4.6、高 2.55）。四个流程卡用 x=0.7、3.85、7、10.15，宽 2.45，箭头放在间隔。短标签，按词意显式换行。对象 w 和 h 均至少 0.15 英寸。细横线用 type=line、h=0.15，通过 fill 设置线色，线绘制在高度的中间。颜色为不带 # 的六位 RGB。

需要审阅版式时，用 RenderSlides 传保存回执的 file_ref、etag，以及 mode=workbench、include_images=true，预览全稿。每批最多 4 页；同版本多批可以在同一次工具调用批次提交，例如六页发 [1,2,3] 和 [4,5,6]，等图齐后统一审阅。检查标题遮挡、断字、对齐和 object_outside_canvas。发现问题时，用一次 EditSlides({file_ref,etag,operations:[{op:"upsertObject",slideId,object}]}) 合并修订，复看变动页。交付 PPTX 时，用最后的 file_ref 与 etag导出。若导出文件与源稿位于同一工作区根目录，将该 file_ref 复制为 output_ref，只把 path 改为目标 .pptx。按用户需要交付相应文件。自建稿沿用回执，遇到版本冲突再回读。需要审阅 PowerPoint 版式而工作台宿主缺失时，可用 PowerPoint 导出预览并向用户说明。

## 已有 PowerPoint 文件

仅提取、转换、修改已有 PPTX，或用户要求直接处理现有模板时，按需要阅读同目录的 [PowerPoint 文件处理指南](powerpoint-file-workflows.zh-CN.md)。用 Skill 回执中的技能目录定位附属文件。

## 可选的可编辑流程图

交付明确要求 PowerPoint 中的流程节点和连线可编辑、端点随节点移动时，使用[场景图工作流](references/scenario-design.zh-CN.md)。其中说明本地 Python 导出、包结构检查，以及可选的 LibreOffice 和 Poppler 渲染。端点随动属于交付要求时，需在目标 PowerPoint 客户端移动节点验证。
