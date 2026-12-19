"""Menu bar: themed label buttons that open native popup menus.

A menu is described by data (see ``MenuItem``); the app builds shortcuts from
the same specs so labels, accelerators and key bindings can't drift apart.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import customtkinter as ctk

from .. import theme


@dataclass
class MenuItem:
    label: str
    command: Optional[Callable] = None
    accel: str = ""                      # display text, e.g. "Ctrl+S"
    keys: Sequence[str] = ()             # tk sequences bound by the app
    enabled: Optional[Callable[[], bool]] = None
    checked: Optional[Callable[[], bool]] = None
    submenu: Optional[Sequence["MenuItem"]] = None
    separator: bool = False
    id: str = ""


SEP = MenuItem("", separator=True)


class MenuBar(ctk.CTkFrame):
    def __init__(self, master) -> None:
        super().__init__(master, height=28, corner_radius=0, fg_color=theme.color("bg"))
        self._menus: Dict[str, Sequence[MenuItem]] = {}
        self._buttons: Dict[str, ctk.CTkButton] = {}
        self._open: Optional[str] = None
        self._popup: Optional[tk.Menu] = None
        self.right = ctk.CTkFrame(self, fg_color="transparent", width=1, height=1)
        self.right.pack(side="right", padx=6)

    @property
    def titles(self) -> List[str]:
        return list(self._menus)

    def add_menu(self, title: str, items: Sequence[MenuItem]) -> None:
        self._menus[title] = items
        button = ctk.CTkButton(self, text=title, width=0, height=24, corner_radius=4,
                               fg_color="transparent", hover_color=theme.color("hover"),
                               text_color=theme.color("text"), font=ctk.CTkFont(size=12),
                               command=lambda t=title: self.open(t))
        button.pack(side="left", padx=(6 if len(self._menus) == 1 else 0, 0), pady=2)
        button.bind("<Enter>", lambda e, t=title: self._hover(t), add="+")
        self._buttons[title] = button

    def _hover(self, title: str) -> None:
        if self._open is not None and self._open != title:
            self.open(title)

    def build_menu(self, parent: tk.Misc, items: Sequence[MenuItem]) -> tk.Menu:
        dark = theme.is_dark()
        menu = tk.Menu(parent, tearoff=0, bd=0, relief="flat", activeborderwidth=0,
                       bg=theme.resolve("panel"), fg=theme.resolve("text"),
                       activebackground=theme.resolve("accent"), activeforeground="#ffffff",
                       disabledforeground=theme.resolve("muted"), font=theme.font(10))
        for item in items:
            if item.separator:
                menu.add_separator()
            elif item.submenu is not None:
                menu.add_cascade(label=item.label, menu=self.build_menu(menu, item.submenu))
            else:
                enabled = item.enabled is None or item.enabled()
                label = item.label
                if item.checked is not None:
                    label = ("\u2713  " if item.checked() else "     ") + label
                menu.add_command(label=label, accelerator=item.accel, command=item.command,
                                 state="normal" if enabled else "disabled")
        return menu

    def open(self, title: str) -> None:
        """Pop up a menu under its title (items are evaluated now, so enabled
        and checked states are current)."""
        button = self._buttons[title]
        self._open = title
        button.configure(fg_color=theme.color("active"))
        self._popup = self.build_menu(self, self._menus[title])
        x, y = button.winfo_rootx(), button.winfo_rooty() + button.winfo_height()
        try:
            self._popup.tk_popup(x, y)
        finally:
            self._popup.grab_release()
            self._open = None
            button.configure(fg_color="transparent")

    def menu_for(self, title: str) -> tk.Menu:
        """A freshly built menu, for tests."""
        return self.build_menu(self, self._menus[title])
