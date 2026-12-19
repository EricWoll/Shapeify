"""Properties panel: name, visibility/lock, position & size, style of the selected layer."""
from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

import customtkinter as ctk

from .. import theme
from ..icons import Icons
from .icon_button import IconButton


class PropertiesPanel(ctk.CTkFrame):
    def __init__(self, master, icons: Icons) -> None:
        super().__init__(master, fg_color=theme.color("panel"), corner_radius=0)
        self.on_rename: Callable[[str], None] = lambda n: None
        self.on_bounds: Callable[[float, float, float, float], None] = lambda *a: None
        self.on_visible: Callable[[], None] = lambda: None
        self.on_lock: Callable[[], None] = lambda: None
        self.on_pick_color: Callable[[str], None] = lambda t: None
        self.on_width: Callable[[float, bool], None] = lambda w, l: None
        self.on_width_end: Callable[[], None] = lambda: None
        self._icons = icons
        small = ctk.CTkFont(size=11)
        muted = theme.color("muted")

        self._empty = ctk.CTkLabel(self, text="Select a layer to edit its properties.",
                                   text_color=muted, font=small, wraplength=200)
        self._form = ctk.CTkFrame(self, fg_color="transparent")

        head = ctk.CTkFrame(self._form, fg_color="transparent")
        head.pack(fill="x", padx=10, pady=(10, 6))
        self._name_var = tk.StringVar()
        self._name = ctk.CTkEntry(head, textvariable=self._name_var, height=26, corner_radius=4,
                                  fg_color=theme.color("well"), border_color=theme.color("border"))
        self._name.pack(side="left", fill="x", expand=True)
        self._name.bind("<Return>", lambda e: self._commit_name())
        self._name.bind("<FocusOut>", lambda e: self._commit_name())
        self.vis_btn = IconButton(head, icons, "eye", 16, "Show / hide layer", width=28, height=26,
                                  corner_radius=4, command=lambda: self.on_visible())
        self.vis_btn.pack(side="left", padx=(6, 0))
        self.lock_btn = IconButton(head, icons, "unlock", 16, "Lock / unlock layer", width=28, height=26,
                                   corner_radius=4, command=lambda: self.on_lock())
        self.lock_btn.pack(side="left")

        grid = ctk.CTkFrame(self._form, fg_color="transparent")
        grid.pack(fill="x", padx=10, pady=4)
        self._vars, self._entries = {}, {}
        for i, (key, text) in enumerate((("x", "X"), ("y", "Y"), ("w", "W"), ("h", "H"))):
            r, c = divmod(i, 2)
            ctk.CTkLabel(grid, text=text, width=16, text_color=muted, font=small).grid(row=r, column=c * 3, pady=2)
            var = tk.StringVar()
            entry = ctk.CTkEntry(grid, textvariable=var, width=62, height=24, corner_radius=4,
                                 fg_color=theme.color("well"), border_color=theme.color("border"),
                                 font=small)
            entry.grid(row=r, column=c * 3 + 1, padx=(2, 4))
            ctk.CTkLabel(grid, text="px", width=14, text_color=muted, font=small).grid(row=r, column=c * 3 + 2)
            entry.bind("<Return>", lambda e: self._commit_bounds())
            entry.bind("<FocusOut>", lambda e: self._commit_bounds())
            self._vars[key], self._entries[key] = var, entry

        style = ctk.CTkFrame(self._form, fg_color="transparent")
        style.pack(fill="x", padx=10, pady=(10, 4))
        self._chips = {}
        for target, text in (("fill", "Fill"), ("stroke", "Stroke")):
            col = ctk.CTkFrame(style, fg_color="transparent")
            col.pack(side="left", padx=(0, 16))
            ctk.CTkLabel(col, text=text, text_color=muted, font=small).pack(anchor="w")
            chip = tk.Canvas(col, width=54, height=22, highlightthickness=0, bd=0, cursor="hand2")
            chip.pack()
            chip.bind("<Button-1>", lambda e, t=target: self.on_pick_color(t))
            self._chips[target] = chip
        wrow = ctk.CTkFrame(self._form, fg_color="transparent")
        wrow.pack(fill="x", padx=10, pady=(6, 10))
        ctk.CTkLabel(wrow, text="Stroke width", text_color=muted, font=small).pack(side="left")
        self._wlabel = ctk.CTkLabel(wrow, text="", width=40, text_color=theme.color("text"), font=small)
        self._wlabel.pack(side="right")
        self._wslider = ctk.CTkSlider(wrow, from_=0.5, to=24, height=14, width=90,
                                      progress_color=theme.color("accent"),
                                      command=lambda v: self.on_width(round(v * 2) / 2, True))
        self._wslider.pack(side="right", padx=6)
        self._wslider.bind("<ButtonRelease-1>", lambda e: self.on_width_end(), add="+")
        self._shape = None
        self.show(None)

    @property
    def showing_form(self) -> bool:
        return bool(self._form.winfo_manager())

    def show(self, shape) -> None:
        """Show ``shape`` (a core Shape) or the empty message for None."""
        self._shape = shape
        if shape is None:
            self._form.pack_forget()
            self._empty.pack(pady=24, padx=10)
            return
        self._empty.pack_forget()
        self._form.pack(fill="both", expand=True)
        if self.focus_get() is not self._name._entry:
            self._name_var.set(shape.name)
        x1, y1, x2, y2 = shape.bbox()
        for key, value in zip("xywh", (x1, y1, x2 - x1, y2 - y1)):
            if self.focus_get() is not self._entries[key]._entry:
                self._vars[key].set(f"{value:.0f}")
        self.vis_btn.set_icon("eye" if shape.visible else "eye_off")
        self.lock_btn.set_icon("lock" if shape.locked else "unlock")
        for target, color in (("fill", shape.fill), ("stroke", shape.outline)):
            chip = self._chips[target]
            chip.delete("all")
            chip.configure(bg=theme.resolve("panel"))
            edge = theme.resolve("border")
            if color:
                chip.create_rectangle(1, 1, 53, 21, fill=color, outline=edge)
            else:
                chip.create_rectangle(1, 1, 53, 21, fill=theme.resolve("well"), outline=edge)
                chip.create_line(4, 19, 50, 3, fill=theme.resolve("danger"), width=2)
        self._wslider.set(shape.stroke_width)
        self._wlabel.configure(text=f"{shape.stroke_width:g} px")
        state = "normal" if not shape.locked else "disabled"
        for entry in self._entries.values():
            entry.configure(state=state)

    def _commit_name(self) -> None:
        if self._shape is not None and self._name_var.get().strip() and \
                self._name_var.get().strip() != self._shape.name:
            self.on_rename(self._name_var.get().strip())

    def _commit_bounds(self) -> None:
        if self._shape is None:
            return
        try:
            x, y, w, h = (float(self._vars[k].get()) for k in "xywh")
        except ValueError:
            self.show(self._shape)
            return
        x1, y1, x2, y2 = self._shape.bbox()
        if (round(x), round(y), round(w), round(h)) != (round(x1), round(y1), round(x2 - x1), round(y2 - y1)):
            self.on_bounds(x, y, w, h)
