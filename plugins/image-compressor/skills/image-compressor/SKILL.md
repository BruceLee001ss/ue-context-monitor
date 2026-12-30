---
name: image-compressor
description: Compress local images into 1024px JPEG copies without touching the originals, avoid duplicate view_image reads, and keep image payloads small. Use when the user asks to shrink an image, before view_image on a local image in any project, or after a 413/payload-too-large error.
---

# 图片压缩

本插件独立于任何项目或引擎，只处理本地图片预算。不会上传图片，也不会修改原图。

## Tools

- `compress_image` — 把本地图片压成 1024px JPG 副本。传 `path`；需要时可传 `max_side`、`quality` 或 `output`。返回压缩后的绝对路径。
- `open_image_original` — 用系统默认看图应用打开原始图片，不把原图读入 Codex 上下文。只在用户明确要求看原图时使用。

## Working rules

- Before `view_image` on a local image, call `compress_image` with its path and call `view_image` on the returned output path. Do not call `view_image` on both the original and the compressed copy.
- The `PreToolUse` hook also compresses `view_image` inputs automatically and denies an identical image (same SHA-256) after its first read in the current context cycle. If the hook denies a duplicate, do not retry or work around it; use the image already in context, or tell the user to start a new conversation after compaction.
- The duplicate state resets after a compact.
- For an image the user attached to chat, do not call `view_image` again unless it is actually needed; the attachment is already in context.
- On `413` / payload too large, compress the local image first and, for a long conversation, also suggest starting a new conversation with a handoff summary.
- `open_image_original` opens only a local viewer window. It does not add the image to context.
