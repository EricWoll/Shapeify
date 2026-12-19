"""Swatch grid: preset colors plus recently used ones."""
from __future__ import annotations

import tkinter as tk
from typing import Callable, Sequence

import customtkinter as ctk

from .. import theme

PRESETS = (
    "#000000", "#404040", "#808080", "#bfbfbf", "#ffffff", "#7f1d1d", "#dc2626", "#f97316",
    "#facc15", "#84cc16", "#16a34a", "#0d9488", "#06b6d4", "#3b82f6", "#1d4ed8", "#6d28d9",
    "#a855f7", "#ec4899", "#f43f5e", "#78350f", "#a16207", "#d6b98c", "#fde68a", "#bbf7d0",
    "#a5f3fc", "#bfdbfe", "#ddd6fe", "#fbcfe8",
)
CELL, GAP, COLS = 20, 4, 9


class _Grid(tk.Canvas):
    def __init__(self, master, on_pick):
        super().__init__(master, highlightthickness=0, bd=0)
        self._colors: Sequence[str] = ()
        self._on_pick = on_pick
        self.bind("<Button-1>", self._click)

    def set_colors(self, colors: Sequence[str]) -> None:
        self._colors = tuple(colors)
        self.refresh()

    def refresh(self) -> None:
        self.delete("all")
        self.configure(bg=theme.resolve("panel"))
        rows = max(1, -(-len(self._colors) // COLS)) if self._colors else 1
        self.configure(width=COLS * (CELL + GAP) - GAP, height=rows * (CELL + GAP) - GAP)
        edge = theme.resolve("border")
        for i, color in enumerate(self._colors):
            x, y = (i % COLS) * (CELL + GAP), (i // COLS) * (CELL + GAP)
            self.create_rectangle(x, y, x + CELL, y + CELL, fill=color, outline=edge)

    def _click(self, event):
        col, row = event.x // (CELL + GAP), event.y // (CELL + GAP)
        i = row * COLS + col
        if col < COLS and 0 <= i < len(self._colors):
            self._on_pick(self._colors[i])


class SwatchesPanel(ctk.CTkFrame):
    def __init__(self, master, on_pick: Callable[[str], None]) -> None:
        super().__init__(master, fg_color="transparent")
        small = ctk.CTkFont(size=11)
        ctk.CTkLabel(self, text="Recent", anchor="w", font=small,
                     text_color=theme.color("muted")).pack(fill="x", padx=12, pady=(10, 4))
        self._recent = _Grid(self, on_pick)
        self._recent.pack(anchor="w", padx=12)
        ctk.CTkLabel(self, text="Presets", anchor="w", font=small,
                     text_color=theme.color("muted")).pack(fill="x", padx=12, pady=(12, 4))
        self._presets = _Grid(self, on_pick)
        self._presets.pack(anchor="w", padx=12, pady=(0, 10))
        self._presets.set_colors(PRESETS)
        self._recent_colors: Sequence[str] = ()

    def set_recent(self, colors: Sequence[str]) -> None:
        self._recent_colors = tuple(colors)
        self._recent.set_colors(colors)

    @property
    def recent_colors(self) -> Sequence[str]:
        return self._recent_colors

    def refresh_theme(self) -> None:
        self._recent.refresh()
        self._presets.refresh()
