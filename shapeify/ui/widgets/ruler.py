"""Horizontal / vertical rulers that follow the viewport's zoom and pan."""
from __future__ import annotations

import tkinter as tk
from typing import Optional

from .. import theme

STEPS = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000)


class Ruler(tk.Canvas):
    def __init__(self, master: tk.Misc, orientation: str, thickness: int = 22) -> None:
        horizontal = orientation == "horizontal"
        super().__init__(master, highlightthickness=0, height=thickness if horizontal else 1,
                         width=1 if horizontal else thickness)
        self.horizontal = horizontal
        self.thickness = thickness
        self._zoom, self._origin = 1.0, 0.0
        self._marker: Optional[float] = None
        self._bg, self._fg, self._line = "#2b2b2b", "#9a9a9a", "#1a1a1a"
        self._font = theme.font(8)
        self.bind("<Configure>", lambda _e: self._redraw())

    def apply_theme(self, bg: str, fg: str, line: str, accent: str) -> None:
        self._bg, self._fg, self._line, self._accent = bg, fg, line, accent
        self.configure(bg=bg)
        self._redraw()

    _accent = "#2d7ff0"

    def set_view(self, zoom: float, origin: float) -> None:
        """``origin`` is the screen position of document 0 along this axis."""
        self._zoom, self._origin = zoom, origin
        self._redraw()

    def set_marker(self, screen_pos: Optional[float]) -> None:
        """Show the pointer position (screen coords along this axis) as a line."""
        self._marker = screen_pos
        self.delete("marker")
        if screen_pos is None:
            return
        t = self.thickness
        if self.horizontal:
            self.create_line(screen_pos, 0, screen_pos, t, fill=self._accent, tags=("marker",))
        else:
            self.create_line(0, screen_pos, t, screen_pos, fill=self._accent, tags=("marker",))

    def _redraw(self) -> None:
        self.delete("all")
        length = self.winfo_width() if self.horizontal else self.winfo_height()
        if length <= 1:
            return
        t = self.thickness
        major = next((s for s in STEPS if s * self._zoom >= 60), STEPS[-1])
        minor = next((d for d in (10, 5, 2, 1) if major / d * self._zoom >= 5 and major % d == 0), 1)
        sub = major / minor
        start = int((0 - self._origin) / self._zoom // sub) * sub - sub
        end = (length - self._origin) / self._zoom + sub
        n = 0
        value = start
        while value <= end and n < 5000:
            pos = self._origin + value * self._zoom
            is_major = abs(value / major - round(value / major)) < 1e-9
            size = t * (0.85 if is_major else 0.35 if abs(value / (major / 2) - round(value / (major / 2))) > 1e-9 else 0.55)
            if self.horizontal:
                self.create_line(pos, t - size, pos, t, fill=self._fg)
                if is_major:
                    self.create_text(pos + 3, 2, text=str(int(round(value))), anchor="nw",
                                     fill=self._fg, font=self._font)
            else:
                self.create_line(t - size, pos, t, pos, fill=self._fg)
                if is_major:
                    self.create_text(1, pos + 2, text=str(int(round(value))), anchor="nw",
                                     fill=self._fg, font=self._font)
            value += sub
            n += 1
        if self.horizontal:
            self.create_line(0, t - 1, length, t - 1, fill=self._line)
        else:
            self.create_line(t - 1, 0, t - 1, length, fill=self._line)
        if self._marker is not None:
            self.set_marker(self._marker)
