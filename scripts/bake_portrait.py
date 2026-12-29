"""Bake assets/avatar.png into assets/portrait.png with crisp 8x8 Bayer ordered dithering.

Usage: python -X utf8 scripts/bake_portrait.py [input-image] [output-path]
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
STEPS = 5
SHARPNESS = 2.0
SPREAD = 0.72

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


def bake(src: Path, dest: Path) -> None:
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

    arr = np.asarray(im, dtype=np.float32) / 255.0
    # Slight deep-shadow anchor keeps the dark eyes & mouth clean without speckle noise
    dark = arr.max(axis=2, keepdims=True) < 0.14
    thr = np.tile(BAYER8, (GRID // 8 + 1, GRID // 8 + 1))[:GRID, :GRID, None]
    quant = np.clip(np.round((arr + thr * (SPREAD / STEPS)) * (STEPS - 1)), 0, STEPS - 1) / (STEPS - 1)
    quant = np.where(dark, np.round(arr * (STEPS - 1)) / (STEPS - 1), quant)

    out = Image.fromarray((quant * 255.0).round().astype(np.uint8), "RGB")
    out = out.resize((SIZE, SIZE), Image.Resampling.NEAREST)

    candidates = []
    for candidate in (out, out.convert("P", palette=Image.Palette.ADAPTIVE, colors=128)):
        buf = io.BytesIO()
        candidate.save(buf, "PNG", optimize=True)
        candidates.append(buf.getvalue())
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(min(candidates, key=len))
    print(f"Baked {dest} ({dest.stat().st_size // 1024} KB, {SIZE}x{SIZE}, {CELL}px cells)")


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets" / "avatar.png"
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "assets" / "portrait.png"
    bake(src, dest)


if __name__ == "__main__":
    main()
