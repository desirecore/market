<!-- locale: zh-CN -->

# 场景图设计与验收

适用于既要现场讲解、又要留档查阅的流程类演示文稿。

1. 先确定读者要做的判断。每页围绕一个读者能据此行动的问题，例如「什么情况要退回补件？」或「谁确认资料齐备？」。
2. 批量套用版式前，先做少量样页。可选一张总体架构、一张含重要异常的流程，以及另一张对版式或决策表达要求不同的流程。按实际交付尺寸渲染样页，检查最长标签和最难理解的分支。确认可读后再扩展。
3. 把分支和实际发现异常的动作或判断关联起来。给正常路径和异常路径分别写明条件，并画清去向。补件后可以返回上一步，也可以转人工复核或结束在明确的移交点。用节点 ID 指定箭头两端。条件列和一串相邻箭头无法说明这些去向。
4. 保留判断所需的输入、角色、依据和成果。在页脚、讲者备注或索引记录出处。未解决的冲突写明哪处不一致、由谁确认。侧重查阅的细节放附录或备注，必要时按页码索引核对覆盖情况。
5. 按关系选择图式。总体架构通常适合分层呈现；有条件的流程需要标明判断、分支和去向；简单时序可以用短链。先调整信息层级或版式，再考虑缩小字号。改过标签、字体或表行后，复查实际受影响的页面。
6. 同时检查渲染结果和导出的演示文稿。请未看过制作计划的读者仅据成品回答：哪里发现异常、谁来处理、修正后回到哪里、最终交付什么。单独检查遮挡、阅读顺序、投影字号和字体回退，另行核验文件结构。

关键标签优先用真实文本。使用生图时可以把装饰素材与标签分开，采用生成图前核对字形、对比度和关系方向。箭头形状可编辑和连线绑定节点是两种能力。需要移动节点后仍能连线时，在导出的 PPTX 中移动节点实测。已有 draw.io 图和可用的渲染或导入能力时，可复用它的节点标识与边端点；聊天中的 draw.io 预览本身无法证明已经导出为原生 PowerPoint 对象。

## 可选 JSON 图规格检查

需要跨修订保留关系或检查端点时，可使用[图规格 Schema](diagram-plan.schema.json)。规划时可以省略页码，按需提供来源位置、责任角色和成果去向。

使用本技能脚本的完整路径，可以在任意工作目录运行。只需要 Python 3 标准库。

```bash
python3 "<skill-dir>/scripts/check_diagram_plan.py" "<workspace>/diagram-plan.json"
```

退出码 0 表示图规格的结构通过。退出码 2 会用 JSON 的 `code`、`path`、`message` 报告输入或图关系问题。检查器核对 ID 唯一性和边端点；对 `flow` 还检查输入能否到达各节点、节点能否走到终止成果或移交，以及判断是否连接到不同的有条件去向。允许有出口的回退环。`architecture` 允许只描述系统关系，入口和出口由内容决定。结构通过后仍需要核对原文、业务责任、版面和图面实际连接。

例子如下，补齐后返回原核对点：

```json
{
  "diagrams": [
    {
      "id": "request-check",
      "kind": "flow",
      "page": 2,
      "reader_question": "谁补齐缺少的申请信息，补齐后在哪里复核？",
      "nodes": [
        {"id": "request", "kind": "input", "label": "收到申请"},
        {"id": "check", "kind": "decision", "label": "必填信息是否齐备？", "evidence": "申请清单，第 2 节"},
        {"id": "repair", "kind": "step", "label": "补齐申请信息", "owner": "申请人"},
        {"id": "review", "kind": "review", "label": "确认任务范围", "owner": "协调人员"},
        {"id": "handoff", "kind": "output", "label": "移交已核申请", "destination": "交付团队"}
      ],
      "edges": [
        {"from": "request", "to": "check"},
        {"from": "check", "to": "repair", "condition": "否"},
        {"from": "repair", "to": "check", "label": "重新提交"},
        {"from": "check", "to": "review", "condition": "是"},
        {"from": "review", "to": "handoff"}
      ]
    }
  ]
}
```

## 可选可编辑 PPTX 导出

当 `check_diagram_plan.py` 校验通过后，可仅凭 Python 3 标准库将图规格导出为原生可编辑的 PowerPoint 圆角矩形节点与绑定连接点的预设折线连接符（`cxnSp`）：

```bash
python3 "<skill-dir>/scripts/export_diagram_pptx.py" "<workspace>/diagram-plan.json" "<workspace>/diagram.pptx" --font "Arial"
```

- 输出路径必须是既有目录下的新 `.pptx` 文件名（拒绝覆盖已有文件）；单次输入上限为 1 MiB、最多 40 页图（单图最多 16 个节点、32 条边）。
- 退出码 `0` 输出单行 JSON 回执（`status: "exported"`、`path`、`sha256`、`plan_sha256`、`page_count`、`pages`、`visual_review: "not_verified"`）；退出码 `2` 返回 `status: "failed"` 及具体错误码。

## 包结构与可选渲染文本核验

使用 `quality_check.py` 校验 OPC 包完整性、内部关系引用、Content-Type 覆盖项、符合 `MS-OI29500` 的预设连接符几何结构、显式字号下限，以及可选的渲染文本召回证据：

```bash
# 仅做包结构与显式字号静态检查（内存中读取 ZIP/XML，不解包文件、不调用外部程序）：
python3 "<skill-dir>/scripts/quality_check.py" "<workspace>/diagram.pptx" --min-body-font-pt 12

# 包结构检查 + 调用本地 LibreOffice 与 Poppler 生成页面预览并核验渲染文本召回：
python3 "<skill-dir>/scripts/quality_check.py" "<workspace>/diagram.pptx" --render-dir "<workspace>/qa" --pages 1,2 --script han
```

- 退出码 `0`：包结构、连接符预设几何及所选语种（`han`、`lao`、`alphanumeric` 字符召回率 >= 90%）渲染文本核验均通过。
- 退出码 `3`：包结构通过，但未指定 `--render-dir`、本机缺少 `soffice` / `pdftotext` / `pdftoppm`，或所选页面不含 `--script` 指定文字（渲染状态为 `not_verified`）。
- 退出码 `2`：包结构、连接符几何或渲染文本核验失败，或检查期间源文件发生变化。
- **来源可信边界与客户端实测边界**：不传 `--render-dir` 时，`quality_check.py` 仅在内存中解析 ZIP/XML，不释放归档文件也不启动外部进程；传入 `--render-dir` 会使用临时配置目录调用本机 LibreOffice（`soffice --headless`）与 Poppler（`pdftotext`、`pdftoppm`），仅应对本地生成或来源可信的 `.pptx` 启用渲染检查（对外来不可信 `.pptx` 应先维持纯结构检查，或在用户确认的隔离环境中运行）。此外，无头 PDF/PNG 渲染不会验证交互式连线重排；若交付要求移动节点时连线端点随动，仍须在目标 Microsoft PowerPoint 客户端中实际拖动节点确认。
