"""Render a drawing to an image with Pillow (used for PNG export).

Kept outside ``core`` because it needs Pillow. Shapes are drawn at 2x and
scaled down, which gives smooth (anti-aliased) edges.
"""
from __future__ import annotations

from typing import Iterable, Optional, Tuple

from PIL import Image, ImageColor, ImageDraw

from .core import BOX_KINDS, Shape

SUPERSAMPLE = 2


def render(shapes: Iterable[Shape], size: Tuple[int, int], scale: float = 1.0,
           background: Optional[str] = "#ffffff") -> Image.Image:
    """Draw visible ``shapes`` on an artboard of ``size``.

    ``background=None`` gives a transparent image. ``scale`` multiplies the
    output size (2.0 = twice as many pixels).
    """
    k = scale * SUPERSAMPLE
    width, height = max(1, round(size[0] * scale)), max(1, round(size[1] * scale))
    big = Image.new("RGBA", (width * SUPERSAMPLE, height * SUPERSAMPLE),
                    ImageColor.getrgb(background) + (255,) if background else (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    for shape in shapes:
        if not shape.visible:
            continue
        pts = [(x * k, y * k) for x, y in shape.points()]
        fill = _color(shape.fill)
        outline = _color(shape.outline)
        stroke = max(1, round(shape.stroke_width * k)) if outline else 0
        if shape.kind in BOX_KINDS:
            (x1, y1), (x2, y2) = pts
            box = [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]
            if shape.kind == "rectangle":
                draw.rectangle(box, fill=fill, outline=outline, width=stroke)
            else:
                draw.ellipse(box, fill=fill, outline=outline, width=stroke)
        else:
            draw.polygon(pts, fill=fill)
            if outline:
                draw.line(pts + pts[:2], fill=outline, width=stroke, joint="curve")
    return big.resize((width, height), Image.LANCZOS)


def _color(value: str):
    if not value:
        return None
    try:
        return ImageColor.getrgb(value)
    except ValueError:
        return None


def export_png(path: str, shapes: Iterable[Shape], size: Tuple[int, int], scale: float = 1.0,
               transparent: bool = False) -> None:
    image = render(shapes, size, scale, None if transparent else "#ffffff")
    image.save(path, "PNG")
