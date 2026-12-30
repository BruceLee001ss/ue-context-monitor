"""Build the UE 续航 app icon (blue squircle + UE mark + mint charge ring).

Run:  python assets/make_icon.py
Outputs: assets/icon.png, assets/logo.png, assets/icon-128.png,
         assets/icon-256.png, assets/icon-favicon.png (small-size favicon),
         assets/icon.ico (DPI-aware small frames)
The source is deterministic vector-ish drawing with Pillow + numpy; no network.
"""

from __future__ import annotations

import base64
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
S = 2048  # supersampled working size
FINAL = 1024


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _base() -> Image.Image:
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / (S - 1)
    t = np.clip(0.38 * xx + 0.62 * yy, 0, 1)
    c0 = np.array([72, 168, 255], dtype=np.float32)   # Apple blue, top-left
    c1 = np.array([0, 122, 255], dtype=np.float32)
    c2 = np.array([0, 70, 198], dtype=np.float32)
    rgb = np.empty((S, S, 3), dtype=np.float32)
    lo, hi = t <= 0.55, t > 0.55
    rgb[lo] = c0 + (c1 - c0) * (t[lo, None] / 0.55)
    rgb[hi] = c1 + (c2 - c1) * ((t[hi, None] - 0.55) / 0.45)

    # Soft top-left light and a little depth at the bottom.
    light = np.exp(-(((xx - 0.24) ** 2 + (yy - 0.14) ** 2) / 0.16))
    rgb += (255 - rgb) * (light[..., None] * 0.14)
    rgb *= (1.0 - 0.06 * yy[..., None])

    arr = np.dstack([np.uint8(np.clip(rgb, 0, 255)), np.zeros((S, S), dtype=np.uint8)])
    img = Image.fromarray(arr, "RGBA")
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=round(S * 0.225), fill=255)
    img.putalpha(mask)

    # Fine inner edge, like the bevel on a system app icon.
    d = ImageDraw.Draw(img, "RGBA")
    inset = round(S * 0.006)
    d.rounded_rectangle((inset, inset, S - inset, S - inset), radius=round(S * 0.219),
                        outline=(255, 255, 255, 44), width=round(S * 0.0045))
    return img


def _charge_ring(img: Image.Image) -> Image.Image:
    cx = cy = S / 2
    r = S * 0.345
    w = round(S * 0.071)
    bbox = (round(cx - r), round(cy - r), round(cx + r), round(cy + r))
    lay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay, "RGBA")
    # Faint full track.
    d.ellipse(bbox, outline=(255, 255, 255, 45), width=w)
    # A soft shadow under the ring.
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((bbox[0], bbox[1] + round(S * .012), bbox[2], bbox[3] + round(S * .012)),
                               outline=(0, 30, 90, 58), width=w)
    lay = Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(round(S * .014))), lay)
    d = ImageDraw.Draw(lay, "RGBA")

    # Progress arc: starts at 12 o'clock, sweeps 78% clockwise, white -> mint.
    start = -90.0
    end = start + 360.0 * 0.78
    steps = 72
    for i in range(steps):
        a0 = start + (end - start) * i / steps - 0.15
        a1 = start + (end - start) * (i + 1) / steps + 0.15
        k = i / (steps - 1)
        col = _mix((255, 255, 255), (145, 255, 191), k)
        d.arc(bbox, a0, a1, fill=col + (255,), width=w)
    for ang in (start, end):
        px = cx + math.cos(math.radians(ang)) * r
        py = cy + math.sin(math.radians(ang)) * r
        rr = w / 2
        k = 0 if ang == start else 1
        col = _mix((255, 255, 255), (145, 255, 191), k)
        d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=col + (255,))

    return Image.alpha_composite(img, lay)


def _wordmark(img: Image.Image) -> Image.Image:
    lay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    font = ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", round(S * 0.265))
    # Optical centering: measure the actual glyph box, not the line box.
    probe = ImageDraw.Draw(lay)
    box = probe.textbbox((0, 0), "UE", font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    x = (S - tw) / 2 - box[0]
    y = (S - th) / 2 - box[1] - S * 0.012
    # Soft ink shadow then clean white text.
    probe.text((x, y + S * 0.008), "UE", font=font, fill=(0, 34, 100, 100))
    probe.text((x, y), "UE", font=font, fill=(255, 255, 255, 255))
    return Image.alpha_composite(img, lay)


def _small_icon(base: Image.Image, size: int, ring: bool | None = None) -> Image.Image:
    """Purpose-drawn small frames: fewer details, thicker ring, larger UE.

    Downscaling the 1024px artwork to taskbar sizes makes the thin ring and
    semibold wordmark mushy. 16–24px therefore drop the ring entirely; 28–60px
    use a thicker 280° charge arc and a bold UE without shadows/inner bevel.
    """
    if ring is None:
        ring = size >= 28
    t = size * 4
    im = base.resize((t, t), Image.Resampling.LANCZOS).convert("RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    if ring:
        cx = cy = t / 2
        r = t * 0.326
        w = max(2, round(t * 0.082))
        box = (cx - r, cy - r, cx + r, cy + r)
        steps = 24
        a0, a1 = -90.0, 190.0
        for i in range(steps):
            col = _mix((255, 255, 255), (145, 255, 191), i / (steps - 1))
            d.arc(box, a0 + (a1 - a0) * i / steps - 0.25,
                  a0 + (a1 - a0) * (i + 1) / steps + 0.25, fill=col + (255,), width=w)
    font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", round(t * (0.30 if ring else 0.42)))
    box = d.textbbox((0, 0), "UE", font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    x = (t - tw) / 2 - box[0]
    y = (t - th) / 2 - box[1] - (t * 0.012 if ring else 0)
    d.text((x, y), "UE", font=font, fill=(255, 255, 255, 255))
    return im.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    base = _base()
    img = _wordmark(_charge_ring(base))
    out = img.resize((FINAL, FINAL), Image.Resampling.LANCZOS)
    out.save(ROOT / "icon.png")
    out.resize((512, 512), Image.Resampling.LANCZOS).save(ROOT / "logo.png")
    icon_128 = out.resize((128, 128), Image.Resampling.LANCZOS)
    icon_128.save(ROOT / "icon-128.png")
    icon_256 = out.resize((256, 256), Image.Resampling.LANCZOS)
    icon_256.save(ROOT / "icon-256.png")
    # Browser favicon (and Edge app-window taskbar icon) is displayed at
    # ~36px on a 150% taskbar. At that size even the ring + UE small design is
    # busy, so the favicon is the bare bold UE mark on the blue squircle.
    favicon = _small_icon(base, 64, ring=False)
    favicon.save(ROOT / "icon-favicon.png")
    # Extra in-between sizes cover 125%/150%/175% taskbars; <=60 use the
    # purpose-drawn small design so Windows does not have to blurry-downscale
    # the detailed 256px frame.
    ico_sizes = [16, 20, 24, 28, 30, 32, 36, 40, 42, 44, 48, 52, 56, 60, 64, 72, 80, 96, 112, 128, 160, 192, 256]
    frames = {s: (_small_icon(base, s) if s < 64 else out.resize((s, s), Image.Resampling.LANCZOS)) for s in ico_sizes}
    icon_256.save(ROOT / "icon.ico", format="ICO", sizes=[(s, s) for s in ico_sizes],
                  append_images=[frames[s] for s in ico_sizes if s != 256])
    # Keep the dashboard header/favicon in sync (MCP App needs a data URI).
    fav_b64 = base64.b64encode((ROOT / "icon-favicon.png").read_bytes()).decode()
    big_b64 = base64.b64encode((ROOT / "icon-256.png").read_bytes()).decode()
    html_path = ROOT.parent / "server" / "dashboard.html"
    html = html_path.read_text(encoding="utf-8")
    html = re.sub(r'(<link rel="icon"[^>]+href="data:image/png;base64,)[^"]+', lambda m: m.group(1) + fav_b64, html)
    html = re.sub(r'(<link rel="icon"[^>]*sizes=")[^"]+', lambda m: m.group(1) + "64x64", html, count=1)
    html = re.sub(r'(id="appIcon"[^>]+src="data:image/png;base64,)[^"]+', lambda m: m.group(1) + big_b64, html)
    html_path.write_text(html, encoding="utf-8")
    print("wrote", ROOT / "icon.png", ROOT / "logo.png", ROOT / "icon.ico")


if __name__ == "__main__":
    main()
