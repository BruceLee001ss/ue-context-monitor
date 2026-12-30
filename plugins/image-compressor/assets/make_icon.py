"""Generate the image-compressor plugin icon (green photo + compress badge).

Run: python plugins/image-compressor/assets/make_icon.py
Outputs: icon.png (1024px) and logo.png (512px) beside this script.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
S = 2048  # supersampled working size


def _rounded_mask(box: tuple[int, int, int, int], radius: int) -> Image.Image:
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
    return mask


def _background() -> Image.Image:
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / (S - 1)
    t = np.clip(0.38 * xx + 0.62 * yy, 0, 1)
    c0 = np.array([104, 236, 156], dtype=np.float32)
    c1 = np.array([36, 198, 137], dtype=np.float32)
    c2 = np.array([11, 143, 124], dtype=np.float32)
    rgb = np.empty((S, S, 3), dtype=np.float32)
    lo, hi = t <= 0.55, t > 0.55
    rgb[lo] = c0 + (c1 - c0) * (t[lo, None] / 0.55)
    rgb[hi] = c1 + (c2 - c1) * ((t[hi, None] - 0.55) / 0.45)
    light = np.exp(-(((xx - 0.24) ** 2 + (yy - 0.14) ** 2) / 0.17))
    rgb += (255 - rgb) * (light[..., None] * 0.17)
    arr = np.dstack([np.uint8(np.clip(rgb, 0, 255)), np.zeros((S, S), dtype=np.uint8)])
    img = Image.fromarray(arr, "RGBA")
    img.putalpha(_rounded_mask((0, 0, S - 1, S - 1), round(S * 0.225)))
    draw = ImageDraw.Draw(img, "RGBA")
    inset = round(S * 0.006)
    draw.rounded_rectangle(
        (inset, inset, S - inset, S - inset),
        radius=round(S * 0.219),
        outline=(255, 255, 255, 50),
        width=round(S * 0.0045),
    )
    return img


def _photo_card(img: Image.Image) -> Image.Image:
    box = (330, 410, 1718, 1330)
    radius = 190
    # Soft shadow under the white photo frame.
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow, "RGBA").rounded_rectangle(
        (box[0], box[1] + 60, box[2], box[3] + 60), radius=radius, fill=(0, 45, 30, 95)
    )
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(55)))

    card = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card, "RGBA")
    draw.rounded_rectangle(box, radius=radius, fill=(255, 255, 255, 255))
    # A simple white photo card: golden sun behind layered green hills.
    draw.ellipse((1190, 600, 1440, 850), fill=(255, 206, 92, 255))
    draw.polygon(
        [(box[0], 1190), (760, 830), (1110, 1180), (1370, 940), (box[2], 1190), (box[2], box[3]), (box[0], box[3])],
        fill=(127, 222, 172, 255),
    )
    draw.polygon(
        [(box[0], 1285), (640, 1035), (900, 1260), (1205, 995), (box[2], 1265), (box[2], box[3]), (box[0], box[3])],
        fill=(36, 181, 126, 255),
    )
    card.putalpha(_rounded_mask(box, radius))
    return Image.alpha_composite(img, card)


def _badge(img: Image.Image) -> Image.Image:
    cx, cy, r = 1585, 1235, 250
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow, "RGBA").ellipse(
        (cx - r, cy - r + 50, cx + r, cy + r + 50), fill=(0, 42, 26, 100)
    )
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(45)))

    draw = ImageDraw.Draw(img, "RGBA")
    draw.ellipse((cx - r - 28, cy - r - 28, cx + r + 28, cy + r + 28), fill=(255, 255, 255, 255))
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(11, 115, 92, 255))
    # White downward arrow: a compact compression/download cue.
    draw.rounded_rectangle((cx - 58, cy - 140, cx + 58, cy + 10), radius=32, fill=(255, 255, 255, 255))
    draw.polygon([(cx - 158, cy - 20), (cx + 158, cy - 20), (cx, cy + 168)], fill=(255, 255, 255, 255))
    return img


def main() -> None:
    img = _badge(_photo_card(_background()))
    icon = img.resize((1024, 1024), Image.Resampling.LANCZOS)
    logo = img.resize((512, 512), Image.Resampling.LANCZOS)
    icon.save(HERE / "icon.png", optimize=True)
    logo.save(HERE / "logo.png", optimize=True)
    print(f"wrote {HERE / 'icon.png'} and {HERE / 'logo.png'}")


if __name__ == "__main__":
    main()
