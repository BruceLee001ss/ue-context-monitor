#!/usr/bin/env python3
"""Standalone MCP server for the image-compressor Codex plugin."""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import image_core as ic  # noqa: E402


def _manifest_version() -> str:
    try:
        manifest = HERE.parent / ".codex-plugin" / "plugin.json"
        return str(json.loads(manifest.read_text(encoding="utf-8")).get("version") or "0.0.0")
    except Exception:
        return "0.0.0"


SERVER_NAME = "image-compressor"
SERVER_VERSION = _manifest_version()

_TOOL_NOT_FOUND = -32601
_INVALID_PARAMS = -32602


def _log_error(message: str) -> None:
    try:
        print(f"image-compressor: {message}", file=sys.stderr)
    except Exception:
        pass


def _text_content(text: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": text}]


def _ok_result(structured: dict[str, Any], text: str) -> dict[str, Any]:
    return {"content": _text_content(text), "structuredContent": structured}


def _tool_error(message: str) -> dict[str, Any]:
    return {"isError": True, "content": _text_content(message)}


def tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "name": "compress_image",
            "title": "压缩图片",
            "description": "把本地图片压成 1024px 的 JPG 副本（原图不动）。给 Codex 看大图/参考图之前先调用；返回压缩后的 path，之后 view_image 用该 path。也支持 image_base64 + filename。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "本地图片路径（与 image_base64 二选一）"},
                    "image_base64": {"type": "string", "description": "图片 base64（与 path 二选一）"},
                    "filename": {"type": "string", "description": "配合 image_base64 的原始文件名"},
                    "max_side": {"type": "integer", "default": 1024, "minimum": 128, "maximum": 4096},
                    "quality": {"type": "integer", "default": 80, "minimum": 20, "maximum": 95},
                    "output": {"type": "string", "description": "可选输出路径；不传则用原目录的 <name>_small.jpg 或图片缓存目录"},
                },
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        },
        {
            "name": "open_image_original",
            "title": "查看原图",
            "description": "用系统默认看图应用打开本机原始图片，不把原图读入 Codex 上下文。只在用户明确要求打开本机原图时使用。",
            "inputSchema": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "本地图片路径（例如压缩前的原图）"}},
                "required": ["path"],
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": False, "openWorldHint": False},
        },
    ]


def server_instructions() -> str:
    return (
        "图片压缩: before view_image on a local image, call compress_image with its path and use the returned "
        "output path. Do not call view_image on both the original and the compressed copy. The PreToolUse hook "
        "also compresses view_image inputs automatically and blocks an identical image after its first read in "
        "the current context cycle. Use open_image_original only to show the user the original without adding "
        "it to model context."
    )


def handle_tool(name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if name == "compress_image":
            max_side = int(args.get("max_side") or 1024)
            quality = int(args.get("quality") or 80)
            if args.get("image_base64"):
                res = ic.compress_image_base64(
                    str(args["image_base64"]), args.get("filename"), max_side, quality, args.get("output")
                )
            elif args.get("path"):
                res = ic.compress_image_path(str(args["path"]), max_side, quality, args.get("output"))
            else:
                return _tool_error("请提供 path 或 image_base64。")
            text = res["message"]
            if res.get("noSaving"):
                text += "\n（压缩副本没有变小；仍可让 Codex 查看该文件 / 也可保留原图。）"
            text += f"\n压缩后路径（给 view_image 用）：{res['output']['path']}"
            text += f"\n原图路径（用户要看细节时用 open_image_original 打开，不要再用 view_image 重读）：{res['input']['path']}"
            return _ok_result(res, text)
        if name == "open_image_original":
            res = ic.open_local_image(str(args.get("path") or ""))
            return _ok_result(res, f"已用系统看图打开：{res['path']}（原图未读入 Codex 上下文）")
        return _tool_error(f"未知工具：{name}")
    except Exception as exc:
        _log_error(traceback.format_exc())
        return _tool_error(f"工具 {name} 执行失败：{exc}")


def make_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def make_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    req_id = message.get("id")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}
    if method is None or req_id is None:
        return None
    try:
        if method == "initialize":
            client_proto = params.get("protocolVersion") or "2025-06-18"
            supported = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "2026-01-26"}
            proto = client_proto if client_proto in supported else "2025-06-18"
            return make_response(
                req_id,
                {
                    "protocolVersion": proto,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                    "instructions": server_instructions(),
                },
            )
        if method == "tools/list":
            return make_response(req_id, {"tools": tool_definitions()})
        if method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str):
                return make_error(req_id, _INVALID_PARAMS, "tools/call 需要 name")
            return make_response(req_id, handle_tool(name, params.get("arguments")))
        if method == "ping":
            return make_response(req_id, {})
        if method == "resources/list":
            return make_response(req_id, {"resources": []})
        if method == "resources/templates/list":
            return make_response(req_id, {"resourceTemplates": []})
        if method == "prompts/list":
            return make_response(req_id, {"prompts": []})
        return make_error(req_id, _TOOL_NOT_FOUND, f"未知方法：{method}")
    except Exception as exc:
        _log_error(traceback.format_exc())
        return make_error(req_id, -32603, f"server error: {exc}")


def serve() -> int:
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8", errors="replace").strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except Exception:
            continue
        if not isinstance(message, dict):
            continue
        response = handle_message(message)
        if response is not None:
            try:
                sys.stdout.buffer.write(json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n")
                sys.stdout.buffer.flush()
            except BrokenPipeError:
                break
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())
