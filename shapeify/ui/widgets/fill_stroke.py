"""Photoshop-style foreground/background chip: two overlapped squares (fill in
front-left, stroke behind-right). Click picks which one is being edited;
double-click asks for the full color dialog."""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from .. import theme

FILL, STROKE = "fill", "stroke"


class FillStrokeChip(tk.Canvas):
    def __init__(self, master: tk.Misc, size: int = 44) -> None:
        super().__init__(master, width=size, height=size, highlightthickness=0, bd=0)
        self.size = size
        self.fill, self.stroke, self.target = "#3b82f6", "", FILL
        self.on_target: Callable[[str], None] = lambda t: None
        self.on_open: Callable[[str], None] = lambda t: None
        self.bind("<Button-1>", self._click)
        self.bind("<Double-Button-1>", self._double)
        self.refresh()

    def set_colors(self, fill: str, stroke: str) -> None:
        self.fill, self.stroke = fill, stroke
        self.refresh()

    def set_target(self, target: str) -> None:
        self.target = target
        self.refresh()

    def _boxes(self):
        s = self.size
        b = int(s * 0.58)
        return (0, 0, b, b), (s - b, s - b, s, s)       # fill box, stroke box

    def refresh(self) -> None:
        self.delete("all")
        self.configure(bg=theme.resolve("panel"))
        fb, sb = self._boxes()
        edge, accent = theme.resolve("border"), theme.resolve("accent")
        # stroke (behind): a ring so "no stroke" and "color" are distinguishable
        x1, y1, x2, y2 = sb
        inner = 6
        if self.stroke:
            self.create_rectangle(x1, y1, x2, y2, fill=self.stroke, outline=edge)
            self.create_rectangle(x1 + inner, y1 + inner, x2 - inner, y2 - inner,
                                  fill=theme.resolve("panel"), outline=edge)
        else:
            self.create_rectangle(x1, y1, x2, y2, fill=theme.resolve("well"), outline=edge)
            self.create_line(x1 + 2, y2 - 2, x2 - 2, y1 + 2, fill=theme.resolve("danger"), width=2)
        self.create_rectangle(*fb, fill=self.fill, outline=edge)
        box = fb if self.target == FILL else sb
        self.create_rectangle(box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1,
                              outline=accent, width=2)

    def _hit(self, x: float, y: float) -> str:
        fb, _ = self._boxes()
        return FILL if fb[0] <= x <= fb[2] and fb[1] <= y <= fb[3] else STROKE

    def _click(self, event: tk.Event) -> None:
        self.on_target(self._hit(event.x, event.y))

    def _double(self, event: tk.Event) -> None:
        self.on_open(self._hit(event.x, event.y))
