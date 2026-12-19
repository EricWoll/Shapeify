"""Color panel: saturation/value square, hue strip, RGB sliders and hex."""
from __future__ import annotations

import colorsys
import tkinter as tk
from typing import Callable, Optional

import customtkinter as ctk
from PIL import Image, ImageTk

from .. import theme
from .modal import parse_hex

SV_W, SV_H, HUE_H = 216, 140, 16


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(round(v)) for v in rgb)


class ColorPanel(ctk.CTkFrame):
    """``on_change(color, live)`` is called for every edit. ``live`` is True
    while dragging (merge into one undo step); a final ``on_commit(color)``
    follows when the drag ends."""

    def __init__(self, master) -> None:
        super().__init__(master, fg_color="transparent")
        self.on_change: Callable[[str, bool], None] = lambda c, live: None
        self.on_commit: Callable[[str], None] = lambda c: None
        self.on_none: Optional[Callable[[], None]] = None
        self._h, self._s, self._v = 0.6, 0.7, 0.9
        self._rgb = (59, 130, 246)
        self._dragging = None
        self._none = False
        self._sv_img = None
        self._hue_img = None

        self._sv = tk.Canvas(self, width=SV_W, height=SV_H, highlightthickness=0, bd=0, cursor="crosshair")
        self._sv.pack(padx=10, pady=(10, 6))
        self._hue = tk.Canvas(self, width=SV_W, height=HUE_H, highlightthickness=0, bd=0, cursor="sb_h_double_arrow")
        self._hue.pack(padx=10, pady=(0, 8))
        self._build_hue()
        for canvas, which in ((self._sv, "sv"), (self._hue, "hue")):
            canvas.bind("<ButtonPress-1>", lambda e, w=which: self._begin(w, e))
            canvas.bind("<B1-Motion>", lambda e, w=which: self._move(w, e))
            canvas.bind("<ButtonRelease-1>", lambda e: self._end())

        self._sliders, self._labels = [], []
        for i, name in enumerate("RGB"):
            row = ctk.CTkFrame(self, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=1)
            ctk.CTkLabel(row, text=name, width=14, text_color=theme.color("muted"),
                         font=ctk.CTkFont(size=11)).pack(side="left")
            slider = ctk.CTkSlider(row, from_=0, to=255, number_of_steps=255, height=14,
                                   progress_color=theme.color("accent"),
                                   command=lambda v, i=i: self._slider(i, v))
            slider.pack(side="left", fill="x", expand=True, padx=6)
            slider.bind("<ButtonRelease-1>", lambda e: self._end(), add="+")
            label = ctk.CTkLabel(row, text="0", width=28, anchor="e", font=ctk.CTkFont(size=11),
                                 text_color=theme.color("text"))
            label.pack(side="left")
            self._sliders.append(slider)
            self._labels.append(label)

        hexrow = ctk.CTkFrame(self, fg_color="transparent")
        hexrow.pack(fill="x", padx=10, pady=(8, 8))
        ctk.CTkLabel(hexrow, text="Hex", width=30, anchor="w", text_color=theme.color("muted"),
                     font=ctk.CTkFont(size=11)).pack(side="left")
        self._hex_var = tk.StringVar()
        self._hex_entry = ctk.CTkEntry(hexrow, textvariable=self._hex_var, width=84, height=26,
                                       corner_radius=4, fg_color=theme.color("well"),
                                       border_color=theme.color("border"))
        self._hex_entry.pack(side="left")
        self._hex_entry.bind("<Return>", lambda e: self._from_hex())
        self._hex_entry.bind("<FocusOut>", lambda e: self._from_hex())
        self._none_btn = ctk.CTkButton(hexrow, text="No stroke", width=70, height=26, corner_radius=4,
                                       fg_color=theme.color("panel_alt"), hover_color=theme.color("hover"),
                                       text_color=theme.color("text"), border_width=1,
                                       border_color=theme.color("border"), font=ctk.CTkFont(size=11),
                                       command=lambda: self.on_none and self.on_none())
        self._none_btn.pack(side="right")
        self._render_sv()
        self._sync(notify=False)

    # -- public ------------------------------------------------------------
    @property
    def color(self) -> str:
        return _hex(self._rgb)

    def set_color(self, color: str) -> None:
        """Show ``color`` ('' = none) without notifying."""
        rgb = parse_hex(color) if color else None
        self._none = rgb is None
        if rgb is None:
            self._sync(notify=False)
            return
        if rgb != self._rgb:
            self._rgb = rgb
            h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
            if s > 0.001 and v > 0.001:           # keep hue for greys/black
                self._h = h
            self._s, self._v = s, v
        self._sync(notify=False)

    def set_none_allowed(self, allowed: bool) -> None:
        if allowed:
            self._none_btn.pack(side="right")
        else:
            self._none_btn.pack_forget()

    def refresh_theme(self) -> None:
        bg = theme.resolve("panel")
        for c in (self._sv, self._hue):
            c.configure(bg=bg)
        self._draw_markers()

    # -- rendering ------------------------------------------------------------
    def _build_hue(self) -> None:
        row = Image.new("RGB", (SV_W, 1))
        row.putdata([tuple(int(c * 255) for c in colorsys.hsv_to_rgb(x / (SV_W - 1), 1, 1))
                     for x in range(SV_W)])
        self._hue_img = ImageTk.PhotoImage(row.resize((SV_W, HUE_H)))

    def _render_sv(self) -> None:
        hue = Image.new("RGB", (SV_W, SV_H), _hex(tuple(c * 255 for c in colorsys.hsv_to_rgb(self._h, 1, 1))))
        sat = Image.linear_gradient("L").rotate(90).resize((SV_W, SV_H))          # 0 at left, 255 right
        val = Image.linear_gradient("L").transpose(Image.FLIP_TOP_BOTTOM).resize((SV_W, SV_H))  # 255 top
        img = Image.composite(hue, Image.new("RGB", (SV_W, SV_H), "white"), sat)
        img = Image.composite(img, Image.new("RGB", (SV_W, SV_H), "black"), val)
        self._sv_img = ImageTk.PhotoImage(img)
        self._draw_markers()

    def _draw_markers(self) -> None:
        self._sv.delete("all")
        self._hue.delete("all")
        self._sv.create_image(0, 0, image=self._sv_img, anchor="nw")
        self._hue.create_image(0, 0, image=self._hue_img, anchor="nw")
        x, y = self._s * (SV_W - 1), (1 - self._v) * (SV_H - 1)
        self._sv.create_oval(x - 5, y - 5, x + 5, y + 5, outline="white", width=2)
        self._sv.create_oval(x - 6, y - 6, x + 6, y + 6, outline="black")
        hx = self._h * (SV_W - 1)
        self._hue.create_rectangle(hx - 2, 0, hx + 2, HUE_H, outline="white", width=2)
        self._hue.create_rectangle(hx - 3, 0, hx + 3, HUE_H, outline="black")

    # -- interaction --------------------------------------------------------------
    def _begin(self, which: str, event: tk.Event) -> None:
        self._dragging = which
        self._move(which, event)

    def _move(self, which: str, event: tk.Event) -> None:
        if which == "sv":
            self._s = min(1, max(0, event.x / (SV_W - 1)))
            self._v = 1 - min(1, max(0, event.y / (SV_H - 1)))
        else:
            self._h = min(1, max(0, event.x / (SV_W - 1)))
            self._render_sv()
        self._rgb = tuple(int(round(c * 255)) for c in colorsys.hsv_to_rgb(self._h, self._s, self._v))
        self._sync(notify=True, live=True)

    def _end(self) -> None:
        if self._dragging is not None:
            self._dragging = None
            self.on_commit(self.color)

    def _slider(self, index: int, value: float) -> None:
        rgb = list(self._rgb)
        rgb[index] = int(round(value))
        self._rgb = tuple(rgb)
        self._h, self._s, self._v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
        self._dragging = "slider"
        self._render_sv()
        self._sync(notify=True, live=True)

    def _from_hex(self) -> None:
        rgb = parse_hex(self._hex_var.get())
        if rgb and rgb != self._rgb:
            self._rgb = rgb
            self._h, self._s, self._v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
            self._render_sv()
            self._sync(notify=True, live=False)
            self.on_commit(self.color)
        else:
            self._sync(notify=False)

    def _sync(self, notify: bool, live: bool = False) -> None:
        for slider, label, value in zip(self._sliders, self._labels, self._rgb):
            slider.set(value)
            label.configure(text=str(value))
        self._hex_var.set("" if self._none else self.color.upper())
        self._draw_markers()
        if notify:
            self._none = False
            self.on_change(self.color, live)
