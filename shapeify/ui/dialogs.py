"""Dialog helpers. Messages and the color picker are custom (see
widgets/modal.py); open/save use the operating system's file dialogs."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog
from typing import Optional

from .widgets import ColorDialog, MessageDialog, NewDocumentDialog, StartDialog

_SAVE_TYPES = [("Shapeify drawing", "*.shapeify"), ("Readable JSON", "*.json"),
               ("Legacy text drawing", "*.txt")]
_OPEN_TYPES = [("Drawings", "*.shapeify *.json *.txt"), ("Shapeify drawing", "*.shapeify"),
               ("Readable JSON", "*.json"), ("Legacy text drawing", "*.txt")]


def ask_color(parent: tk.Misc, initial: Optional[str] = None) -> Optional[str]:
    """Return a colour like '#aabbcc', or None if cancelled."""
    return ColorDialog(parent, initial or "#3b82f6").show()


def ask_save_path(parent: tk.Misc, initial_name: str = "drawing.shapeify") -> Optional[str]:
    return filedialog.asksaveasfilename(
        parent=parent, title="Save drawing", initialfile=initial_name,
        filetypes=_SAVE_TYPES, defaultextension=".shapeify") or None


def ask_open_path(parent: tk.Misc) -> Optional[str]:
    return filedialog.askopenfilename(
        parent=parent, title="Open drawing", filetypes=_OPEN_TYPES) or None


def ask_save_changes(parent: tk.Misc, name: str) -> Optional[bool]:
    """Save -> True, Don't Save -> False, Cancel/close -> None."""
    return MessageDialog(
        parent, "Unsaved changes", f"Do you want to save the changes to {name}?",
        [("Cancel", None, "secondary"), ("Don't Save", False, "secondary"),
         ("Save", True, "primary")]).show()


def show_error(parent: tk.Misc, title: str, message: str) -> None:
    MessageDialog(parent, title, message, [("OK", True, "primary")]).show()


def show_info(parent: tk.Misc, title: str, message: str, mono: bool = False) -> None:
    MessageDialog(parent, title, message, [("OK", True, "primary")], mono=mono).show()


def ask_export_path(parent: tk.Misc, initial_name: str = "drawing.png") -> Optional[str]:
    return filedialog.asksaveasfilename(
        parent=parent, title="Export PNG", initialfile=initial_name,
        filetypes=[("PNG image", "*.png")], defaultextension=".png") or None


def ask_new_size(parent: tk.Misc, size=(1280, 720)):
    """(width, height) or None."""
    return NewDocumentDialog(parent, size).show()


def ask_start(parent: tk.Misc, recent, size=(1280, 720)):
    """Start screen. ("new", (w, h)), ("open", path or None), or None."""
    return StartDialog(parent, recent, size).show()


def ask_export_svg_path(parent: tk.Misc, initial_name: str = "drawing.svg") -> Optional[str]:
    return filedialog.asksaveasfilename(
        parent=parent, title="Export SVG", initialfile=initial_name,
        filetypes=[("SVG image", "*.svg")], defaultextension=".svg") or None
