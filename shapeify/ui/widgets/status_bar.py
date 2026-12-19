"""Bottom status bar: zoom controls, document size, hint, pointer position."""
from __future__ import annotations

from typing import Callable, Optional

import customtkinter as ctk

from .. import theme
from ..icons import Icons
from .icon_button import IconButton


class StatusBar(ctk.CTkFrame):
    def __init__(self, master, icons: Icons) -> None:
        super().__init__(master, height=26, corner_radius=0, fg_color=theme.color("bg"))
        self.on_zoom: Callable[[str], None] = lambda a: None
        font = ctk.CTkFont(size=11)
        muted = theme.color("muted")
        self._zoom_out = IconButton(self, icons, "minus", 12, "Zoom out  (Ctrl+-)", width=22, height=20,
                                    corner_radius=4, command=lambda: self.on_zoom("out"))
        self._zoom_out.pack(side="left", padx=(8, 0))
        self._zoom = ctk.CTkButton(self, text="100%", width=52, height=20, corner_radius=4,
                                   fg_color="transparent", hover_color=theme.color("hover"),
                                   text_color=theme.color("text"), font=font,
                                   command=lambda: self.on_zoom("actual"))
        self._zoom.pack(side="left")
        self._zoom_in = IconButton(self, icons, "plus", 12, "Zoom in  (Ctrl+=)", width=22, height=20,
                                   corner_radius=4, command=lambda: self.on_zoom("in"))
        self._zoom_in.pack(side="left")
        ctk.CTkButton(self, text="Fit", width=34, height=20, corner_radius=4, fg_color="transparent",
                      hover_color=theme.color("hover"), text_color=theme.color("text"), font=font,
                      command=lambda: self.on_zoom("fit")).pack(side="left", padx=(2, 12))
        self._info = ctk.CTkLabel(self, text="", anchor="w", font=font, text_color=muted)
        self._info.pack(side="left")
        self._position = ctk.CTkLabel(self, text="", anchor="e", width=90, font=font, text_color=muted)
        self._position.pack(side="right", padx=(0, 12))
        self._message = ctk.CTkLabel(self, text="", anchor="e", font=font, text_color=muted)
        self._message.pack(side="right", padx=12)
        self._base = ""
        self._flash_job: Optional[str] = None

    def destroy(self) -> None:
        if self._flash_job is not None:
            try:
                self.after_cancel(self._flash_job)
            except Exception:
                pass
            self._flash_job = None
        super().destroy()

    @property
    def message(self) -> str:
        return self._message.cget("text")

    @property
    def zoom_text(self) -> str:
        return self._zoom.cget("text")

    def set_zoom(self, zoom: float) -> None:
        self._zoom.configure(text=f"{zoom * 100:.0f}%")

    def set_message(self, text: str) -> None:
        self._base = text
        if self._flash_job is None:
            self._message.configure(text=text, text_color=theme.color("muted"))

    def flash(self, text: str, ms: int = 2500) -> None:
        if self._flash_job is not None:
            self.after_cancel(self._flash_job)
        self._message.configure(text=text, text_color=theme.color("accent"))
        self._flash_job = self.after(ms, self._end_flash)

    def _end_flash(self) -> None:
        self._flash_job = None
        self._message.configure(text=self._base, text_color=theme.color("muted"))

    def set_info(self, text: str) -> None:
        self._info.configure(text=text)

    def set_position(self, x: Optional[float], y: Optional[float]) -> None:
        self._position.configure(text="" if x is None else f"{int(x)}, {int(y)} px")
