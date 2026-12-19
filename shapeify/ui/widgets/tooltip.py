"""Hover tooltips."""
from __future__ import annotations

import tkinter as tk
from typing import Optional


class Tooltip:
    def __init__(self, widget: tk.Misc, text: str, delay_ms: int = 450) -> None:
        self.widget, self.text, self.delay_ms = widget, text, delay_ms
        self._after: Optional[str] = None
        self._tip: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None) -> None:
        self._hide()
        self._after = self.widget.after(self.delay_ms, self._show)

    def _show(self) -> None:
        self._after = None
        try:
            x = self.widget.winfo_rootx() + 8
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            self._tip = tk.Toplevel(self.widget)
        except tk.TclError:  # widget already gone
            return
        self._tip.wm_overrideredirect(True)
        self._tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self._tip, text=self.text, bg="#1f2430", fg="#ffffff", padx=8, pady=4,
                 font=("TkDefaultFont", 9)).pack()

    def _hide(self, _event=None) -> None:
        try:
            if self._after is not None:
                self.widget.after_cancel(self._after)
            if self._tip is not None:
                self._tip.destroy()
        except tk.TclError:
            pass
        self._after = self._tip = None
