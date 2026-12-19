"""Document tab strip above the canvas: file name, modified dot."""
from __future__ import annotations

import customtkinter as ctk

from .. import theme


class DocTab(ctk.CTkFrame):
    def __init__(self, master) -> None:
        super().__init__(master, height=30, corner_radius=0, fg_color=theme.color("panel_alt"))
        self.pack_propagate(False)
        self._tab = ctk.CTkLabel(self, text="", anchor="w", height=30, corner_radius=0, padx=14,
                                 fg_color=theme.color("workspace"), text_color=theme.color("text"),
                                 font=ctk.CTkFont(size=12))
        self._tab.pack(side="left", padx=(8, 0))

    @property
    def text(self) -> str:
        return self._tab.cget("text")

    def set_document(self, name: str, modified: bool, size: tuple, zoom: float) -> None:
        dot = "  \u25cf" if modified else ""
        self._tab.configure(text=f"{name}{dot}   @ {zoom * 100:.0f}%  ({size[0]} \u00d7 {size[1]})")
