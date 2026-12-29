"""Build the mstlvc GitHub profile README panels as dark/light adaptive SVGs.

Structure:
  1. intro-{dark,light}.svg        (880x264) - dithered portrait + animated dither-gradient wordmark
  2. portrait-foot-{dark,light}.svg (330x56) - bottom strip of portrait
  3. link-{site,proto,x}-{dark,light}.svg (183.33x56) - clickable notched link buttons
  4. belgrade-{dark,light}.svg     (880x232) - animated pixel Belgrade skyline over the Sava river

Palette and identity come straight from https://mstlvc.us.ci (orchid lavender
#D687EB on dark, deep plum #843899 on light). Fonts (Geist Mono, Geist Pixel)
are SIL OFL and subset-embedded as base64 woff2 so GitHub renders them identically.

Usage: python -X utf8 scripts/build_profile.py
"""

import base64
import hashlib
import io
import random
import re
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.transformPen import TransformPen
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = ROOT / "fonts"

W = 880

GLOBE = (
    '<g fill="none" stroke-width="1.75" stroke-linecap="round">'
    '<circle cx="12" cy="12" r="10"/>'
    '<path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/>'
    '<path d="M2 12h20"/></g>'
)
X_ICON = (
    "M14.234 10.162 22.977 0h-2.072l-7.591 8.824L7.251 0H.258l9.168 "
    "13.343L.258 24H2.33l8.016-9.318L16.749 24h6.993zm-2.837 "
    "3.299-.929-1.329L3.076 1.56h3.182l5.965 8.532.929 1.329 7.754 11.09h-3.182z"
)

THEMES = {
    "dark": {
        "TEXT": "#F1E7F4",
        "SECOND": "#A292AA",
        "MUTED": "#6A5A74",
        "ACCENT": "#D687EB",
        "RULE": ".28",
        "CHIP": ".12",
        "BADGE": "#22E09A",
        "WM": ["#5A2575", "#C76CE3", "#FAF4FC"],
    },
    "light": {
        "TEXT": "#1C1120",
        "SECOND": "#4F3F56",
        "MUTED": "#7E6F85",
        "ACCENT": "#843899",
        "RULE": ".45",
        "CHIP": ".12",
        "BADGE": "#0E9F6E",
        "WM": ["#DCAEE8", "#843899", "#1C1120"],
    },
}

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
    ], dtype=float) / 64.0
    + 1.0 / 128.0
)


# ---------------------------------------------------------------- fonts & svg

def subset(font: TTFont, text: str) -> str:
    options = Options()
    options.flavor = "woff2"
    options.layout_features = []
    subsetter = Subsetter(options)
    subsetter.populate(text=text + " ")
    subsetter.subset(font)
    font.flavor = "woff2"
    buf = io.BytesIO()
    font.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


def font_faces(text: str, pixel_text: str = "") -> str:
    rules = []
    for weight, name in ((400, "GeistMono-Regular.ttf"), (500, "GeistMono-Medium.ttf")):
        data = subset(TTFont(FONTS / name), text)
        rules.append(
            f"@font-face{{font-family:GM;font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{data}) format('woff2')}}"
        )
    if pixel_text:
        pixel = instantiateVariableFont(TTFont(FONTS / "GeistPixel.ttf"), {"ELSH": 1})
        data = subset(pixel, pixel_text)
        rules.append(
            f"@font-face{{font-family:GP;"
            f"src:url(data:font/woff2;base64,{data}) format('woff2')}}"
        )
    return "".join(rules)


def css(th: dict, text: str, extra: str = "", pixel_text: str = "") -> str:
    return (
        font_faces(text, pixel_text)
        + f"text{{font-family:GM,'Geist Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;"
        f"fill:{th['SECOND']};white-space:pre}}"
        f".p{{fill:{th['TEXT']}}}.m{{fill:{th['MUTED']}}}.a{{fill:{th['ACCENT']}}}.w{{font-weight:500}}"
        + (".px{font-family:GP,'Geist Pixel','Geist Mono',monospace}" if pixel_text else "")
        + "image{image-rendering:pixelated}"
        + extra
    )


def svg(
    width: float,
    height: float,
    title: str,
    body: list[str],
    style: str,
    viewbox: tuple[float, float, float, float] | None = None,
) -> str:
    vb = viewbox or (0, 0, width, height)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width:g}" height="{height:g}" '
        f'viewBox="{vb[0]:g} {vb[1]:g} {vb[2]:g} {vb[3]:g}" role="img">'
        f"<title>{escape(title)}</title><style>{style}</style>{''.join(body)}</svg>\n"
    )


class Text:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def __call__(
        self,
        x: float,
        y: float,
        content: str,
        size: int = 14,
        cls: str = "",
        anchor: str = "start",
    ) -> str:
        self.seen.append(content)
        c = f' class="{cls}"' if cls else ""
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        return (
            f'<text x="{x:g}" y="{y:g}" font-size="{size}"{c}{a} xml:space="preserve">'
            f"{escape(content)}</text>"
        )

    @property
    def all(self) -> str:
        return "".join(self.seen)


def rect(x: float, y: float, w: float, h: float, fill: str = "none") -> str:
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}"/>'


def notch(x: float, y: float, w: float, h: float, n: float) -> str:
    return (
        f"M{x + n:g} {y:g}H{x + w - n:g}V{y + n:g}H{x + w:g}V{y + h - n:g}"
        f"H{x + w - n:g}V{y + h:g}H{x + n:g}V{y + h - n:g}H{x:g}V{y + n:g}H{x + n:g}Z"
    )


def clip(clip_id: str, x: float, y: float, w: float, h: float, n: float = 4) -> str:
    return f'<clipPath id="{clip_id}"><path d="{notch(x, y, w, h, n)}"/></clipPath>'


def image(x: float, y: float, w: float, h: float, data: str, mime: str, cls: str = "") -> str:
    uri = f"data:{mime};base64,{data}"
    c = f' class="{cls}"' if cls else ""
    return (
        f'<image x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" '
        f'preserveAspectRatio="xMidYMid slice" href="{uri}" xlink:href="{uri}"{c}/>'
    )


# ---------------------------------------------------------------- intro & links

def dither_gradient(w: int, h: int, box_h: int, colors: list[str], cell: int = 2) -> str:
    gw, gh = w // cell, h // cell
    v = np.linspace(0, h / box_h, gh)[:, None]
    tone = np.clip(1.0 - (v - 0.52) / 0.48 * 0.72, 0.0, 1.0)
    thr = np.tile(BAYER8, (gh // 8 + 1, gw // 8 + 1))[:gh, :gw]
    idx = np.clip(np.floor(tone * 3.0 + thr), 0, 3).astype(np.uint8)
    img = Image.fromarray(idx, "P")
    flat: list[int] = []
    for c in ["#000000"] + colors:
        flat += [int(c[i:i + 2], 16) for i in (1, 3, 5)]
    img.putpalette(flat)
    img = img.resize((gw * cell, gh * cell), Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True, transparency=0)
    return base64.b64encode(buf.getvalue()).decode()


def wordmark_box(text: str) -> tuple[tuple[float, float, float, float], int]:
    font = instantiateVariableFont(TTFont(FONTS / "GeistPixel.ttf"), {"ELSH": 1})
    cmap, hmtx, gs = font.getBestCmap(), font["hmtx"], font.getGlyphSet()
    pen = BoundsPen(gs)
    pos = 0.0
    for c in text:
        gs[cmap[ord(c)]].draw(TransformPen(pen, (1, 0, 0, 1, pos, 0)))
        pos += hmtx[cmap[ord(c)]][0]
    return pen.bounds, font["head"].unitsPerEm


def portrait_tile(portrait: str) -> list[str]:
    return [
        clip("av", 6, 16, 288, 288),
        f'<g clip-path="url(#av)">{image(6, 16, 288, 288, portrait, "image/png")}</g>',
    ]


def intro(th: dict, portrait: str) -> dict[str, str]:
    t = Text()
    body = portrait_tile(portrait)

    word = "mstlvc"
    (lx, ly, rx, ry), upm = wordmark_box(word)
    size = int(500 / (rx - lx) * upm * 10) / 10
    x, baseline = 336, 16 + ry / upm * size
    cell, margin = 2, 6
    box_x = int(np.floor((x - margin) / cell)) * cell
    box_w = int(np.ceil((x + (rx - lx) / upm * size + margin) / cell)) * cell - box_x
    top = int(np.floor((16 - margin) / cell)) * cell
    box_h = int(np.ceil((baseline - ly / upm * size + margin) / cell)) * cell - top
    spare = int(round(0.4 * box_h / cell)) * cell
    grad = dither_gradient(box_w, box_h + spare, box_h, th["WM"], cell)
    body.append(
        f'<mask id="wm" maskUnits="userSpaceOnUse" x="{box_x}" y="{top}" '
        f'width="{box_w}" height="{box_h}">'
        f'<text x="{x - lx / upm * size:g}" y="{baseline:g}" font-size="{size:g}" '
        f'class="px" style="fill:#fff">{word}</text></mask>'
        f'<g mask="url(#wm)">'
        f'{image(box_x, top, box_w, box_h + spare, grad, "image/png", "wmd")}</g>'
    )
    body.append(t(x, baseline + 36, "Full-stack & AI developer", 16, "p"))
    line = round(baseline + 67)
    brand = "protosmasher"
    body.append(rect(x, line - 13, 14, 14, th["BADGE"]))
    body.append(t(x + 24, line, brand, 16, "p w"))
    body.append(t(x + 24 + len(brand) * 16 * 0.6, line, " · Belgrade, RS", 16))

    steps = spare // cell
    extra = (
        f"@keyframes wmd{{to{{transform:translateY(-{spare}px)}}}}"
        f".wmd{{animation:wmd 7s steps({steps}) infinite alternate}}"
        "@media(prefers-reduced-motion:reduce){.wmd{animation:none}}"
    )
    title = "mstlvc: full-stack & AI developer from Belgrade building protosmasher, Radiance and skool-vault."
    out = {
        "intro": svg(W, 264, title, body, css(th, t.all, extra, word), (0, 0, W, 264)),
        "portrait-foot": svg(
            330, 56, "", portrait_tile(portrait), "image{image-rendering:pixelated}", (0, 264, 330, 56)
        ),
    }
    return out


def link_btn(th: dict, label: str, icon: str, title: str, mx: float) -> str:
    t = Text()
    w = 550 / 3
    bx, by = mx + 6, 264
    if icon == "globe":
        icon_markup = (
            f'<g transform="translate({bx + 12:g} {by + 13.5:g}) scale({13 / 24})" '
            f'stroke="{th["ACCENT"]}">{GLOBE}</g>'
        )
    else:
        icon_markup = (
            f'<g transform="translate({bx + 12:g} {by + 13.5:g}) scale({13 / 24})">'
            f'<path fill="{th["ACCENT"]}" d="{X_ICON}"/></g>'
        )
    body = [
        f'<path d="{notch(bx, by, w - 12, 40, 4)}" fill="{th["ACCENT"]}" '
        f'fill-opacity="{th["CHIP"]}"/>',
        icon_markup,
        t(bx + 33, by + 24.5, label, 12, "p"),
        t(bx + w - 18, by + 24.5, "↗", 12, "a", "end"),
    ]
    return svg(w, 56, title, body, css(th, t.all), (mx, 264, w, 56))


# ---------------------------------------------------------------- Belgrade pixel skyline

# Grid: 434x112 cells of 2px = 868x224 inside an 880x232 transparent SVG.
# Left bank/river (0..150): Ada Bridge (single-pylon asymmetric cable-stayed).
# Right bank (150..434): Avala Tower, New Belgrade blocks, Genex Tower (Western
# City Gate), Kula Belgrade (hourglass), Temple of Saint Sava (copper dome),
# Beograđanka, and Kalemegdan terrace roofs — with a passing red Belgrade tram
# and a Sava riverboat / splav reflected on the water.

CITY_W, CITY_H, CELL, OX, OY = 434, 112, 2, 6, 4
BASE = 89
QUAY = 152
MOON = (42, 22)
DECK = 79
PYLON = 90
BAYER_GRID = np.tile(BAYER8, (CITY_H // 8 + 1, CITY_W // 8 + 1))[:CITY_H, :CITY_W]

CITY = {
    "dark": {
        "bg": "#0D1117", "glow": "#2C1840",
        "moon": "#F4EAF8", "shade": "#BFA3CE", "halo": "#2E1C46",
        "star": "#EAD8F4", "ridge": "#120F22", "ridge_top": "#231B3E",
        "far": "#151228", "far_win": "#3A2D5C", "far_lit": "#9D7E72",
        "mid": "#0D0B1A", "rim": "#281E42", "roof": "#3A2A5A", "edge": "#06050E",
        "front": "#080612", "front_rim": "#1F1733", "off": "#130F24",
        "lit": ["#FFD58A", "#FFE4B0", "#F09D64", "#D687EB"], "cool": ["#7DD3FC", "#22E09A"],
        "lit_p": 0.30, "flood": "#C492E0", "neon": "#D687EB",
        "dome": "#2A6B62", "dome_hi": "#56AA9C", "dome_sh": "#19423D", "cross": "#FFE08A",
        "bridge": "#141026", "cable": "#5B4380", "lamp": "#FFD98A",
        "road": "#080612", "kerb": "#271E3D", "water": "#060512", "ripple": "#1D1633",
        "beacon": "#FF4F6B", "cloud": "#18132E", "cloud_hi": "#2E234E",
        "train": "#9E2238", "train_hi": "#E04860", "train_win": "#FFE8B5",
        "head": "#FFF3CC", "tail": "#FF4F6B", "glint": "#E8C6F7", "boat": "#141026",
        "bird": "#1C1430",
    },
    "light": {
        "bg": "#FFFFFF", "glow": "#EFE5F4",
        "moon": "#FFE59E", "shade": "#F2C65C", "halo": "#FFF2CE",
        "star": "#FFFFFF", "ridge": "#CEC0D8", "ridge_top": "#DED3E6",
        "far": "#BEB0CC", "far_win": "#D4C8DE", "far_lit": "#E4D8EC",
        "mid": "#7F7291", "rim": "#ABA0BA", "roof": "#C2B8D0", "edge": "#655878",
        "front": "#5B4E6E", "front_rim": "#817494", "off": "#695C7A",
        "lit": ["#B9ACC8", "#CCC1D8", "#DED5E8", "#F1EAF6"], "cool": ["#843899", "#229E79"],
        "lit_p": 0.34, "flood": "#D8C8E3", "neon": "#843899",
        "dome": "#5F9C8F", "dome_hi": "#84B9AD", "dome_sh": "#43756B", "cross": "#C99A2E",
        "bridge": "#625575", "cable": "#9588A8", "lamp": "#F3EDF7",
        "road": "#4D415E", "kerb": "#8E82A1", "water": "#7C6FA1", "ripple": "#ADA3C9",
        "beacon": "#D93654", "cloud": "#EEE8F4", "cloud_hi": "#DCD1E6",
        "train": "#C92F48", "train_hi": "#EC647B", "train_win": "#FFF4D9",
        "head": "#FFFFFF", "tail": "#D93654", "glint": "#E8E0F2", "boat": "#F3EEF7",
        "bird": "#3B2E4E",
    },
}


def rgb(color: str) -> np.ndarray:
    return np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], dtype=float)


def mix(a: str, b: str, t: float) -> str:
    c = rgb(a) * (1.0 - t) + rgb(b) * t
    return "#" + "".join(f"{int(round(v)):02X}" for v in c)


class Canvas:
    def __init__(self) -> None:
        self.px = np.zeros((CITY_H, CITY_W, 4), np.uint8)

    def paint(self, mask: np.ndarray, color: str) -> None:
        self.px[mask] = (*rgb(color).astype(np.uint8), 255)

    def fill(
        self, x0: float, y0: float, x1: float, y1: float, color: str, density: float = 1.0
    ) -> None:
        x0, x1 = max(int(x0), 0), min(int(x1), CITY_W)
        y0, y1 = max(int(y0), 0), min(int(y1), CITY_H)
        if x0 >= x1 or y0 >= y1:
            return
        mask = np.zeros((CITY_H, CITY_W), bool)
        mask[y0:y1, x0:x1] = BAYER_GRID[y0:y1, x0:x1] < density
        self.paint(mask, color)

    def png(self) -> str:
        img = Image.fromarray(self.px, "RGBA").quantize(
            255, Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE
        )
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode()


def draw_line(cv: Canvas, x0: float, y0: float, x1: float, y1: float, color: str, density: float = 1.0) -> None:
    steps = max(int(max(abs(x1 - x0), abs(y1 - y0))), 1)
    for i in range(steps + 1):
        t = i / steps
        x = int(round(x0 + (x1 - x0) * t))
        y = int(round(y0 + (y1 - y0) * t))
        cv.fill(x, y, x + 1, y + 1, color, density)


def city_sky(p: dict, rng: random.Random, night: bool) -> Canvas:
    sky = Canvas()
    yy, xx = np.mgrid[0:CITY_H, 0:CITY_W]
    haze = np.clip((yy - 50) / 38, 0, 1) ** 1.5 * 0.42 * np.exp(-((xx - 285) / 120) ** 2)
    sky.paint(BAYER_GRID < haze, p["glow"])

    mx, my = MOON
    d = np.hypot(xx - mx, yy - my)
    sky.paint((d > 6.5) & (d < 16.5) & (BAYER_GRID < 0.48 * (1 - (d - 6.5) / 10)), p["halo"])
    disc = d <= 6.5
    sky.paint(disc, p["moon"])
    if night:
        # Crisp crescent moon cutout
        cut = np.hypot(xx - (mx + 3.2), yy - (my - 1.4)) <= 5.5
        sky.px[disc & cut] = 0
        for _ in range(155):
            x, y = rng.randrange(CITY_W), int(rng.random() ** 1.5 * 74)
            if np.hypot(x - mx, y - my) > 17:
                sky.fill(x, y, x + 1, y + 1, mix(p["bg"], p["star"], rng.uniform(0.25, 0.72)))
    else:
        sky.paint(disc & (d > 5.2), p["shade"])
    return sky


def windows(
    cv: Canvas,
    rng: random.Random,
    p: dict,
    spots: list,
    x0: int,
    x1: int,
    y0: int,
    y1: int,
    sx: int = 2,
    sy: int = 2,
    ww: int = 1,
    wh: int = 1,
    lit: float | None = None,
) -> None:
    lit_p = p["lit_p"] if lit is None else lit
    for wy in range(y0, y1 - wh + 1, sy):
        floor = rng.random() < 0.1
        for wx in range(x0, x1 - ww + 1, sx):
            on_color = rng.choice(p["cool"]) if rng.random() < 0.18 else rng.choice(p["lit"])
            color = on_color if floor or rng.random() < lit_p else p["off"]
            cv.fill(wx, wy, wx + ww, wy + wh, color)
            if 0 <= wx < CITY_W and 0 <= wy < CITY_H:
                spots.append((wx, wy, ww, wh, on_color))


def block(cv: Canvas, p: dict, x0: int, x1: int, y0: int, y1: int = BASE) -> None:
    cv.fill(x0, y0, x1, y1, p["mid"])
    cv.fill(x0, y0, x0 + 1, y1, p["rim"])
    cv.fill(x1 - 1, y0, x1, y1, p["edge"])
    cv.fill(x0, y0, x1, y0 + 1, p["roof"])


def draw_ada_bridge(cv: Canvas, p: dict, beacons: list) -> None:
    """Belgrade's iconic single-pylon asymmetric cable-stayed Ada Bridge."""
    # Deck + truss
    cv.fill(0, DECK, QUAY + 8, DECK + 1, p["roof"])
    cv.fill(0, DECK + 1, QUAY + 8, DECK + 3, p["bridge"])
    for cx in range(0, QUAY + 8, 2):
        cv.fill(cx, DECK + 3, cx + 1, DECK + 4, p["bridge"])
    for cx in range(4, QUAY + 8, 6):
        cv.fill(cx, DECK - 1, cx + 1, DECK, p["lamp"])

    # Tapered pylon (wider at river pier, narrowing cleanly to spire at y=16)
    top_y = 17
    for y in range(top_y, 86):
        t = (y - top_y) / (86 - top_y)
        half = 1 + int(t * 3.2)
        cv.fill(PYLON - half, y, PYLON + half + 1, y + 1, p["bridge"])
        cv.fill(PYLON - half, y, PYLON - half + 1, y + 1, p["rim"])
        cv.fill(PYLON + half, y, PYLON + half + 1, y + 1, p["roof"] if y < 34 else p["edge"])
    # Subtle pylon inner dark slot below deck
    for y in range(46, 78):
        cv.fill(PYLON, y, PYLON + 1, y + 1, p["edge"])
    # Pier base
    cv.fill(PYLON - 5, 84, PYLON + 6, 86, p["bridge"])
    # Top spire
    cv.fill(PYLON, 12, PYLON + 1, top_y, p["roof"])
    beacons.append((PYLON, 11))

    # Asymmetric fan of stay cables: back-stays left, wide main-span fan right
    for i in range(9):
        ay = 22 + i * 3
        tx = 8 + i * 8
        draw_line(cv, PYLON - 1, ay, tx, DECK, p["cable"], 0.9 if i % 2 == 0 else 0.65)
    for i in range(11):
        ay = 20 + i * 3
        tx = PYLON + 10 + i * 6
        if tx <= QUAY + 6:
            draw_line(cv, PYLON + 1, ay, tx, DECK, p["cable"], 0.95 if i % 2 == 0 else 0.7)


def draw_avala_tower(cv: Canvas, p: dict, beacons: list, cx: int = 166) -> None:
    """Belgrade's famous Avala TV tower with tripod legs and pod."""
    # Tripod legs
    draw_line(cv, cx - 5, BASE, cx - 1, BASE - 14, p["mid"])
    draw_line(cv, cx + 5, BASE, cx + 1, BASE - 14, p["mid"])
    cv.fill(cx, BASE - 14, cx + 1, BASE, p["rim"])
    # Tapered triangular shaft
    cv.fill(cx - 1, 34, cx + 2, BASE - 13, p["mid"])
    cv.fill(cx - 1, 34, cx, BASE - 13, p["rim"])
    # Flared observation pod
    for dy, half in enumerate((2, 4, 5, 4, 2)):
        cv.fill(cx - half, 29 + dy, cx + half + 1, 30 + dy, p["roof"] if dy == 0 else p["mid"])
        cv.fill(cx - half, 29 + dy, cx - half + 1, 30 + dy, p["rim"])
    cv.fill(cx - 3, 31, cx + 4, 32, p["lit"][0])
    # Antenna mast
    cv.fill(cx, 12, cx + 1, 29, p["roof"])
    beacons.append((cx, 11))


def draw_genex_tower(cv: Canvas, rng: random.Random, p: dict, spots: list, beacons: list, x: int = 206) -> None:
    """Western City Gate (Genex Tower): twin brutalist towers + skybridge + circular pod."""
    # Left residential tower (taller)
    block(cv, p, x, x + 11, 28)
    windows(cv, rng, p, spots, x + 2, x + 10, 31, BASE, sx=2, sy=2, lit=0.28)
    # Right office tower (slightly shorter)
    block(cv, p, x + 18, x + 28, 32)
    windows(cv, rng, p, spots, x + 20, x + 27, 35, BASE, sx=2, sy=2, lit=0.24)
    # Concrete skybridge linking the twin towers
    block(cv, p, x + 10, x + 19, 32, 37)
    cv.fill(x + 11, 34, x + 18, 35, p["edge"])
    # Iconic circular revolving restaurant pod atop the right shaft
    cx = x + 23
    cv.fill(cx - 2, 27, cx + 2, 32, p["mid"])
    cv.fill(cx - 6, 22, cx + 6, 27, p["mid"])
    cv.fill(cx - 6, 22, cx + 6, 23, p["roof"])
    cv.fill(cx - 5, 24, cx + 5, 25, p["lit"][1])
    cv.fill(cx - 4, 21, cx + 4, 22, p["roof"])
    cv.fill(cx, 17, cx + 1, 21, p["roof"])
    beacons.append((cx, 16))


def draw_kula_belgrade(cv: Canvas, rng: random.Random, p: dict, spots: list, beacons: list, cx: int = 276) -> None:
    """Kula Belgrade: twisting hourglass glass skyscraper."""
    top = 14
    for y in range(top, BASE):
        t = (y - top) / (BASE - top)
        # Hourglass pinch around t = 0.36
        pinch = np.exp(-((t - 0.36) / 0.24) ** 2) * 3.0
        half = int(round(10.5 - pinch - (1 - t) * 1.4))
        x0, x1 = cx - half, cx + half
        cv.fill(x0, y, x1, y + 1, p["mid"])
        cv.fill(x0, y, x0 + 1, y + 1, p["rim"])
        cv.fill(x1 - 1, y, x1, y + 1, p["edge"])
        if y == top:
            cv.fill(x0, y, x1, y + 1, p["roof"])
        elif y % 2 == 0:
            for wx in range(x0 + 2, x1 - 2, 2):
                if rng.random() < p["lit_p"] + 0.14:
                    c = rng.choice(p["cool"]) if rng.random() < 0.25 else rng.choice(p["lit"])
                    cv.fill(wx, y, wx + 1, y + 1, c)
                    spots.append((wx, y, 1, 1, c))
                else:
                    cv.fill(wx, y, wx + 1, y + 1, p["off"])
    # Crown glow + beacon
    cv.fill(cx - 7, top + 1, cx + 7, top + 3, p["flood"], 0.45)
    cv.fill(cx, top - 6, cx + 1, top, p["roof"])
    beacons.append((cx, top - 7))


def draw_saint_sava(cv: Canvas, p: dict, cx: int = 316) -> None:
    """Temple of Saint Sava: pale stone base + iconic verdigris Byzantine dome + golden cross."""
    # Main monumental body + side apses
    block(cv, p, cx - 19, cx + 19, 64)
    block(cv, p, cx - 23, cx - 17, 69)
    block(cv, p, cx + 17, cx + 23, 69)
    # Clerestory/drum with arched windows
    block(cv, p, cx - 12, cx + 12, 54, 64)
    for wx in range(cx - 10, cx + 11, 3):
        cv.fill(wx, 57, wx + 1, 61, p["lit"][0])
    # Semi-domes on flanks
    for sx in (cx - 15, cx + 15):
        for r_y in range(5):
            half = int(round((25 - (5 - r_y - 0.5) ** 2) ** 0.5))
            cv.fill(sx - half, 59 + r_y, sx + half, 60 + r_y, p["dome"])
            cv.fill(sx - half, 59 + r_y, sx - half + 1, 60 + r_y, p["dome_hi"])
    # Main copper-green dome
    rad = 12
    top = 42
    for i in range(rad):
        half = int(round((rad * rad - (rad - i - 0.5) ** 2) ** 0.5))
        cv.fill(cx - half, top + i, cx + half, top + i + 1, p["dome"])
        cv.fill(cx - half, top + i, cx - half + 2, top + i + 1, p["dome_hi"])
        cv.fill(cx + half - 2, top + i, cx + half, top + i + 1, p["dome_sh"])
    # Golden cross on top
    cv.fill(cx, top - 6, cx + 1, top, p["cross"])
    cv.fill(cx - 2, top - 4, cx + 3, top - 3, p["cross"])
    # Softly lit entrance arches along the facade
    for ax in range(cx - 14, cx + 15, 7):
        cv.fill(ax - 1, 74, ax + 2, 79, p["flood"], 0.55)


def city_layer(p: dict, rng: random.Random) -> tuple[Canvas, list, list]:
    cv, spots, beacons = Canvas(), [], []

    # Gentle rolling Fruska Gora / Avala ridge behind the skyline
    for x in range(CITY_W):
        h = int(71 + 4 * np.sin(x / 42 + 0.4) + 2.5 * np.sin(x / 14) + 1.2 * np.sin(x / 5))
        cv.fill(x, h, x + 1, BASE, p["ridge"])
        cv.fill(x, h, x + 1, h + 1, p["ridge_top"])

    # Hazy background city blocks
    x = 120
    while x < CITY_W:
        w, top = rng.randrange(4, 11), rng.randrange(54, 76)
        cv.fill(x, top, x + w, BASE, p["far"])
        for wy in range(top + 2, BASE, 2):
            for wx in range(x + 1, x + w - 1, 2):
                r = rng.random()
                if r < 0.18:
                    cv.fill(wx, wy, wx + 1, wy + 1, p["far_lit"] if r < 0.05 else p["far_win"])
        x += w + rng.randrange(0, 2)

    # Ada Ciganlija far bank under the bridge
    for x in range(0, QUAY):
        top = 83 - int(1.4 + 1.2 * np.sin(x / 7) + (rng.random() < 0.14) * rng.randrange(1, 3))
        cv.fill(x, top, x + 1, 86, p["far"])
        if rng.random() < 0.12:
            cv.fill(x, 84, x + 1, 85, p["far_lit"])

    # Bridge
    draw_ada_bridge(cv, p, beacons)

    # Filler New Belgrade slab blocks + iconic landmarks
    for bx, bw, btop in [(178, 12, 52), (190, 14, 44), (239, 14, 48), (253, 10, 58)]:
        block(cv, p, bx, bx + bw, btop)
        windows(cv, rng, p, spots, bx + 2, bx + bw - 1, btop + 3, BASE)

    draw_avala_tower(cv, p, beacons, cx=166)
    draw_genex_tower(cv, rng, p, spots, beacons, x=206)
    # Rooftop neon frame on slab at x=239
    cv.fill(241, 41, 250, 46, p["front_rim"])
    cv.fill(242, 46, 243, 48, p["roof"])
    cv.fill(248, 46, 249, 48, p["roof"])

    draw_kula_belgrade(cv, rng, p, spots, beacons, cx=276)
    draw_saint_sava(cv, p, cx=316)

    # Beograđanka monolith + East Belgrade / Dorćol skyline
    block(cv, p, 344, 362, 26)
    cv.fill(344, 26, 362, 29, p["flood"], 0.35)
    cv.fill(353, 14, 354, 26, p["roof"])
    beacons.append((353, 13))
    windows(cv, rng, p, spots, 346, 361, 30, BASE, sx=3, ww=2)

    for bx, bw, btop in [
        (364, 14, 48), (378, 16, 38), (394, 12, 54), (406, 18, 44), (424, 10, 58)
    ]:
        block(cv, p, bx, bx + bw, btop)
        windows(cv, rng, p, spots, bx + 2, bx + bw - 1, btop + 3, BASE)

    # Rail/tram viaduct continuing across the waterfront
    cv.fill(QUAY, DECK, CITY_W, DECK + 1, p["roof"])
    cv.fill(QUAY, DECK + 1, CITY_W, DECK + 3, p["bridge"])
    for px in range(QUAY + 8, CITY_W, 20):
        cv.fill(px, DECK + 3, px + 2, BASE, p["bridge"])

    # Savamala riverside cafes & shops under the viaduct
    x = QUAY
    while x < CITY_W:
        w, top = rng.randrange(9, 18), rng.randrange(82, 86)
        cv.fill(x, top, x + w, BASE, p["front"])
        cv.fill(x, top, x + w, top + 1, p["front_rim"])
        cv.fill(x, top, x + 1, BASE, p["front_rim"])
        windows(cv, rng, p, spots, x + 2, x + w - 1, top + 2, BASE - 2, lit=p["lit_p"] + 0.22)
        cv.fill(x + 1, BASE - 1, x + w - 1, BASE, rng.choice(p["lit"]), 0.55)
        x += w + rng.randrange(0, 3)

    # Riverside embankment road & lamps
    cv.fill(QUAY, BASE, CITY_W, BASE + 3, p["road"])
    for rx in range(QUAY + 2, CITY_W, 5):
        cv.fill(rx, BASE + 1, rx + 2, BASE + 2, p["kerb"], 0.5)
    for lx in range(QUAY + 6, CITY_W, 14):
        cv.fill(lx, BASE - 4, lx + 1, BASE, p["front_rim"])
        cv.fill(lx, BASE - 4, lx + 2, BASE - 3, p["lamp"])
    cv.fill(QUAY, BASE + 3, CITY_W, BASE + 4, p["kerb"])
    cv.fill(QUAY - 1, 84, QUAY + 1, BASE + 4, p["front"])

    # Sava river reflection (transparent dither fade into page background)
    above = cv.px[..., :3].astype(float)
    solid = cv.px[..., 3] > 0
    water, ripple = rgb(p["water"]), rgb(p["ripple"])
    lum = above @ np.array([0.3, 0.59, 0.11])
    bright = solid & (lum > np.percentile(lum[solid], 94))
    for x in range(CITY_W):
        line = 86 if x < QUAY else BASE + 4
        for y in range(line, CITY_H):
            r = y - line
            sx = min(max(x + int(round(np.sin(r * 1.7 + x * 0.11) * (0.5 + r / 8))), 0), CITY_W - 1)
            sy = max(2 * line - 1 - y, 0)
            if bright[sy, sx] and r % 2 == 0 and r < 16:
                k = 0.62 - r * 0.02
            elif solid[sy, sx] and BAYER_GRID[y, x] < 0.8 - r * 0.055:
                k = max(0.34 - r * 0.012, 0.12)
            elif r % 3 == 1 and BAYER_GRID[y, x] < 0.14 - r * 0.004:
                cv.px[y, x] = (*ripple.astype(np.uint8), 255)
                continue
            else:
                cv.px[y, x] = 0
                continue
            c = water * (1 - k) + above[sy, sx] * k
            cv.px[y, x] = (*np.round(c).astype(np.uint8), 255)

    # Moon/sun glade shimmering on the Sava
    for y in range(86, CITY_H):
        r = y - 86
        for _ in range(2):
            gx = MOON[0] + int(rng.gauss(0, 2 + r * 0.3))
            cv.fill(
                gx, y, gx + rng.randrange(1, 5), y + 1,
                mix(p["water"], p["moon"], max(0.55 - r * 0.015, 0.25)),
            )

    # Fade left & right edges cleanly into the page background
    xs = np.arange(CITY_W)
    edge = np.minimum(xs, CITY_W - 1 - xs)[None, :] / 18.0
    cv.px[BAYER_GRID >= edge] = 0
    return cv, spots, beacons


def grid_rect(gx: float, gy: float, gw: float, gh: float, fill: str, attrs: str = "") -> str:
    return (
        f'<rect x="{OX + CELL * gx:g}" y="{OY + CELL * gy:g}" '
        f'width="{CELL * gw:g}" height="{CELL * gh:g}" fill="{fill}"{attrs}/>'
    )


def grid_path(rects: list[tuple[float, float, float, float]], fill: str, attrs: str = "") -> str:
    d = "".join(
        f"M{OX + CELL * x:g} {OY + CELL * y:g}h{CELL * w:g}v{CELL * h:g}h{-CELL * w:g}z"
        for x, y, w, h in rects
    )
    return f'<path d="{d}" fill="{fill}"{attrs}/>'


def anim(delay: float, duration: float | None = None) -> str:
    dur = f";animation-duration:{duration:g}s" if duration else ""
    return f' style="animation-delay:-{delay:g}s{dur}"'


def cloud_shapes(rng: random.Random, p: dict, night: bool) -> list[str]:
    shapes = []
    for i in range(5):
        x = i * 87 + rng.randrange(0, 30)
        y = rng.randrange(8, 30) if night else rng.randrange(10, 36)
        # Keep the initial cloud clear of the sun/moon disc at t=0
        if i == 0:
            x += 48
        w = rng.randrange(22, 44)
        rows = [(x + 6, y, w - 14), (x + 2, y + 1, w - 6), (x, y + 2, w)]
        if not night:
            rows = [(x + 8, y - 2, w // 3), (x + w // 2, y - 1, w // 3)] + rows
        body = [(rx, ry, rw, 1) for rx, ry, rw in rows]
        hi = [(x + 3, y + 3, w - 4, 1)] if not night else [(x + 6, y, w // 2, 1)]
        for copy in (0, CITY_W):
            shapes.append(grid_path([(a + copy, b, c, d) for a, b, c, d in body], p["cloud"],
                                    ' opacity=".9"' if night else ""))
            shapes.append(grid_path([(a + copy, b, c, d) for a, b, c, d in hi], p["cloud_hi"]))
    return shapes


def belgrade_scene(theme: str) -> str:
    night = theme == "dark"
    p = CITY[theme]
    sky = city_sky(p, random.Random(19), night)
    city, spots, beacons = city_layer(p, random.Random(31))
    rng = random.Random(47)

    visible = [
        s for s in spots
        if (city.px[s[1], s[0], :3] == rgb(p["off"])).all()
        or (city.px[s[1], s[0], :3] == rgb(s[4])).all()
    ]
    flicker = rng.sample(visible, min(56, len(visible)))
    for wx, wy, ww, wh, _ in flicker:
        city.fill(wx, wy, wx + ww, wy + wh, p["off"])

    fw, fh = CELL * CITY_W, CELL * CITY_H
    body = [
        f'<clipPath id="city"><rect x="{OX}" y="{OY}" width="{fw}" height="{fh}"/></clipPath>',
        '<g clip-path="url(#city)">',
        image(OX, OY, fw, fh, sky.png(), "image/png"),
    ]

    if night:
        for _ in range(34):
            x, y = rng.randrange(CITY_W), int(rng.random() ** 1.4 * 58)
            if np.hypot(x - MOON[0], y - MOON[1]) < 16:
                continue
            body.append(grid_rect(x, y, 1, 1, p["star"], ' class="tw"' + anim(
                rng.uniform(0, 7), rng.choice((4, 5.5, 7)))))
        for x, y in ((128, 12), (242, 10), (382, 16), (18, 36)):
            body.append(
                f'<g class="tw"{anim(rng.uniform(0, 6), 6)}>'
                + grid_path([(x, y - 1, 1, 3), (x - 1, y, 3, 1)], p["star"])
                + "</g>"
            )
    body.append(f'<g class="cl">{"".join(cloud_shapes(rng, p, night))}</g>')

    plane = "" if night else grid_path([(300, 30, 5, 1), (301, 29, 1, 1), (302, 31, 2, 1)], p["bird"])
    body.append(
        f'<g class="pl">{plane}'
        + grid_rect(304 if not night else 302, 30, 1, 1, p["beacon"], ' class="bc"')
        + grid_rect(300, 30, 1, 1, p["head"], ' class="bc" style="animation-delay:-.6s"')
        + "</g>"
    )
    if night:
        body.append(
            '<g class="mt">'
            + "".join(
                grid_rect(198 - 3 * i, 6 - 2 * i, 2, 1, p["star"], f' opacity="{1 - i * 0.22:g}"')
                for i in range(4)
            )
            + "</g>"
        )
    else:
        for i, (bx, by) in enumerate(((122, 26), (128, 23), (134, 28))):
            up = [(bx, by, 1, 1), (bx + 1, by + 1, 1, 1), (bx + 2, by, 1, 1)]
            down = [(bx, by + 1, 1, 1), (bx + 1, by, 1, 1), (bx + 2, by + 1, 1, 1)]
            body.append(
                f'<g class="bd"{anim(i * 1.3)}>'
                f'<g class="f1"{anim(i * 0.2)}>{grid_path(up, p["bird"])}</g>'
                f'<g class="f2"{anim(i * 0.2)}>{grid_path(down, p["bird"])}</g></g>'
            )

    body.append(image(OX, OY, fw, fh, city.png(), "image/png"))

    for wx, wy, ww, wh, color in flicker:
        body.append(grid_rect(wx, wy, ww, wh, color, ' class="wn"' + anim(
            rng.uniform(0, 30), rng.choice((17, 23, 29, 37)))))
    for i, (bx, by) in enumerate(beacons):
        body.append(grid_rect(bx - 1, by - 1, 3, 3, p["beacon"], ' class="bc" opacity=".25"' + anim(i * 0.41 % 2.4)))
        body.append(grid_rect(bx, by, 1, 1, p["beacon"], ' class="bc"' + anim(i * 0.41 % 2.4)))
    # Flickering orchid neon rooftop sign
    body.append(grid_rect(242, 42, 7, 3, p["neon"], ' class="ns"'))
    body.append(grid_path([(243, 43, 2, 1), (246, 43, 2, 1)], p["lit"][0], ' class="ns"'))

    # Passing Belgrade red tram (2 articulated cars)
    cars = [(140, DECK - 3, 22, 3), (164, DECK - 3, 22, 3)]
    tram = (
        grid_path(cars, p["train"])
        + grid_path([(x, DECK - 3, w, 1) for x, _, w, _ in cars], p["train_hi"])
        + grid_path([(x + i, DECK - 2, 1, 1) for x, _, w, _ in cars for i in range(2, w - 1, 2)], p["train_win"])
        + grid_rect(cars[-1][0] + 21, DECK - 2, 1, 1, p["head"])
        + grid_rect(162, DECK - 2, 2, 1, p["bridge"])
    )
    body.append(f'<g class="tr">{tram}</g>')

    road = [
        f'<clipPath id="road"><rect x="{OX + CELL * QUAY}" y="{OY + CELL * BASE}" '
        f'width="{CELL * (CITY_W - QUAY)}" height="{CELL * 3}"/></clipPath><g clip-path="url(#road)">'
    ]
    for i in range(4):
        east = i % 2 == 0
        y = BASE + (2 if east else 0)
        x = 175 + i * 50
        light = (x + 4, y, 1, 1) if east else (x, y, 1, 1)
        road.append(
            f'<g class="{"ce" if east else "cw"}"{anim(i * 5.3, 14 + i * 3)}>'
            + grid_rect(x, y, 5, 1, p["front_rim"])
            + grid_rect(*light, p["head"] if east else p["tail"])
            + (grid_rect(x + 5, y, 3, 1, p["head"], ' opacity=".3"') if east else "")
            + "</g>"
        )
    body.append("".join(road) + "</g>")

    # Sava riverboat / splav drifting smoothly
    boat = [(300, 101, 14, 2), (302, 99, 8, 2)]
    body.append(
        f'<g class="bt">{grid_path(boat, p["boat"])}'
        + grid_path([(303 + i, 100, 1, 1) for i in range(0, 7, 2)], p["train_win"])
        + grid_rect(306, 97, 1, 2, p["roof"])
        + grid_rect(306, 96, 1, 1, p["head"], ' class="bc"')
        + grid_rect(314, 102, 6, 1, p["ripple"])
        + "</g>"
    )

    for i in range(60):
        if i < 14:
            x, y = MOON[0] + rng.randrange(-7, 8), rng.randrange(88, CITY_H)
        else:
            x, y = rng.randrange(QUAY + 2, CITY_W - 4), rng.randrange(BASE + 5, CITY_H)
        body.append(grid_rect(x, y, rng.randrange(1, 4), 1, p["glint"], ' class="sh"' + anim(
            rng.uniform(0, 6), rng.uniform(3, 6))))
    body.append("</g>")

    tr_from, tr_to = -CELL * 210, CELL * (CITY_W - 120) + 40
    style = (
        "image{image-rendering:pixelated}"
        ".tw{animation:tw 5s ease-in-out infinite}"
        ".cl{animation:cl 240s linear infinite}"
        ".pl{animation:pl 46s linear infinite}"
        ".mt{opacity:0;animation:mt 17s linear infinite}"
        ".bd{animation:bd 38s linear infinite}"
        ".f1{animation:f1 .7s steps(1,end) infinite}.f2{opacity:0;animation:f2 .7s steps(1,end) infinite}"
        ".wn{animation:wn 23s steps(1,end) infinite}"
        ".bc{animation:bc 2.4s steps(1,end) infinite}"
        ".ns{animation:ns 9s steps(1,end) infinite}"
        ".tr{animation:tr 24s linear infinite}"
        ".ce{animation:ce 16s linear infinite}.cw{animation:cw 16s linear infinite}"
        ".bt{animation:bt 85s linear infinite}"
        ".sh{opacity:0;animation:sh 4s ease-in-out infinite}"
        "@keyframes tw{0%,100%{opacity:.25}50%{opacity:1}}"
        f"@keyframes cl{{to{{transform:translateX(-{fw}px)}}}}"
        "@keyframes pl{from{transform:translate(-680px,14px)}to{transform:translate(300px,-10px)}}"
        "@keyframes mt{0%,80%{opacity:0;transform:translate(0,0)}81%{opacity:1}"
        "88%{opacity:0;transform:translate(150px,100px)}100%{opacity:0}}"
        "@keyframes bd{from{transform:translate(-420px,0)}50%{transform:translate(80px,-8px)}"
        "to{transform:translate(560px,4px)}}"
        "@keyframes f1{50%{opacity:0}}@keyframes f2{0%,100%{opacity:0}50%{opacity:1}}"
        "@keyframes wn{0%,64%{opacity:1}65%,100%{opacity:0}}"
        "@keyframes bc{0%,45%{opacity:1}46%,100%{opacity:.12}}"
        "@keyframes ns{0%,88%,91%,94%,100%{opacity:1}89%,92%{opacity:.25}}"
        f"@keyframes tr{{0%{{transform:translateX({tr_from}px)}}"
        f"62%,100%{{transform:translateX({tr_to}px)}}}}"
        "@keyframes ce{from{transform:translateX(-120px)}to{transform:translateX(640px)}}"
        "@keyframes cw{from{transform:translateX(520px)}to{transform:translateX(-160px)}}"
        "@keyframes bt{from{transform:translateX(320px)}to{transform:translateX(-660px)}}"
        "@keyframes sh{50%{opacity:.85}}"
        "@media(prefers-reduced-motion:reduce){*{animation:none!important}}"
    )
    title = (
        "Animated pixel Belgrade skyline at night: Ada Bridge, Avala Tower, Genex Tower, "
        "Kula Belgrade, Temple of Saint Sava, a passing tram and moonlight on the Sava river"
        if night
        else "Animated pixel Belgrade skyline in the morning: Ada Bridge, Avala Tower, Genex Tower, "
        "Kula Belgrade, Temple of Saint Sava, a passing tram and sunlight on the Sava river"
    )
    return svg(W, CELL * CITY_H + 2 * OY, title, body, style)


def build(theme: str, portrait: str) -> dict[str, str]:
    th = THEMES[theme]
    lw = 550 / 3
    return {
        **intro(th, portrait),
        "link-site": link_btn(th, "mstlvc.us.ci", "globe", "mstlvc.us.ci", 330),
        "link-proto": link_btn(th, "protosmasher", "globe", "protosmasher.xyz", 330 + lw),
        "link-x": link_btn(th, "@mstlvc", "X", "@mstlvc on X", 330 + 2 * lw),
        "belgrade": belgrade_scene(theme),
    }


def main() -> None:
    outputs: dict[str, str] = {}
    for theme in THEMES:
        portrait_path = ASSETS / f"portrait-{theme}.png"
        if not portrait_path.exists():
            raise SystemExit(f"Missing {portrait_path} — run scripts/bake_portrait.py first.")
        portrait = base64.b64encode(portrait_path.read_bytes()).decode()
        for name, content in build(theme, portrait).items():
            outputs[f"{name}-{theme}.svg"] = content

    for name, content in outputs.items():
        (ASSETS / name).write_text(content, encoding="utf-8", newline="\n")
        print(f"{name}: {len(content.encode()) // 1024} KB")

    hashes = {name: hashlib.sha256(content.encode()).hexdigest()[:12] for name, content in outputs.items()}
    base = "https://raw.githubusercontent.com/mstlvc/mstlvc/main/assets"
    readme = (
        '<p align="center">'
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base}/intro-dark.svg?v={hashes["intro-dark.svg"]}">'
        f'<img align="top" src="{base}/intro-light.svg?v={hashes["intro-light.svg"]}" width="100%" '
        'alt="mstlvc: full-stack &amp; AI developer from Belgrade building protosmasher, Radiance and skool-vault."></picture>'
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base}/portrait-foot-dark.svg?v={hashes["portrait-foot-dark.svg"]}">'
        f'<img align="top" src="{base}/portrait-foot-light.svg?v={hashes["portrait-foot-light.svg"]}" width="37.5%" alt=""></picture>'
        '<a href="https://mstlvc.us.ci">'
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base}/link-site-dark.svg?v={hashes["link-site-dark.svg"]}">'
        f'<img align="top" src="{base}/link-site-light.svg?v={hashes["link-site-light.svg"]}" width="20.83%" alt="mstlvc.us.ci"></picture></a>'
        '<a href="https://protosmasher.xyz">'
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base}/link-proto-dark.svg?v={hashes["link-proto-dark.svg"]}">'
        f'<img align="top" src="{base}/link-proto-light.svg?v={hashes["link-proto-light.svg"]}" width="20.83%" alt="protosmasher"></picture></a>'
        '<a href="https://x.com/mstlvc">'
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base}/link-x-dark.svg?v={hashes["link-x-dark.svg"]}">'
        f'<img align="top" src="{base}/link-x-light.svg?v={hashes["link-x-light.svg"]}" width="20.83%" alt="@mstlvc on X"></picture></a>'
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base}/belgrade-dark.svg?v={hashes["belgrade-dark.svg"]}">'
        f'<img align="top" src="{base}/belgrade-light.svg?v={hashes["belgrade-light.svg"]}" width="100%" '
        'alt="Animated pixel Belgrade skyline with Ada Bridge, Avala Tower, Genex Tower, Kula Belgrade, Temple of Saint Sava and a passing tram"></picture>'
        "</p>\n"
    )
    (ROOT / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    print("Wrote README.md")


if __name__ == "__main__":
    main()
