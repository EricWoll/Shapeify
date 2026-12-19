"""Colors and fonts. Dark by default (Photoshop/Krita style), with a light option.

Each color is a (light, dark) pair. customtkinter widgets accept these pairs
directly and switch automatically; plain tk widgets use :func:`resolve`.
"""
from __future__ import annotations

import tkinter.font as tkfont

import customtkinter as ctk

COLORS = {
    "bg":           ("#d9d9d9", "#282828"),   # window / menu bar
    "panel":        ("#efefef", "#323232"),   # docks, toolbox, options bar
    "panel_alt":    ("#e2e2e2", "#2b2b2b"),   # tab strips, headers
    "well":         ("#ffffff", "#232323"),   # inputs, lists
    "border":       ("#bdbdbd", "#1a1a1a"),
    "text":         ("#1f1f1f", "#d6d6d6"),
    "muted":        ("#6b6b6b", "#8e8e8e"),
    "accent":       ("#1d6fd6", "#2d7ff0"),
    "accent_hover": ("#195fb8", "#4590f4"),
    "hover":        ("#dcdcdc", "#404040"),
    "active":       ("#cbcbcb", "#4a4a4a"),   # selected tool / pressed
    "danger":       ("#c62828", "#f0646a"),
    "danger_hover": ("#f6d6d6", "#4a2a2c"),
    "workspace":    ("#b4b4b4", "#1e1e1e"),   # surround of the artboard
    "paper":        ("#ffffff", "#ffffff"),   # the artboard itself
    "grid":         ("#d8dce6", "#d8dce6"),   # drawn over the artboard
    "hint":         ("#707070", "#5f5f5f"),
    "ruler":        ("#dedede", "#2b2b2b"),
    "ruler_text":   ("#555555", "#9a9a9a"),
}
ON_ACCENT = "#ffffff"
FONT_FAMILY = None  # resolved lazily from the default font


def color(name: str):
    """The (light, dark) pair for ``name``, for customtkinter widgets."""
    return COLORS[name]


def is_dark() -> bool:
    return ctk.get_appearance_mode() == "Dark"


def resolve(name: str) -> str:
    """The single color for ``name`` in the current mode, for plain tk widgets."""
    return COLORS[name][1 if is_dark() else 0]


def font(size: int = 11, bold: bool = False) -> tkfont.Font:
    """A plain tk font matching the rest of the UI. Create after the root exists."""
    family = tkfont.nametofont("TkDefaultFont").actual("family")
    return tkfont.Font(family=family, size=size, weight="bold" if bold else "normal")
