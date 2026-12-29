"""Bake a square avatar or illustration into assets/portrait.png using 8x8 Bayer ordered dithering.

Pure Python (Pillow + NumPy): clips near-white highlights cleanly so the backdrop
stays pure white with zero stray dots, applies a subtle contrast curve, quantizes
to a crisp palette with 2x2 pixel cells (144x144 grid at 288x288), and saves an
optimized PNG.

Usage: python -X utf8 scripts/bake_portrait.py <input-image-path>
"""

import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SIZE = 288
CELL = 2
GRID = SIZE // CELL
WHITE_POINT = 236
STEPS = 5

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


def bake(src: Path, dest: Path, white_point: int = WHITE_POINT, steps: int = STEPS) -> None:
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
        # Composite onto solid white in case source has transparency
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im).convert("RGB")
        # Tight bust crop so the portrait fills the 288x288 tile with editorial weight
        w, h = im.size
        side = int(min(w, h) * 0.78)
        left = (w - side) // 2
        top = int((h - side) * 0.22)
        im = im.crop((left, top, left + side, top + side))
        im = im.resize((GRID, GRID), Image.Resampling.LANCZOS)

    arr = np.asarray(im, dtype=np.float32)
    # Clip highlights to pure white so backdrops stay spotless
    arr = np.clip(arr * (255.0 / white_point), 0.0, 255.0)
    # Subtle dark-point lift? Keep deep blacks crisp while preserving midtones
    norm = arr / 255.0

    thr = np.tile(BAYER8, (GRID // 8 + 1, GRID // 8 + 1))[:GRID, :GRID, None]
    spread = 0.85 / steps
    quant = np.clip(np.round((norm + thr * spread) * (steps - 1)), 0, steps - 1) / (steps - 1)
    # Force originally near-white pixels pure white
    near_white = (norm.min(axis=2) > 0.96)
    quant[near_white] = 1.0

    out = Image.fromarray((quant * 255.0).round().astype(np.uint8), "RGB")
    out = out.resize((SIZE, SIZE), Image.Resampling.NEAREST)

    # Save smallest lossless PNG (RGB vs adaptive palette)
    candidates = []
    for candidate in (out, out.convert("P", palette=Image.Palette.ADAPTIVE, colors=128)):
        buf = io.BytesIO()
        candidate.save(buf, "PNG", optimize=True)
        candidates.append(buf.getvalue())
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(min(candidates, key=len))
    print(f"Baked {dest} ({dest.stat().st_size // 1024} KB, {SIZE}x{SIZE}, {CELL}px cells)")


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -X utf8 scripts/bake_portrait.py <input-image> [output-path]")
    src = Path(sys.argv[1])
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "assets" / "portrait.png"
    bake(src, dest)


if __name__ == "__main__":
    main()
