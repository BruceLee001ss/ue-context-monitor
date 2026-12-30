#!/usr/bin/env python3
"""Image compression and hook-ledger helpers.

Shared by the native app, the UE 续航 legacy dashboard, and the standalone
image-compressor Codex plugin. The data directory name keeps the historical
``ue-context-monitor`` path so the UE dashboard can still read image hook
statistics and existing caches.

The copy at ``plugins/image-compressor/server/image_core.py`` must match this
file; the plugin test suite enforces that, since Codex installs each plugin
from its own self-contained directory.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageOps
except Exception:  # Pillow is required for compression; status still works without it.
    Image = None  # type: ignore
    ImageOps = None  # type: ignore


DATA_HOME = Path(os.environ.get("UE_CONTEXT_MONITOR_DATA") or (Path.home() / ".codex" / "ue-context-monitor"))
MAX_IMAGE_SIDE = 1024
DEFAULT_JPEG_QUALITY = 80
SUPPORTED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def clean_path(path: os.PathLike[str] | str) -> str:
    s = str(path).strip().strip('"')
    if s.startswith("\\\\?\\"):
        s = s[4:]
    return os.path.normpath(os.path.expandvars(os.path.expanduser(s)))


def _fmt_bytes(n: int | float | None) -> str:
    if n is None:
        return "—"
    n = float(n)
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.2f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{int(n)} B"


# ---------------------------------------------------------------------------
# image compression


def _open_image_bytes(data: bytes):
    if Image is None:
        raise RuntimeError("Pillow 未安装")
    return Image.open(io.BytesIO(data))


def _to_rgb(im):
    # Preserve orientation, composite transparency onto white before JPEG.
    if ImageOps is not None:
        try:
            im = ImageOps.exif_transpose(im)
        except Exception:
            pass
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        bg.alpha_composite(rgba)
        return bg.convert("RGB")
    if im.mode != "RGB":
        return im.convert("RGB")
    return im


def compress_image_bytes(data: bytes, output: Path, max_side: int = MAX_IMAGE_SIDE, quality: int = DEFAULT_JPEG_QUALITY) -> dict[str, Any]:
    if Image is None:
        raise RuntimeError("Pillow 未安装；请先 pip install pillow")
    output.parent.mkdir(parents=True, exist_ok=True)
    im = _open_image_bytes(data)
    with im:
        src_w, src_h = im.size
        rgb = _to_rgb(im)
        w, h = rgb.size
        if max(w, h) > max_side:
            ratio = max_side / float(max(w, h))
            new_size = (max(1, round(w * ratio)), max(1, round(h * ratio)))
            rgb = rgb.resize(new_size, Image.Resampling.LANCZOS)
        tmp = output.with_name(output.name + f".{os.getpid()}.tmp")
        try:
            rgb.save(tmp, "JPEG", quality=quality, optimize=True, progressive=True)
            os.replace(tmp, output)
        finally:
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass
        return {"width": rgb.width, "height": rgb.height, "sourceWidth": src_w, "sourceHeight": src_h, "outputPath": str(output)}


def compress_image_path(path: str, max_side: int = 1024, quality: int = 80, output: str | None = None) -> dict[str, Any]:
    src = Path(clean_path(path))
    if not src.is_file():
        raise FileNotFoundError(f"图片不存在：{path}")
    before = src.stat().st_size
    out = Path(clean_path(output)) if output else src.with_name(src.stem + "_small.jpg")
    if out.resolve() == src.resolve():
        raise ValueError("输出路径不能和原图相同（原图永远不会被覆盖）")
    data = src.read_bytes()
    meta = compress_image_bytes(data, out, max_side=max_side, quality=quality)
    after = out.stat().st_size
    percent = round((1 - after / before) * 100, 1) if before else 0
    return {
        "ok": True,
        "input": {"path": str(src), "bytes": before},
        "output": {"path": str(out), "bytes": after, "width": meta["width"], "height": meta["height"]},
        "maxSide": max_side,
        "quality": quality,
        "savedBytes": before - after,
        "savedPercent": percent,
        "noSaving": after >= before,
        "message": f"{src.name} → {out.name}：{_fmt_bytes(before)} → {_fmt_bytes(after)}（{'+' if percent < 0 else '−'}{abs(percent):.1f}%）",
        "originalUntouched": True,
    }


def compress_image_base64(data_b64: str, filename: str | None = None, max_side: int = 1024, quality: int = 80, output: str | None = None) -> dict[str, Any]:
    payload = data_b64.strip()
    if payload.startswith("data:"):
        comma = payload.find(",")
        if comma >= 0:
            payload = payload[comma + 1 :]
    try:
        raw = base64.b64decode(payload, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("image_base64 不是有效的 base64") from exc
    before = len(raw)
    src_name = os.path.basename((filename or "image.png").replace("\\", "/")) or "image.png"
    stem = Path(src_name).stem
    if output:
        out = Path(clean_path(output))
    else:
        hashpart = hashlib.sha256(raw).hexdigest()[:8]
        out = DATA_HOME / "images" / f"{stem}_small_{hashpart}.jpg"
    meta = compress_image_bytes(raw, out, max_side=max_side, quality=quality)
    after = out.stat().st_size
    percent = round((1 - after / before) * 100, 1) if before else 0
    return {
        "ok": True,
        "input": {"path": src_name, "bytes": before},
        "output": {"path": str(out), "bytes": after, "width": meta["width"], "height": meta["height"]},
        "maxSide": max_side,
        "quality": quality,
        "savedBytes": before - after,
        "savedPercent": percent,
        "noSaving": after >= before,
        "message": f"{src_name} → {out.name}：{_fmt_bytes(before)} → {_fmt_bytes(after)}（{'+' if percent < 0 else '−'}{abs(percent):.1f}%）",
        "originalUntouched": True,
    }


# ---------------------------------------------------------------------------
# Hook state (shared with the PreToolUse hook)


def hook_state_path(session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", session_id or "unknown")[:120]
    return DATA_HOME / "hooks" / f"{safe}.json"


def load_hook_state(session_id: str) -> dict[str, Any]:
    p = hook_state_path(session_id)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("images", {})
            data.setdefault("blocked", 0)
            data.setdefault("compressed", 0)
            return data
    except Exception:
        pass
    return {"images": {}, "blocked": 0, "compressed": 0}


def save_hook_state(session_id: str, state: dict[str, Any]) -> None:
    p = hook_state_path(session_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)


# ---------------------------------------------------------------------------
# Open the original image in the system viewer


def open_local_image(path: str) -> dict[str, Any]:
    src = Path(clean_path(path))
    if not src.is_file():
        raise FileNotFoundError(f"图片不存在：{path}")
    if src.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"):
        raise ValueError("只能打开图片文件")
    if os.name == "nt":
        os.startfile(str(src))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(src)])
    else:
        subprocess.Popen(["xdg-open", str(src)])
    return {"ok": True, "path": str(src)}
