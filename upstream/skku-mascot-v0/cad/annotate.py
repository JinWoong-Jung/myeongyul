"""Draw dimension lines and callouts on top of an orthographic render."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from cad.render import Projection

FONT_PATH = Path("C:/Windows/Fonts/malgun.ttf")
FONT_BOLD_PATH = Path("C:/Windows/Fonts/malgunbd.ttf")
INK = (32, 36, 44)
ACCENT = (0, 92, 170)
LEADER = (110, 118, 130)
TICK_PX = 7
LABEL_PAD_PX = 5

Point3 = tuple[float, float, float]


@dataclass(frozen=True)
class Dimension:
    """A linear dimension between two world points, drawn offset sideways."""
    start: Point3
    end: Point3
    label: str
    offset_px: tuple[float, float] = (0.0, 0.0)
    color: tuple[int, int, int] = ACCENT


@dataclass(frozen=True)
class Callout:
    """A text label with a leader line pointing at a world point."""
    target: Point3
    text: str
    label_px: tuple[float, float]
    anchor: str = "lm"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD_PATH if bold and FONT_BOLD_PATH.exists() else FONT_PATH
    if not path.exists():
        raise FileNotFoundError(f"font not found: {path}")
    return ImageFont.truetype(str(path), size)


def _draw_dimension(draw: ImageDraw.ImageDraw, proj: Projection, dim: Dimension,
                    font: ImageFont.FreeTypeFont) -> None:
    (x0, y0), (x1, y1) = proj.to_px(dim.start), proj.to_px(dim.end)
    ox, oy = dim.offset_px
    a, b = (x0 + ox, y0 + oy), (x1 + ox, y1 + oy)
    draw.line([(x0, y0), a], fill=LEADER, width=1)
    draw.line([(x1, y1), b], fill=LEADER, width=1)
    draw.line([a, b], fill=dim.color, width=2)
    length = max(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5, 1e-6)
    nx, ny = -(b[1] - a[1]) / length, (b[0] - a[0]) / length
    for px, py in (a, b):
        draw.line([(px - nx * TICK_PX, py - ny * TICK_PX), (px + nx * TICK_PX, py + ny * TICK_PX)],
                  fill=dim.color, width=2)
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    vertical = abs(b[1] - a[1]) > abs(b[0] - a[0])
    side = 1 if (ox if vertical else oy) >= 0 else -1
    if vertical:
        pos, anchor = (mid[0] + side * (TICK_PX + LABEL_PAD_PX), mid[1]), ("lm" if side > 0 else "rm")
    else:
        pos, anchor = (mid[0], mid[1] + side * (TICK_PX + LABEL_PAD_PX)), ("mt" if side > 0 else "mb")
    box = draw.textbbox(pos, dim.label, font=font, anchor=anchor)
    draw.rectangle((box[0] - 3, box[1] - 2, box[2] + 3, box[3] + 2), fill=(255, 255, 255))
    draw.text(pos, dim.label, font=font, fill=dim.color, anchor=anchor)


def _draw_callout(draw: ImageDraw.ImageDraw, proj: Projection, note: Callout,
                  font: ImageFont.FreeTypeFont) -> None:
    target = proj.to_px(note.target)
    draw.line([target, note.label_px], fill=LEADER, width=1)
    radius = 3
    draw.ellipse((target[0] - radius, target[1] - radius, target[0] + radius, target[1] + radius), fill=INK)
    box = draw.textbbox(note.label_px, note.text, font=font, anchor=note.anchor)
    draw.rectangle((box[0] - 4, box[1] - 3, box[2] + 4, box[3] + 3), fill=(255, 255, 255))
    draw.text(note.label_px, note.text, font=font, fill=INK, anchor=note.anchor)


def annotate(src: Path, dst: Path, proj: Projection, dimensions: list[Dimension],
             callouts: list[Callout], title: str = "", subtitle: str = "", font_size: int = 22) -> None:
    """Write a copy of `src` with dimensions, callouts and an optional title."""
    image = Image.open(src).convert("RGB")
    draw = ImageDraw.Draw(image)
    font = _font(font_size)
    for dim in dimensions:
        _draw_dimension(draw, proj, dim, font)
    for note in callouts:
        _draw_callout(draw, proj, note, font)
    if title:
        draw.text((28, 22), title, font=_font(int(font_size * 1.55), bold=True), fill=INK)
    if subtitle:
        draw.text((30, 22 + int(font_size * 2.1)), subtitle, font=_font(int(font_size * 0.9)), fill=LEADER)
    dst.parent.mkdir(parents=True, exist_ok=True)
    image.save(dst)
