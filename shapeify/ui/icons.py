"""Anti-aliased line icons drawn with Pillow (no image files needed).

Icons are designed on a 24x24 grid, drawn 16x oversized and scaled down, which
gives smooth edges at any size.
"""
from __future__ import annotations

import math
from typing import Callable, Dict, Optional, Tuple

import customtkinter as ctk
from PIL import Image, ImageColor, ImageDraw, ImageOps

_S = 16        # supersampling: pixels per grid unit
_OUT = 96      # final bitmap size; customtkinter scales it to the display size
INK = ("#3a3a3a", "#cfcfcf")  # default (light mode, dark mode) icon colors


class _Pen:
    def __init__(self, color: Tuple[int, int, int, int], width: float = 1.8) -> None:
        self.im = Image.new("RGBA", (24 * _S, 24 * _S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.c = color
        self.w = width

    def _pts(self, pts):
        return [(x * _S, y * _S) for x, y in pts]

    def line(self, pts, closed: bool = False) -> None:
        pts = self._pts(pts)
        w = int(self.w * _S)
        self.d.line(pts + pts[:2] if closed else pts, fill=self.c, width=w, joint="curve")
        r = w / 2
        for x, y in pts:  # round caps and joins
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=self.c)

    def _inset(self, x1, y1, x2, y2):
        h = self.w / 2
        return [(x1 + h) * _S, (y1 + h) * _S, (x2 - h) * _S, (y2 - h) * _S]

    def rrect(self, x1, y1, x2, y2, radius: float) -> None:
        self.d.rounded_rectangle(self._inset(x1, y1, x2, y2), radius=radius * _S,
                                 outline=self.c, width=int(self.w * _S))

    def ellipse(self, x1, y1, x2, y2) -> None:
        self.d.ellipse(self._inset(x1, y1, x2, y2), outline=self.c, width=int(self.w * _S))

    def arc(self, x1, y1, x2, y2, start, end) -> None:
        self.d.arc([x1 * _S, y1 * _S, x2 * _S, y2 * _S], start, end,
                   fill=self.c, width=int(self.w * _S))

    def fill_poly(self, pts) -> None:
        self.d.polygon(self._pts(pts), fill=self.c)

    def fill_circle(self, cx, cy, r, color=None) -> None:
        self.d.ellipse([(cx - r) * _S, (cy - r) * _S, (cx + r) * _S, (cy + r) * _S],
                       fill=color or self.c)


def _select(p): p.fill_poly([(6, 3), (6, 19.5), (10.2, 15.6), (13.2, 21), (15.6, 19.8), (12.6, 14.5), (18.5, 14.2)])
def _rectangle(p): p.rrect(4, 6, 20, 18, 2)
def _oval(p): p.ellipse(3, 6, 21, 18)
def _triangle(p): p.line([(12, 4.5), (20.5, 19), (3.5, 19)], closed=True)
def _polygon(p):
    p.line([(12 + 8.6 * math.cos(-math.pi / 2 + 2 * math.pi * i / 5),
             12.8 + 8.6 * math.sin(-math.pi / 2 + 2 * math.pi * i / 5)) for i in range(5)], closed=True)
def _undo(p):
    p.line([(9, 4.5), (4.5, 9), (9, 13.5)])
    p.line([(5, 9), (14, 9)])
    p.arc(9, 9, 19, 19, -90, 90)
    p.line([(14, 19), (8, 19)])
def _new(p):
    p.line([(6, 3), (14, 3), (19, 8), (19, 21), (6, 21)], closed=True)
    p.line([(14, 3), (14, 8), (19, 8)])
    p.line([(12.5, 12.5), (12.5, 17.5)]); p.line([(10, 15), (15, 15)])
def _open(p): p.line([(3, 6), (9, 6), (11.5, 8.5), (21, 8.5), (21, 19.5), (3, 19.5)], closed=True)
def _save(p):
    p.rrect(3.5, 3.5, 20.5, 20.5, 2.5)
    p.line([(8, 3.5), (8, 8), (15, 8), (15, 3.5)])
    p.line([(7.5, 20.5), (7.5, 14.5), (16.5, 14.5), (16.5, 20.5)])
def _save_as(p):
    p.rrect(3, 3, 17, 17, 2.2)
    p.line([(6.5, 3), (6.5, 7), (12.5, 7), (12.5, 3)])
    p.line([(6, 17), (6, 12.5), (14, 12.5), (14, 17)])
    p.line([(19, 14.5), (19, 22.5)]); p.line([(15, 18.5), (23, 18.5)])
def _duplicate(p):
    p.rrect(9, 9, 20.5, 20.5, 2)
    p.line([(4, 15), (4, 6), (6, 4), (15, 4)])
def _delete(p):
    p.line([(4, 7), (20, 7)])
    p.line([(6.5, 7), (7.5, 20.5), (16.5, 20.5), (17.5, 7)])
    p.line([(9.5, 7), (9.5, 4), (14.5, 4), (14.5, 7)])
    p.line([(10.5, 11), (10.5, 17)]); p.line([(13.5, 11), (13.5, 17)])
def _forward(p): p.line([(12, 20), (12, 5.5)]); p.line([(6.5, 11), (12, 5.5), (17.5, 11)])
def _front(p): p.line([(12, 20), (12, 8.5)]); p.line([(7, 13), (12, 8), (17, 13)]); p.line([(6, 4), (18, 4)])
def _sun(p):
    p.ellipse(8, 8, 16, 16)
    for k in range(8):
        a = k * math.pi / 4
        p.line([(12 + 7 * math.cos(a), 12 + 7 * math.sin(a)), (12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a))])
def _moon(p):
    p.fill_circle(12, 12, 8.5)
    p.fill_circle(16.5, 8.5, 7.2, color=(0, 0, 0, 0))
def _help(p):
    p.ellipse(3, 3, 21, 21)
    p.arc(9.4, 7.2, 14.6, 12.4, 180, 90)
    p.line([(12, 12.4), (12, 14)])
    p.fill_circle(12, 17, 0.95)
def _grid(p):
    for v in (8, 16):
        p.line([(v, 4), (v, 20)]); p.line([(4, v), (20, v)])
def _plus(p): p.line([(12, 5), (12, 19)]); p.line([(5, 12), (19, 12)])


def _rect_fill(p, x1, y1, x2, y2): p.fill_poly([(x1, y1), (x2, y1), (x2, y2), (x1, y2)])
def _hand(p):  # four-way arrows: pan
    p.line([(12, 3.5), (12, 20.5)]); p.line([(3.5, 12), (20.5, 12)])
    p.line([(9, 6.5), (12, 3.5), (15, 6.5)]); p.line([(9, 17.5), (12, 20.5), (15, 17.5)])
    p.line([(6.5, 9), (3.5, 12), (6.5, 15)]); p.line([(17.5, 9), (20.5, 12), (17.5, 15)])
def _zoom(p):
    p.ellipse(3.5, 3.5, 16, 16); p.line([(14.5, 14.5), (20.5, 20.5)])
    p.line([(7.2, 9.75), (12.3, 9.75)]); p.line([(9.75, 7.2), (9.75, 12.3)])
def _minus(p): p.line([(5, 12), (19, 12)])
def _eye(p):
    p.line([(2.5, 12), (6, 7.5), (12, 5.5), (18, 7.5), (21.5, 12), (18, 16.5), (12, 18.5), (6, 16.5)], closed=True)
    p.ellipse(9, 9, 15, 15)
def _eye_off(p):
    _eye(p); p.line([(4, 4), (20, 20)])
def _lock(p):
    p.rrect(5.5, 10.5, 18.5, 20.5, 2)
    p.arc(8, 4, 16, 12, 180, 360); p.line([(8, 8), (8, 10.5)]); p.line([(16, 8), (16, 10.5)])
def _unlock(p):
    p.rrect(5.5, 10.5, 18.5, 20.5, 2)
    p.arc(8, 3, 16, 11, 180, 360); p.line([(8, 7), (8, 10.5)])
def _align_left(p):
    p.line([(4, 3.5), (4, 20.5)]); _rect_fill(p, 6.5, 6, 19, 10); _rect_fill(p, 6.5, 14, 13, 18)
def _align_hcenter(p):
    p.line([(12, 3), (12, 21)]); _rect_fill(p, 5, 6, 19, 10); _rect_fill(p, 8, 14, 16, 18)
def _align_top(p):
    p.line([(3.5, 4), (20.5, 4)]); _rect_fill(p, 6, 6.5, 10, 19); _rect_fill(p, 14, 6.5, 18, 13)
def _align_vcenter(p):
    p.line([(3, 12), (21, 12)]); _rect_fill(p, 6, 5, 10, 19); _rect_fill(p, 14, 8, 18, 16)
def _swap(p):
    p.line([(4, 8), (20, 8)]); p.line([(16, 4), (20, 8), (16, 12)])
    p.line([(20, 16), (4, 16)]); p.line([(8, 12), (4, 16), (8, 20)])
def _reset(p):
    p.rrect(3, 3, 14, 14, 1.5); _rect_fill(p, 10, 10, 21, 21)
def _chevron_down(p): p.line([(6, 9), (12, 15), (18, 9)])
def _chevron_right(p): p.line([(9, 6), (15, 12), (9, 18)])
def _export(p):
    p.line([(12, 14), (12, 3.5)]); p.line([(7.5, 7.5), (12, 3.5), (16.5, 7.5)])
    p.line([(5, 12), (5, 20.5), (19, 20.5), (19, 12)])
def _close(p): p.line([(6, 6), (18, 18)]); p.line([(18, 6), (6, 18)])
def _check(p): p.line([(5, 12.5), (10, 17.5), (19, 7)])
def _shapes_layer(p):
    p.line([(12, 4), (21, 9), (12, 14), (3, 9)], closed=True)
    p.line([(3, 13), (12, 18), (21, 13)]); p.line([(3, 17), (12, 22), (21, 17)])

_DRAW: Dict[str, Callable[[_Pen], None]] = {
    "select": _select, "rectangle": _rectangle, "oval": _oval, "triangle": _triangle,
    "polygon": _polygon, "undo": _undo, "new": _new, "open": _open, "save": _save,
    "save_as": _save_as, "duplicate": _duplicate, "delete": _delete, "forward": _forward,
    "front": _front, "sun": _sun, "moon": _moon, "help": _help, "grid": _grid, "plus": _plus,
    "hand": _hand, "zoom": _zoom, "minus": _minus, "eye": _eye, "eye_off": _eye_off,
    "lock": _lock, "unlock": _unlock, "align_left": _align_left,
    "align_hcenter": _align_hcenter, "align_top": _align_top, "align_vcenter": _align_vcenter,
    "swap": _swap, "reset": _reset, "chevron_down": _chevron_down,
    "chevron_right": _chevron_right, "export": _export, "close": _close, "check": _check,
    "layers": _shapes_layer,
}
_TRANSFORMS = {"redo": ("undo", ImageOps.mirror), "backward": ("forward", ImageOps.flip),
               "back": ("front", ImageOps.flip), "align_right": ("align_left", ImageOps.mirror),
               "align_bottom": ("align_top", ImageOps.flip)}


def _render(name: str, color: str, alpha: float = 1.0) -> Image.Image:
    base, transform = _TRANSFORMS.get(name, (name, None))
    r, g, b = ImageColor.getrgb(color)[:3]
    pen = _Pen((r, g, b, int(255 * alpha)))
    _DRAW[base](pen)
    im = pen.im.resize((_OUT, _OUT), Image.LANCZOS)
    return transform(im) if transform else im


class Icons:
    """Creates and caches icon images. One per app/window, because the images
    belong to a Tk interpreter and must not outlive it."""

    def __init__(self) -> None:
        self._cache: Dict[tuple, ctk.CTkImage] = {}
        self._photos: Dict[tuple, object] = {}

    def photo(self, name: str, size: int, color: str, alpha: float = 1.0):
        """A plain tk PhotoImage (for tk.Canvas items), in a fixed ``color``."""
        from PIL import ImageTk
        key = (name, size, color, alpha)
        if key not in self._photos:
            image = _render(name, color, alpha).resize((size, size), Image.LANCZOS)
            self._photos[key] = ImageTk.PhotoImage(image)
        return self._photos[key]

    def get(self, name: str, size: int = 20, color: Optional[str] = None,
            alpha: float = 1.0) -> ctk.CTkImage:
        """An icon that follows light/dark mode, or a fixed ``color`` if given."""
        key = (name, size, color, alpha)
        if key not in self._cache:
            if color:
                light = dark = _render(name, color, alpha)
            else:
                light, dark = _render(name, INK[0], alpha), _render(name, INK[1], alpha)
            self._cache[key] = ctk.CTkImage(light_image=light, dark_image=dark, size=(size, size))
        return self._cache[key]
