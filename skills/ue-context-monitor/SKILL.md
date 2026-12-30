---
name: ue-context-monitor
description: Monitor the Unreal Engine Codex context window, diagnose 413 / content_blocked / missing-tool-call failures, set the auto-compaction threshold, limit image context and digest large UE logs. Use when the user mentions UE context, auto-compaction, slow turns or MCP health; before reading local images or large UBT/Editor logs in a UE project.
---

# UE 续航

This plugin reads the local Codex session for the current Unreal Engine project. It is read-only except for an explicitly requested threshold setting and local image copies.
When calling any UE 续航 tool that accepts `project_path`, pass the project root (normally the current working directory, or the `.uproject` path). Do not rely on the fallback to the most recent Codex thread when multiple projects are open.

## Tools

- `ue_context_status` — check current context tokens, distance to the auto-compaction threshold, last compaction, tool calls, embedded-image size, and warnings. It returns a short text summary only (do not attach the large dashboard for an ordinary “看下 UE 上下文”).
- `ue_show_dashboard` — use only when the user explicitly asks for the dashboard/panel/监控面板. It opens the full UE 续航 MCP App in the right-side panel (fullscreen display mode). The app has a 「在右侧打开 / 回到对话」 mode button and a 「独立窗口」 button. Codex also exposes it as a thread entrypoint when supported.
- `ue_open_dashboard_window` — open the standalone local window (no address bar) when the user says “打开独立窗口 / 弹出面板 / 独立窗口”. This also works without the MCP App card.
- `ue_open_image` — open the original local image in the system image viewer when the user asks to see the original (after a compressed copy was shown). It opens a window only; do not use `view_image` again for the original.
- `ue_compress_image` — make a 1024px JPEG copy without touching the original; returns the new absolute path.
- `ue_digest_log` — digest a large UBT / Live Coding / UnrealEditor / crash log locally before reading it. Returns unique error/fatal groups with count, first/last line, timestamps, example, stack context and short tail — bounded by max_chars. It never returns the raw log.
- `ue_enginewire_budget` — only when the user explicitly asks to optimize/undo EngineWire context: check/apply/revert the project's `NativeMCPInstructions` budget text (never overwrites a custom value; reverting removes only UE 续航's line). 重启 UE 编辑器后生效。
- `ue_mcp_health` — test the local UE MCP endpoints (EngineWire on port 3000, built-in UE MCP on 8000).
- `ue_set_auto_compact_threshold` — use only when the user explicitly asks to change the threshold. Pass `project_path`. It writes that project's `.codex/config.toml`; new conversations pick it up.
- `ue_handoff_prompt` — obtain the prompt for a progress handoff summary.

## Image rules

Before any `view_image` of a local image in a UE task, call `ue_compress_image` with its path, then call `view_image` on the returned output path. Do not call `view_image` on the original as well.

The plugin's PreToolUse hook also compresses `view_image` inputs automatically and denies an identical image (same SHA-256) after its first read in the current context cycle. If the hook denies a duplicate, do not retry or work around it; use the image already in context, or tell the user to start a new conversation after compaction. After a compact, the duplicate state resets.

For a screenshot the user attached to chat, do not call `view_image` again unless it is actually needed; the attachment is already in context.

## Log rules

Before reading a UBT / Live Coding / UnrealEditor / crash log file, especially one that is large or came from a failed build, call `ue_digest_log` with its `path` first. Use the digest instead of reading the whole log. Only read a small line range around a specific digest group when the exact original wording is needed. Pass `include_warnings: true` when warnings matter, and raise `max_errors` for more groups. Do not dump the full raw log into context with `exec`, `Get-Content` or `cat`.

## Context hygiene

- Do not re-read files that are already in the conversation unless they changed or the user explicitly asks. Use `rg -n` to locate, then read a small line range.
- Trust the `ue_digest_log` digest. If exact wording is needed, read only the line window around the relevant group — never the whole raw log.
- Reuse facts already established in the conversation instead of re-deriving them. When context is high, recommend a handoff and a fresh conversation.
- If first-token latency is large, mention that high reasoning effort and large context both contribute; lower reasoning effort for routine iterations.

## EngineWire `unreal` gateway context budget

EngineWire 0.6 exposes one `unreal` gateway tool with `search`, `describe`, `execute` and `configure`. Keep its replies small:

- `search`: always pass `limit` 4–6 and `maxBytes` 4096 (defaults: 12 rows, up to 24,576 bytes). Use a 2–4 word verb+object query and add `domain` / `tool` / `effect` filters. If `hasMore` and no row fits, narrow the query instead of paging blindly.
- If a search row carries `signature` and `executeCall`, skip `describe`: fill params from the signature and send `executeCall`. Otherwise send its `nextCall` to `describe`; when browsing use `limit` 4–6 and use `param` to inspect one parameter.
- `control_actor.list`: use `params.summary=true` when counts suffice (~2.2 KB measured vs ~57 KB at limit 100); otherwise use `filter` / `className` / `tag` / `folder` / `near` and limit ≤ 20. Never page all actors at limit 100 unless the task truly needs every actor.
- `inspect.query_object` with `lookup: "list"` is the same full actor list (~60 KB at limit 100). Prefer actor-specific `metadata` / `bounding_box` / `export` with `actorName` / `objectPath`, or the actor summary.
- `manage_effect.get_niagara_info` is ~8 KB per call: reuse the earlier result instead of re-querying the same asset/emitter.
- Reuse earlier search results / capability IDs; do not repeat identical search, describe or execute calls. Read `warnings[]` and fix them.

## When status shows a warning

- `413` / payload too large — images or request body are too large. Use `ue_compress_image`; for a long session suggest a new conversation with a handoff summary.
- `content_blocked` — upstream content-safety block. Stop retrying the same request; suggest a new conversation without the old images.
- `fake_tool_call` — the model wrote `to=mcp…` in prose but made no real tool call. Suggest `/mcp reconnect`; if that fails, start a new conversation.
- `threshold_reached` / `threshold_close` — offer to generate a handoff summary and start a new conversation.
- `UE 工具连接 未连接` — remind the user that the UE editor and its Native MCP Server need to be running (EngineWire uses port 3000).

## Handoff summary

When the user asks for a handoff summary, produce a concise Chinese summary with: 当前目标 / 已完成 / 关键文件与路径 / 尚未完成 / 下一步 / 注意事项. Do not edit files just to make the summary. Use the actual paths and tool names from this conversation.
