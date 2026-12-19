"""A group of panels behind a row of tabs (like Photoshop's panel docks)."""
from __future__ import annotations

from typing import Dict, Optional

import customtkinter as ctk

from .. import theme


class TabGroup(ctk.CTkFrame):
    def __init__(self, master, **kwargs) -> None:
        super().__init__(master, fg_color=theme.color("panel"), corner_radius=0, **kwargs)
        self._strip = ctk.CTkFrame(self, height=28, corner_radius=0, fg_color=theme.color("panel_alt"))
        self._strip.pack(fill="x")
        self._body = ctk.CTkFrame(self, corner_radius=0, fg_color=theme.color("panel"))
        self._body.pack(fill="both", expand=True)
        self._tabs: Dict[str, ctk.CTkButton] = {}
        self._pages: Dict[str, ctk.CTkBaseClass] = {}
        self.current: Optional[str] = None

    @property
    def body(self) -> ctk.CTkFrame:
        return self._body

    def add(self, name: str, page) -> None:
        """``page`` must have been created with ``self.body`` as its parent."""
        button = ctk.CTkButton(self._strip, text=name, width=84, height=28, corner_radius=0,
                               fg_color="transparent", hover_color=theme.color("hover"),
                               text_color=theme.color("muted"), font=ctk.CTkFont(size=12),
                               command=lambda n=name: self.show(n))
        button.pack(side="left")
        self._tabs[name], self._pages[name] = button, page
        if self.current is None:
            self.show(name)

    def show(self, name: str) -> None:
        for n, page in self._pages.items():
            page.pack_forget()
            self._tabs[n].configure(text_color=theme.color("muted"), fg_color="transparent")
        self._pages[name].pack(fill="both", expand=True)
        self._tabs[name].configure(text_color=theme.color("text"), fg_color=theme.color("panel"))
        self.current = name
