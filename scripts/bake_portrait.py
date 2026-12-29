"""Bake assets/avatar.png into accent-matched duotone 8x8 Bayer dithered portraits.

Produces both assets/portrait-dark.png (orchid/lavender ramp matching dark theme)
and assets/portrait-light.png (plum/ink ramp matching light theme).

Usage: python -X utf8 scripts/bake_portrait.py [input-image]
"""

import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SIZE = 288
CELL = 2
GRID = SIZE // CELL
SHARPNESS = 2.0

BAYER8 = (
    np.array([
        [0, 32, 8, 40, 2, 34, 10, 42],
        [48, 16, 56, 24, 50, 18, 58, 26],
        [12, 44, 4, 36, 14, 46, 6, 38],
        [60, 28, 52, 20, 62, 30, 54, 22],
        [3, 35, 11, 43, 1, 33, 9, 41],
        [51, 19, 59, 27, 49, 17, 57, 25],
        [15, 47, 7, 39, 13, 45, 5, 37],
        [63, 31, 55, 23, 61, 29, 53, 21],
    ], dtype=np.float32) / 64.0
    - 0.5
)

# 5-stop ordered-dither ramps matched directly to mstlvc.us.ci / README themes
RAMPS = {
    "dark":  ["#0F081A", "#3D1858", "#8A3BB0", "#D687EB", "#FAF4FC"],
    "light": ["#1C1120", "#542268", "#843899", "#C589D6", "#F7F1FA"],
}


def hex_rgb(c: str) -> np.ndarray:
    return np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.uint8)


def bake_theme(src: Path, dest: Path, ramp_hex: list[str]) -> None:
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
        bg = Image.new("RGBA", im.size, (0, 0, 0, 255))
        im = Image.alpha_composite(bg, im).convert("RGB")
        w, h = im.size
        im = im.crop((int(w * 0.02), int(h * 0.02), int(w * 0.94), int(h * 0.98)))
        side = min(im.size)
        im = im.crop((0, 0, side, side))
        im = im.resize((GRID, GRID), Image.Resampling.LANCZOS)
        im = ImageEnhance.Sharpness(im).enhance(SHARPNESS)

    rgb = np.asarray(im, dtype=np.float32) / 255.0
    # Weighted luminance separates bright lime skin, mid cobalt hair, deep indigo sky, and black eyes cleanly
    lum = rgb[..., 0] * 0.36 + rgb[..., 1] * 0.46 + rgb[..., 2] * 0.18
    # Stretch contrast slightly (5th..98th percentile) so midtones & eye glints pop
    lo, hi = np.percentile(lum, 2), np.percentile(lum, 98)
    lum = np.clip((lum - lo) / max(hi - lo, 1e-4), 0.0, 1.0)
    # Mild curve to keep sky darker than the face and hair
    lum = np.power(lum, 1.08)

    n = len(ramp_hex)
    thr = np.tile(BAYER8, (GRID // 8 + 1, GRID // 8 + 1))[:GRID, :GRID]
    # Clean solid black eyes/mouth without speckle dots
    idx = np.clip(np.round((lum + thr * (0.78 / n)) * (n - 1)), 0, n - 1).astype(np.int32)
    idx = np.where(lum < 0.09, 0, idx)

    palette = np.stack([hex_rgb(c) for c in ramp_hex], axis=0)
    out_arr = palette[idx]
    out = Image.fromarray(out_arr, "RGB").resize((SIZE, SIZE), Image.Resampling.NEAREST)
    out = out.convert("P", palette=Image.Palette.ADAPTIVE, colors=len(ramp_hex))
    buf = io.BytesIO()
    out.save(buf, "PNG", optimize=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(buf.getvalue())
    print(f"Baked {dest.name}: {dest.stat().st_size // 1024} KB ({SIZE}x{SIZE}, {n}-stop duotone)")


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets" / "avatar.png"
    for theme, ramp in RAMPS.items():
        bake_theme(src, ROOT / "assets" / f"portrait-{theme}.png", ramp)


if __name__ == "__main__":
    main()
