"""Left toolbox: one column of tool buttons, then the fill/stroke chip."""
from __future__ import annotations

from typing import Callable, Dict, Sequence, Tuple

import customtkinter as ctk

from .. import theme
from ..icons import Icons
from .fill_stroke import FillStrokeChip
from .icon_button import IconButton

# (tool, icon, tooltip)
TOOL_SPECS: Sequence[Tuple[str, str, str]] = (
    ("select", "select", "Move / Select  (V)"),
    ("rectangle", "rectangle", "Rectangle  (R)"),
    ("oval", "oval", "Ellipse  (O)"),
    ("triangle", "triangle", "Triangle  (T)"),
    ("polygon", "polygon", "Polygon  (P)"),
    (None, None, None),
    ("hand", "hand", "Hand  (H)  - or hold Space"),
    ("zoom", "zoom", "Zoom  (Z)"),
)


class Toolbox(ctk.CTkFrame):
    def __init__(self, master, icons: Icons) -> None:
        super().__init__(master, width=52, corner_radius=0, fg_color=theme.color("panel"))
        self.pack_propagate(False)
        self.on_tool: Callable[[str], None] = lambda t: None
        self.buttons: Dict[str, IconButton] = {}
        for tool, icon, tip in TOOL_SPECS:
            if tool is None:
                ctk.CTkFrame(self, height=1, width=30, fg_color=theme.color("border")).pack(pady=6)
                continue
            b = IconButton(self, icons, icon, 20, tip, width=38, height=38, corner_radius=6,
                           command=lambda t=tool: self.on_tool(t))
            b.pack(pady=1)
            self.buttons[tool] = b
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(side="bottom", pady=(0, 10))
        self.chip = FillStrokeChip(bottom)
        self.chip.pack()
        small = ctk.CTkFrame(bottom, fg_color="transparent")
        small.pack(pady=(4, 0))
        self.swap = IconButton(small, icons, "swap", 14, "Swap fill and stroke  (X)",
                               width=22, height=22, corner_radius=4)
        self.swap.pack(side="left")
        self.reset = IconButton(small, icons, "reset", 14, "Default colors  (D)",
                                width=22, height=22, corner_radius=4)
        self.reset.pack(side="left")

    def set_tool(self, tool: str) -> None:
        for name, button in self.buttons.items():
            active = name == tool
            button.configure(fg_color=theme.color("accent") if active else "transparent",
                             hover_color=theme.color("accent_hover") if active else theme.color("hover"))
            button.set_active(active)
