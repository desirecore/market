---
license: "Anthropic Source Available License"
name: pptx
runtime_profiles: [office-common, office-validation]
description: "For presentation creation or revision, clarify the topic, purpose, audience, length, style, or materials as needed. Clarification can come before loading the skill. Call Skill when needed with {\"skill\":\"pptx\"} and omit source. Save and reopen editable workbench presentations, review layouts, or export editable PPTX for PowerPoint delivery. Also handles existing PowerPoint files."
version: 1.0.13
type: procedural
risk_level: low
status: enabled
disable-model-invocation: true
provides:
  tools:
    - CreateSlides
    - ReadSlides
    - EditSlides
    - RenderSlides
    - ExportSlides
    - TaskCreate
tags:
  - pptx
  - powerpoint
  - slides
  - presentation
  - office
metadata:
  author: anthropic
  updated_at: '2026-12-05'
  i18n:
    default_locale: en-US
    source_locale: zh-CN
    locales:
      - zh-CN
      - en-US
    zh-CN:
      name: 演示文稿处理
      short_desc: "制作和回读工作台演示文稿，按交付需要导出可编辑 PPTX"
      description: "制作或修改演示文稿时，按需要了解主题、用途、受众、篇幅、风格或材料。需要澄清时可以先问，再按需调用 Skill 加载 pptx（参数 {\"skill\":\"pptx\"}，省略 source）。在工作台保存、回读可编辑源稿和预览版式，需要 PowerPoint 交付时导出可编辑 PPTX。也处理已有 PowerPoint 文件。"
      body: ./SKILL.zh-CN.md
      source_hash: sha256:bc2c2a81407c91ef
      translated_by: human
    en-US:
      name: Presentation Processing
      short_desc: "Create and reopen workbench presentations, and export editable PPTX"
      description: "For presentation creation or revision, clarify the topic, purpose, audience, length, style, or materials as needed. Clarification can come before loading the skill. Call Skill when needed with {\"skill\":\"pptx\"} and omit source. Save and reopen editable workbench presentations, review layouts, or export editable PPTX for PowerPoint delivery. Also handles existing PowerPoint files."
      body: ./SKILL.md
      source_hash: sha256:bc2c2a81407c91ef
      translated_by: human
market:
  icon: >-
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0
    24 24" fill="none"><defs><linearGradient id="pp-a" x1="2" y1="3" x2="22"
    y2="21" gradientUnits="userSpaceOnUse"><stop stop-color="#FF9500"/><stop
    offset="1" stop-color="#34C759"/></linearGradient></defs><rect x="2" y="3"
    width="20" height="15" rx="2" fill="url(#pp-a)" fill-opacity="0.1"
    stroke="url(#pp-a)" stroke-width="1.5"/><path d="M12 18v3M8 21h8"
    stroke="url(#pp-a)" stroke-width="1.5" stroke-linecap="round"/><rect
    x="5" y="6.5" width="5.5" height="1.5" rx="0.5" fill="url(#pp-a)"
    fill-opacity="0.4"/><path d="M5 10h9M5 12.5h6" stroke="url(#pp-a)"
    stroke-width="1.2" stroke-linecap="round"/><circle cx="17" cy="10" r="3"
    fill="#FF9500" fill-opacity="0.15"/><path d="M15.8 8.5v3l2.6-1.5z"
    fill="#FF9500" fill-opacity="0.85"/></svg>
  category: productivity
  maintainer:
    name: DesireCore Official
    verified: true
  channel: latest
---

# Presentation workbench

## Create and deliver

Honor the requested template, method, and format. For an ordinary request such as “make me a PPT,” deliver an editable .pptx by default, even if the user does not name the file format. For PowerPoint or portable delivery, provide the editable PPTX and the editable workbench source (.slides.json). If the user explicitly asks only to save or reopen the workbench source, return that source without exporting a PPTX. Use judgment about what to clarify, including the topic, purpose, audience, length, style, and supporting material. Ask in chat when it helps and proceed once you have enough context. A short talk can use about six slides.

This Skill declares the authorized slide tools and task tracking tools in the same turn. Use the declared CreateSlides contract to save the full draft with title and pages. Each page has id, title, body (empty string), template (cover/content), and objects. Common object fields are id, type (text/rect/roundRect/arrow), x/y/w/h, text, fill, textColor, and fontSize. Once you have enough context, save a short Plan covering the goal, deliverables, and checks. Put slide copy and coordinates in the draft. Then register once with TaskCreate. After registration, batch TaskUpdate(inProgress) before CreateSlides. The tools are declared. Reuse an applicable Plan or task.

## Reopen a saved presentation

To check the saved title or page count, pass the creation receipt’s `file_ref` and `etag` unchanged to `ReadSlides({file_ref, etag, view:"index"})`. Read the title from `title`, the page count from `total_pages`, and the saved path from `file_ref.path`. This checks the saved revision in one read. Visual review and PowerPoint export serve separate deliverables.

## Layout and preview

Use a consistent grid, palette, and type scale with one focal point per page. For training use a large cover title, checklist rows, native process cards, a concrete example comparison, and an aligned action table. Use native charts for data. Render titles through title only. Put subtitles and body content in editable objects, starting at 18–24 pt. Put long examples in notes. Give shapes their own text. Label example dates, locations, and team practices as examples when the user supplied none.

The canvas is 13.33 × 7.50 inches. Keep the upper area clear for the title. Position the right-hand summary below the cover title (for example x=7.8, y=3.8, width 4.6, height 2.55). For four process cards use x=0.7, 3.85, 7, and 10.15 with width 2.45 and arrows in the gaps. Use short labels and wrap at meaningful boundaries. Set object w and h to at least 0.15 inches. For a thin horizontal rule, use type=line with h=0.15 and set its color with fill. The line is drawn at the midpoint of its height. Use six-digit RGB without #.

For a visual layout review, preview the deck with RenderSlides using the saved file_ref and etag, mode=workbench, and include_images=true. Each call handles up to four pages. Submit batches for the same revision together in one tool-call batch, such as [1,2,3] and [4,5,6], then review the images together. Check obscured titles, broken words, alignment, and object_outside_canvas. If needed, combine corrections in one EditSlides({file_ref,etag,operations:[{op:"upsertObject",slideId,object}]}) and preview the changed pages. For PPTX delivery, export with the latest file_ref and etag as etag. For a destination in the same root, copy that file_ref as output_ref and change only its path to the destination .pptx. Attach the files the user needs. Reuse receipts for new drafts and reread on revision conflict. If a requested PowerPoint visual review cannot use the workbench host, use the PowerPoint export preview and tell the user.

## Existing PowerPoint files

For extraction, conversion, or editing an existing PPTX or template directly, open the [PowerPoint file workflows](powerpoint-file-workflows.md) next to this skill as needed. Resolve bundled files relative to the skill directory from the tool receipt.

## Optional editable process diagrams

When a deliverable requires editable PowerPoint connectors attached to process nodes, follow the [scenario diagram workflow](references/scenario-design.md). It describes the local Python exporter, package checks, and optional LibreOffice and Poppler rendering. Verify node movement in the intended PowerPoint client when endpoint behavior is a delivery requirement.
