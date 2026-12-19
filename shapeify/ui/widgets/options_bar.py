"""Context-sensitive options bar under the menu: shows what the current tool
can be adjusted with (Photoshop's "tool options")."""
from __future__ import annotations

import tkinter as tk
from typing import Callable

import customtkinter as ctk

from .. import theme
from ..icons import Icons
from .icon_button import IconButton
from .tooltip import Tooltip

ALIGN = (("left", "align_left", "Align left edges"), ("hcenter", "align_hcenter", "Align horizontal centers"),
         ("right", "align_right", "Align right edges"), ("top", "align_top", "Align top edges"),
         ("vcenter", "align_vcenter", "Align vertical centers"), ("bottom", "align_bottom", "Align bottom edges"))


class OptionsBar(ctk.CTkFrame):
    def __init__(self, master, icons: Icons) -> None:
        super().__init__(master, height=38, corner_radius=0, fg_color=theme.color("panel"))
        self.pack_propagate(False)
        self.on_align: Callable[[str], None] = lambda m: None
        self.on_width: Callable[[float, bool], None] = lambda w, live: None
        self.on_width_end: Callable[[], None] = lambda: None
        self.on_zoom: Callable[[str], None] = lambda a: None
        self.on_toggle_stroke: Callable[[], None] = lambda: None
        self._mode = None
        self._label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=12, weight="bold"),
                                   text_color=theme.color("text"), width=110, anchor="w")
        self._label.pack(side="left", padx=(14, 6))
        ctk.CTkFrame(self, width=1, fg_color=theme.color("border")).pack(side="left", fill="y", pady=6)
        self._body = ctk.CTkFrame(self, fg_color="transparent")
        self._body.pack(side="left", fill="both", expand=True, padx=8)

        # --- select: align buttons ------------------------------------------------
        self._select_opts = ctk.CTkFrame(self._body, fg_color="transparent")
        ctk.CTkLabel(self._select_opts, text="Align to canvas", text_color=theme.color("muted"),
                     font=ctk.CTkFont(size=12)).pack(side="left", padx=(0, 8))
        self.align_buttons = {}
        for mode, icon, tip in ALIGN:
            b = IconButton(self._select_opts, icons, icon, 18, tip, width=30, height=28, corner_radius=4,
                           command=lambda m=mode: self.on_align(m))
            b.pack(side="left", padx=1)
            self.align_buttons[mode] = b

        # --- draw tools: stroke toggle + width ---------------------------------------
        self._draw_opts = ctk.CTkFrame(self._body, fg_color="transparent")
        self.stroke_switch = ctk.CTkSwitch(self._draw_opts, text="Stroke", width=40, switch_width=34,
                                           font=ctk.CTkFont(size=12), progress_color=theme.color("accent"),
                                           text_color=theme.color("text"),
                                           command=lambda: self.on_toggle_stroke())
        self.stroke_switch.pack(side="left", padx=(0, 14))
        ctk.CTkLabel(self._draw_opts, text="Width", text_color=theme.color("muted"),
                     font=ctk.CTkFont(size=12)).pack(side="left", padx=(0, 6))
        self.width_slider = ctk.CTkSlider(self._draw_opts, from_=0.5, to=24, width=150, height=14,
                                          progress_color=theme.color("accent"),
                                          command=lambda v: self.on_width(round(v * 2) / 2, True))
        self.width_slider.pack(side="left")
        self.width_slider.bind("<ButtonRelease-1>", lambda e: self.on_width_end(), add="+")
        self._width_label = ctk.CTkLabel(self._draw_opts, text="", width=44, text_color=theme.color("text"),
                                         font=ctk.CTkFont(size=12))
        self._width_label.pack(side="left", padx=6)
        ctk.CTkLabel(self._draw_opts, text="Drag on the canvas to draw. Shift keeps it square / round.",
                     text_color=theme.color("muted"), font=ctk.CTkFont(size=12)).pack(side="left", padx=14)

        # --- view tools -------------------------------------------------------------------
        self._view_opts = ctk.CTkFrame(self._body, fg_color="transparent")
        for text, action in (("100%", "actual"), ("Fit", "fit"), ("Zoom in", "in"), ("Zoom out", "out")):
            ctk.CTkButton(self._view_opts, text=text, width=66, height=26, corner_radius=4,
                          fg_color=theme.color("panel_alt"), hover_color=theme.color("hover"),
                          text_color=theme.color("text"), border_width=1,
                          border_color=theme.color("border"), font=ctk.CTkFont(size=12),
                          command=lambda a=action: self.on_zoom(a)).pack(side="left", padx=2)

    @property
    def mode(self):
        return self._mode

    def set_tool(self, tool: str) -> None:
        for frame in (self._select_opts, self._draw_opts, self._view_opts):
            frame.pack_forget()
        names = {"select": "Move", "rectangle": "Rectangle", "oval": "Ellipse", "triangle": "Triangle",
                 "polygon": "Polygon", "hand": "Hand", "zoom": "Zoom"}
        self._label.configure(text=names.get(tool, tool))
        if tool == "select":
            self._mode, frame = "select", self._select_opts
        elif tool in ("hand", "zoom"):
            self._mode, frame = "view", self._view_opts
        else:
            self._mode, frame = "draw", self._draw_opts
        frame.pack(side="left", fill="y")

    def set_style(self, has_stroke: bool, width: float) -> None:
        (self.stroke_switch.select if has_stroke else self.stroke_switch.deselect)()
        self.width_slider.set(width)
        self._width_label.configure(text=f"{width:g} px")
        self.width_slider.configure(state="normal" if has_stroke else "disabled")

    def set_align_enabled(self, enabled: bool) -> None:
        for b in self.align_buttons.values():
            b.set_enabled(enabled)
