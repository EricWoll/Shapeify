"""Render a drawing to an image with Pillow (used for PNG export).

Kept outside ``core`` because it needs Pillow. Shapes are drawn at 2x and
scaled down, which gives smooth (anti-aliased) edges.
"""
from __future__ import annotations

from typing import Iterable, Optional, Tuple

from PIL import Image, ImageColor, ImageDraw

from .core import BOX_KINDS, Shape

SUPERSAMPLE = 2


BAND = 256      # output rows rendered at a time
MARGIN = 4      # extra output rows per band so the downsampling filter sees real pixels


def render(shapes: Iterable[Shape], size: Tuple[int, int], scale: float = 1.0,
           background: Optional[str] = "#ffffff") -> Image.Image:
    """Draw visible ``shapes`` on an artboard of ``size``.

    ``background=None`` gives a transparent image. ``scale`` multiplies the
    output size (2.0 = twice as many pixels).

    The supersampled image is never built whole (at 4000 x 4000 that would be
    a 256 MB buffer plus the resize): the picture is rendered in horizontal
    bands, each drawing only the shapes that touch it, so peak memory is about
    the size of the final image.
    """
    k = scale * SUPERSAMPLE
    width, height = max(1, round(size[0] * scale)), max(1, round(size[1] * scale))
    bg = ImageColor.getrgb(background) + (255,) if background else (0, 0, 0, 0)
    prepared = [item for item in (_prepare(s, k, scale) for s in shapes) if item is not None]
    result = Image.new("RGBA", (width, height), bg)
    for top in range(0, height, BAND):
        bottom = min(height, top + BAND)
        lo, hi = max(0, top - MARGIN), min(height, bottom + MARGIN)       # output rows drawn
        sy0, sy1 = lo * SUPERSAMPLE, hi * SUPERSAMPLE                      # same, supersampled
        band = Image.new("RGBA", (width * SUPERSAMPLE, sy1 - sy0), bg)
        draw = ImageDraw.Draw(band)
        for item in prepared:
            if item.y2 >= sy0 and item.y1 <= sy1:
                item.draw(draw, sy0)
        small = band.resize((width, hi - lo), Image.LANCZOS)
        result.paste(small.crop((0, top - lo, width, bottom - lo)), (0, top))
    return result


class _Item:
    """One shape ready to draw: scaled points, colors and its vertical extent."""
    __slots__ = ("kind", "pts", "fill", "outline", "stroke", "y1", "y2")

    def draw(self, draw: ImageDraw.ImageDraw, y_offset: float) -> None:
        pts = [(x, y - y_offset) for x, y in self.pts]
        if self.kind in BOX_KINDS:
            (x1, y1), (x2, y2) = pts
            box = [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]
            if self.kind == "rectangle":
                draw.rectangle(box, fill=self.fill, outline=self.outline, width=self.stroke)
            else:
                draw.ellipse(box, fill=self.fill, outline=self.outline, width=self.stroke)
        else:
            draw.polygon(pts, fill=self.fill)
            if self.outline:
                draw.line(pts + pts[:2], fill=self.outline, width=self.stroke, joint="curve")


def _prepare(shape: Shape, k: float, scale: float) -> Optional[_Item]:
    if not shape.visible:
        return None
    item = _Item()
    item.kind = shape.kind
    item.pts = [(x * k, y * k) for x, y in shape.points()]
    item.fill = _color(shape.fill)
    item.outline = _color(shape.outline)
    item.stroke = max(1, round(shape.stroke_width * k)) if item.outline else 0
    ys = [y for _, y in item.pts]
    pad = item.stroke + 2
    item.y1, item.y2 = min(ys) - pad, max(ys) + pad
    return item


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
