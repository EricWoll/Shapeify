"""Modal dialogs in the app's style: message box and color picker."""
from __future__ import annotations

import re
import tkinter as tk
from typing import List, Optional, Sequence, Tuple

import customtkinter as ctk

from .. import theme

# (button text, value returned, style: 'primary' | 'secondary' | 'danger')
ButtonSpec = Tuple[str, object, str]


class ModalDialog(ctk.CTkToplevel):
    """A centred, non-resizable dialog. Call :meth:`show` to run it; it
    returns ``self.result`` (None if the dialog was dismissed)."""

    def __init__(self, parent: tk.Misc, title: str, width: int, height: int) -> None:
        super().__init__(parent, fg_color=theme.color("panel"))
        self.title(title)
        self.resizable(False, False)
        self.result = None
        self._parent = parent
        parent.update_idletasks()
        if parent.winfo_viewable():
            self.transient(parent)
            x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
            y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 3)
        else:                       # parent hidden (start screen at launch): centre on the screen
            x = max(0, (self.winfo_screenwidth() - width) // 2)
            y = max(0, (self.winfo_screenheight() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _e: self.cancel())

    def finish(self, result) -> None:
        self.result = result
        self.grab_release()
        self.destroy()

    def cancel(self) -> None:
        self.finish(None)

    def show(self):
        self.wait_visibility()
        self.grab_set()
        self.focus_set()
        self.wait_window(self)
        return self.result

    def add_buttons(self, specs: Sequence[ButtonSpec]) -> None:
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(side="bottom", fill="x", padx=20, pady=(0, 18))
        for text, value, style in reversed(list(specs)):
            primary = style in ("primary", "danger")
            ctk.CTkButton(
                row, text=text, width=96, height=34, corner_radius=8,
                fg_color=theme.color("danger" if style == "danger" else "accent") if primary else "transparent",
                hover_color=theme.color("accent_hover") if primary else theme.color("hover"),
                text_color=theme.ON_ACCENT if primary else theme.color("text"),
                border_width=0 if primary else 1, border_color=theme.color("border"),
                command=lambda v=value: self.finish(v)).pack(side="right", padx=(8, 0))


class MessageDialog(ModalDialog):
    def __init__(self, parent: tk.Misc, title: str, message: str,
                 buttons: Sequence[ButtonSpec], mono: bool = False) -> None:
        lines = message.count("\n") + 1
        if mono:
            super().__init__(parent, title, 560, 60 + 21 * lines + 90)
        else:
            lines += len(message) // 46
            super().__init__(parent, title, 420, 120 + 20 * lines)
        self.add_buttons(buttons)
        if mono:
            box = ctk.CTkTextbox(self, fg_color=theme.color("well"), corner_radius=10,
                                 text_color=theme.color("text"), font=("Courier", 12),
                                 wrap="none")
            box.pack(fill="both", expand=True, padx=20, pady=(20, 14))
            box.insert("1.0", message)
            box.configure(state="disabled")
        else:
            ctk.CTkLabel(self, text=message, wraplength=370, justify="left", anchor="w",
                         text_color=theme.color("text"),
                         font=ctk.CTkFont(size=13)).pack(fill="both", expand=True, padx=24,
                                                         pady=(24, 12))


_HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def parse_hex(text: str) -> Optional[Tuple[int, int, int]]:
    """'#abc', 'aabbcc', ... -> (r, g, b), or None if not a color."""
    m = _HEX.match(text.strip())
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


class ColorDialog(ModalDialog):
    """Pick any color with R/G/B sliders or a hex code."""

    def __init__(self, parent: tk.Misc, initial: str = "#3b82f6") -> None:
        super().__init__(parent, "Choose a color", 360, 380)
        self._rgb: List[int] = list(parse_hex(initial) or (59, 130, 246))
        self.add_buttons([("Cancel", None, "secondary"), ("Select", "ok", "primary")])

        self._preview = ctk.CTkFrame(self, height=76, corner_radius=12, border_width=1,
                                     border_color=theme.color("border"))
        self._preview.pack(fill="x", padx=24, pady=(24, 14))

        self._sliders: List[ctk.CTkSlider] = []
        self._value_labels: List[ctk.CTkLabel] = []
        for i, name in enumerate("RGB"):
            row = ctk.CTkFrame(self, fg_color="transparent")
            row.pack(fill="x", padx=24, pady=3)
            ctk.CTkLabel(row, text=name, width=16, text_color=theme.color("muted")).pack(side="left")
            slider = ctk.CTkSlider(row, from_=0, to=255, number_of_steps=255,
                                   progress_color=theme.color("accent"),
                                   command=lambda v, i=i: self._on_slider(i, v))
            slider.pack(side="left", fill="x", expand=True, padx=8)
            label = ctk.CTkLabel(row, text="0", width=32, anchor="e", text_color=theme.color("text"))
            label.pack(side="left")
            self._sliders.append(slider)
            self._value_labels.append(label)

        hex_row = ctk.CTkFrame(self, fg_color="transparent")
        hex_row.pack(fill="x", padx=24, pady=(10, 0))
        ctk.CTkLabel(hex_row, text="Hex", width=40, anchor="w",
                     text_color=theme.color("muted")).pack(side="left")
        self._hex_var = tk.StringVar()
        self._hex_entry = ctk.CTkEntry(hex_row, textvariable=self._hex_var, width=110)
        self._hex_entry.pack(side="left")
        self._hex_entry.bind("<Return>", lambda _e: self._on_hex())
        self._hex_entry.bind("<FocusOut>", lambda _e: self._on_hex())
        self._sync()

    @property
    def color(self) -> str:
        return "#%02x%02x%02x" % tuple(self._rgb)

    def _sync(self) -> None:
        for slider, label, value in zip(self._sliders, self._value_labels, self._rgb):
            slider.set(value)
            label.configure(text=str(value))
        self._hex_var.set(self.color.upper())
        self._preview.configure(fg_color=self.color)

    def _on_slider(self, index: int, value: float) -> None:
        self._rgb[index] = int(round(value))
        self._sync()

    def _on_hex(self) -> None:
        rgb = parse_hex(self._hex_var.get())
        if rgb:
            self._rgb = list(rgb)
        self._sync()  # invalid text snaps back to the current color

    def finish(self, result) -> None:
        super().finish(self.color if result == "ok" else None)


PRESETS = (("Web 1280 \u00d7 720", 1280, 720), ("HD 1920 \u00d7 1080", 1920, 1080),
           ("Square 1024 \u00d7 1024", 1024, 1024), ("Classic 800 \u00d7 600", 800, 600),
           ("Icon 512 \u00d7 512", 512, 512))


class NewDocumentDialog(ModalDialog):
    """Pick a canvas size. Result: (width, height) or None."""

    def __init__(self, parent: tk.Misc, size=(1280, 720)) -> None:
        super().__init__(parent, "New document", 380, 330)
        self.add_buttons([("Cancel", None, "secondary"), ("Create", "ok", "primary")])
        ctk.CTkLabel(self, text="Preset", anchor="w", text_color=theme.color("muted")).pack(
            fill="x", padx=24, pady=(22, 2))
        self._preset = ctk.CTkOptionMenu(self, values=[p[0] for p in PRESETS] + ["Custom"],
                                         command=self._on_preset, fg_color=theme.color("well"),
                                         button_color=theme.color("active"),
                                         text_color=theme.color("text"))
        self._preset.pack(fill="x", padx=24)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=24, pady=16)
        self._wvar, self._hvar = tk.StringVar(value=str(size[0])), tk.StringVar(value=str(size[1]))
        for text, var in (("Width", self._wvar), ("Height", self._hvar)):
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", expand=True, fill="x", padx=(0, 10))
            ctk.CTkLabel(col, text=text + " (px)", anchor="w",
                         text_color=theme.color("muted")).pack(fill="x")
            entry = ctk.CTkEntry(col, textvariable=var, fg_color=theme.color("well"),
                                 border_color=theme.color("border"))
            entry.pack(fill="x")
            entry.bind("<Key>", lambda e: self._preset.set("Custom"), add="+")
        self._error = ctk.CTkLabel(self, text="", anchor="w", text_color=theme.color("danger"))
        self._error.pack(fill="x", padx=24)
        self._preset.set("Custom")
        for name, w, h in PRESETS:
            if (w, h) == tuple(size):
                self._preset.set(name)

    def _on_preset(self, name: str) -> None:
        for label, w, h in PRESETS:
            if label == name:
                self._wvar.set(str(w))
                self._hvar.set(str(h))

    def finish(self, result) -> None:
        if result == "ok":
            from ...core.storage import MAX_SIZE
            try:
                w, h = int(self._wvar.get()), int(self._hvar.get())
            except ValueError:
                self._error.configure(text="Enter whole numbers.")
                return
            if not (1 <= w <= MAX_SIZE and 1 <= h <= MAX_SIZE):
                self._error.configure(text=f"Sizes must be between 1 and {MAX_SIZE}.")
                return
            result = (w, h)
        super().finish(result)


class StartDialog(ModalDialog):
    """The start screen (like Photoshop / Krita): create a new document, open a
    file, or pick a recent one. Result: ("new", (w, h)), ("open", path or None)
    where None means "show the file browser", or None to just start empty."""

    def __init__(self, parent: tk.Misc, recent: Sequence[str], size=(1280, 720)) -> None:
        super().__init__(parent, "Welcome to Shapeify", 760, 470)
        import os
        small = ctk.CTkFont(size=12)
        muted = theme.color("muted")
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(24, 12), pady=20)
        ctk.CTkLabel(left, text="Create new", anchor="w",
                     font=ctk.CTkFont(size=18, weight="bold"), text_color=theme.color("text")).pack(fill="x")
        ctk.CTkLabel(left, text="Preset", anchor="w", font=small, text_color=muted).pack(fill="x", pady=(16, 2))
        self._preset = ctk.CTkOptionMenu(left, values=[p[0] for p in PRESETS] + ["Custom"],
                                         command=self._on_preset, fg_color=theme.color("well"),
                                         button_color=theme.color("active"), text_color=theme.color("text"))
        self._preset.pack(fill="x")
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=14)
        self._wvar, self._hvar = tk.StringVar(value=str(size[0])), tk.StringVar(value=str(size[1]))
        for text, var in (("Width (px)", self._wvar), ("Height (px)", self._hvar)):
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", expand=True, fill="x", padx=(0, 8))
            ctk.CTkLabel(col, text=text, anchor="w", font=small, text_color=muted).pack(fill="x")
            entry = ctk.CTkEntry(col, textvariable=var, fg_color=theme.color("well"),
                                 border_color=theme.color("border"))
            entry.pack(fill="x")
            entry.bind("<Key>", lambda e: self._preset.set("Custom"), add="+")
            entry.bind("<Return>", lambda e: self.finish("create"))
        self._error = ctk.CTkLabel(left, text="", anchor="w", font=small, text_color=theme.color("danger"))
        self._error.pack(fill="x")
        ctk.CTkButton(left, text="Create", height=36, corner_radius=8, fg_color=theme.color("accent"),
                      hover_color=theme.color("accent_hover"), text_color=theme.ON_ACCENT,
                      command=lambda: self.finish("create")).pack(fill="x", pady=(8, 0))
        self._preset.set("Custom")
        for name, w, h in PRESETS:
            if (w, h) == tuple(size):
                self._preset.set(name)

        ctk.CTkFrame(self, width=1, fg_color=theme.color("border")).grid(row=0, column=1, sticky="ns", pady=20)

        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=0, column=2, sticky="nsew", padx=(12, 24), pady=20)
        ctk.CTkLabel(right, text="Open", anchor="w", font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=theme.color("text")).pack(fill="x")
        ctk.CTkButton(right, text="Open file...", height=36, corner_radius=8, fg_color="transparent",
                      hover_color=theme.color("hover"), text_color=theme.color("text"), border_width=1,
                      border_color=theme.color("border"),
                      command=lambda: self.finish(("open", None))).pack(fill="x", pady=(16, 14))
        ctk.CTkLabel(right, text="Recent", anchor="w", font=small, text_color=muted).pack(fill="x")
        box = ctk.CTkScrollableFrame(right, fg_color=theme.color("well"), corner_radius=6)
        box.pack(fill="both", expand=True, pady=(4, 0))
        if not recent:
            ctk.CTkLabel(box, text="No recent files yet.", text_color=muted, font=small).pack(pady=16)
        for path in recent:
            ctk.CTkButton(box, text=os.path.basename(path) + "\n" + _short_dir(os.path.dirname(path)),
                          anchor="w", height=44, corner_radius=4, fg_color="transparent",
                          hover_color=theme.color("hover"), text_color=theme.color("text"),
                          font=small, command=lambda p=path: self.finish(("open", p))).pack(fill="x")
        ctk.CTkButton(self, text="Start with an empty canvas", fg_color="transparent", width=0,
                      hover_color=theme.color("hover"), text_color=muted, font=small,
                      command=lambda: self.finish(("new", tuple(size)))).grid(row=1, column=0, columnspan=3, pady=(0, 14))

    def _on_preset(self, name: str) -> None:
        for label, w, h in PRESETS:
            if label == name:
                self._wvar.set(str(w))
                self._hvar.set(str(h))

    def finish(self, result) -> None:
        if result == "create":
            from ...core.storage import MAX_SIZE
            try:
                w, h = int(self._wvar.get()), int(self._hvar.get())
            except ValueError:
                self._error.configure(text="Enter whole numbers.")
                return
            if not (1 <= w <= MAX_SIZE and 1 <= h <= MAX_SIZE):
                self._error.configure(text=f"Sizes must be between 1 and {MAX_SIZE}.")
                return
            result = ("new", (w, h))
        super().finish(result)


def _short_dir(directory: str, limit: int = 38) -> str:
    return directory if len(directory) <= limit else "\u2026" + directory[-(limit - 1):]
