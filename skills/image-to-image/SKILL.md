---
name: image-to-image
description: >-
  Edit an existing image, change a background or style, or combine reference images with GenerateImage. Use the user’s selected connection and model or their image-generation defaults. Requires access and quota for an image editing service under its own terms. Usage may incur separate charges.
  适用于图生图、编辑已有图片、换背景、换风格、多图融合。
license: MIT
compatibility: Requires DesireCore GenerateImage and an enabled image editing service with model access and quota. Service terms and separate charges may apply.
version: 1.1.0
type: procedural
risk_level: low
status: enabled
disable-model-invocation: true
tags:
  - media
  - image
  - editing
  - img2img
requires:
  tools:
    - GenerateImage
metadata:
  author: desirecore
  updated_at: '2026-12-28'
  i18n:
    default_locale: en-US
    source_locale: zh-CN
    locales:
      - zh-CN
      - en-US
    zh-CN:
      name: 图生图
      short_desc: 基于参考图片的 AI 图像编辑与变换技能
      description: >-
        根据已有图片修改背景、颜色或风格，或结合多张参考图生成新图。使用 GenerateImage，遵循用户指定的接入和型号，未指定时沿用图片算力默认设置。需要有图生图权限和额度的服务，适用其条款并可能单独计费。
      body: ./SKILL.zh-CN.md
      source_hash: sha256:00d4cfa5dd024ee2
      translated_by: human
    en-US:
      name: Image-to-Image
      short_desc: AI image editing and transformation based on reference images
      description: >-
        Edit an existing image, change a background or style, or combine reference images with GenerateImage. Use the user’s selected connection and model or their image-generation defaults. Requires access and quota for an image editing service under its own terms. Usage may incur separate charges.
      body: ./SKILL.md
      source_hash: sha256:00d4cfa5dd024ee2
      translated_by: human
market:
  icon: >-
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0
    24 24" fill="none"><rect x="3" y="3" width="18" height="18" rx="3"
    stroke="#007AFF" stroke-width="1.5" fill="#007AFF"
    fill-opacity="0.1"/><path d="M6 15l3-4 2.5 3 3.5-5 4 6H6z" fill="#007AFF"
    fill-opacity="0.3" stroke="#007AFF" stroke-width="1.2"
    stroke-linejoin="round"/><path d="M14 4l3 3-3 3" stroke="#007AFF"
    stroke-width="1.5" stroke-linecap="round"
    stroke-linejoin="round"/><path d="M17 7H11" stroke="#007AFF"
    stroke-width="1.5" stroke-linecap="round"/></svg>
  short_desc: 基于参考图片的 AI 图像编辑与变换技能
  category: media
  maintainer:
    name: DesireCore Official
    verified: true
  channel: latest
---

# Edit an existing image

Use `GenerateImage` when the user wants to edit, restyle, or combine images. For a new picture from text alone, pass a prompt without a reference. For a video based on an image, use `GenerateVideo` and follow its current frame and reference options.

## Select the input and connection

- Identify the image the user means. Use the original attachment or the previous tool result’s `dc-media://` reference. Ask which image to use if the choice matters and is unclear. An authorized file path or URL also works when the selected service accepts it.
- Pass `provider` or `model` only when the user specifies that choice. Preserve both if given. Otherwise omit the corresponding fields so the client uses the saved image-generation preference or its automatic default. Do not copy the chat model or pick the first item in a list.
- Check the current tool declaration. If you need to check the catalog, use `InspectModels(action="list", serviceType="image_gen")`. Access, reference limits, masks, pricing and availability depend on the selected connection. The user needs access and quota under the service’s terms. Generation can incur a separate charge.
- If the tool or required capability is unavailable, explain the limitation before submitting. Do not switch models, discard references or use a raw HTTP request to bypass the selection.

## Submit the edit

Describe what to change and what to preserve in `prompt`. Pass a single source in `image` or an ordered list in `images`. For example, to change the background of an uploaded photo, replace the placeholder with the actual media reference.

```json
{
  "prompt": "Replace the background with a warm gray wall. Keep the subject, lighting and framing unchanged.",
  "image": "dc-media://<mediaId>"
}
```

Use `mask` for localized edits only if the active tool and model support it. Check the required source, format and dimensions. For same-size PNG masks, transparent pixels mark the editable area and opaque pixels protect the original. If the requested mask is unsupported, do not submit an unmasked edit.

## Deliver the result

Use the media reference and dimensions returned by the tool. Verify visible changes before claiming they match the request. If a reference cannot be read, ask for an accessible copy. If a request times out or its outcome is unknown, check the receipt and usage before any further submission. Do not automatically retry a potentially billable request.
