"""A flat button showing an icon, with enabled/active looks."""
from __future__ import annotations

from typing import Callable, Optional

import customtkinter as ctk

from .. import theme
from ..icons import Icons
from .tooltip import Tooltip

DISABLED_INK = "#8b92a1"


class IconButton(ctk.CTkButton):
    def __init__(self, master, icons: Icons, icon: str, size: int = 20,
                 tooltip: Optional[str] = None, command: Optional[Callable] = None,
                 text: str = "", **kwargs) -> None:
        kwargs.setdefault("fg_color", "transparent")
        kwargs.setdefault("hover_color", theme.color("hover"))
        kwargs.setdefault("text_color", theme.color("text"))
        kwargs.setdefault("corner_radius", 8)
        self._ib_icons, self._ib_icon, self._ib_size = icons, icon, size
        self._ib_on, self._ib_active = True, False
        super().__init__(master, text=text, image=icons.get(icon, size), command=command, **kwargs)
        if tooltip:
            Tooltip(self, tooltip)

    def _ib_refresh(self) -> None:
        icons, name, size = self._ib_icons, self._ib_icon, self._ib_size
        if not self._ib_on:
            image = icons.get(name, size, DISABLED_INK, 0.5)
        elif self._ib_active:
            image = icons.get(name, size, theme.ON_ACCENT)
        else:
            image = icons.get(name, size)
        self.configure(image=image)

    def set_enabled(self, enabled: bool) -> None:
        if enabled != self._ib_on:
            self._ib_on = enabled
            self.configure(state="normal" if enabled else "disabled")
            self._ib_refresh()

    def set_active(self, active: bool) -> None:
        """Highlight as the selected/on button."""
        if active != self._ib_active:
            self._ib_active = active
            self._ib_refresh()

    def set_icon(self, icon: str) -> None:
        self._ib_icon = icon
        self._ib_refresh()
