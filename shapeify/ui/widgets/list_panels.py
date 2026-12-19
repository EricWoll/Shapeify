"""Fast custom-drawn lists: the Layers panel and the History panel."""
from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional, Sequence, Tuple

import customtkinter as ctk

from .. import theme
from ..icons import Icons
from .icon_button import IconButton

ROW_H = 34


class _List(tk.Canvas):
    """Vertical list of fixed-height rows in a scrollable canvas.

    Redraws are coalesced (a burst of document changes draws once) and
    virtualised: only the rows in view, plus a small margin, are drawn, so the
    cost does not grow with the number of layers. Scrolling redraws the
    visible window.
    """

    OVERSCAN = 3

    def __init__(self, master) -> None:
        super().__init__(master, highlightthickness=0, bd=0)
        self._job: Optional[str] = None
        self.rows = 0
        self._drawing = False
        self.bind("<Configure>", lambda e: self.schedule())
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Button-4>", lambda e: self._wheel(e, 120))
        self.bind("<Button-5>", lambda e: self._wheel(e, -120))
        self.bind("<Destroy>", self._destroyed)

    def _destroyed(self, event) -> None:
        if str(event.widget) == str(self) and self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def schedule(self) -> None:
        if self._job is None:
            self._job = self.after_idle(self._run)

    def _run(self) -> None:
        self._job = None
        self._drawing = True
        try:
            self.redraw()
        finally:
            self._drawing = False

    # Any scroll changes which rows are visible.
    def yview(self, *args):
        result = super().yview(*args)
        if args and not self._drawing:
            self.schedule()
        return result

    def yview_moveto(self, fraction):
        super().yview_moveto(fraction)
        if not self._drawing:
            self.schedule()

    def yview_scroll(self, number, what):
        super().yview_scroll(number, what)
        if not self._drawing:
            self.schedule()

    def visible_rows(self):
        """(first, last_exclusive) rows to draw. Call after the scroll region is set."""
        top = self.canvasy(0)
        first = max(0, int(top // ROW_H) - self.OVERSCAN)
        last = min(self.rows, int((top + self.winfo_height()) // ROW_H) + 1 + self.OVERSCAN)
        return first, last

    def redraw(self) -> None:  # pragma: no cover - overridden
        pass

    def _wheel(self, event, delta=None) -> None:
        delta = event.delta if delta is None else delta
        self.yview_scroll(-1 if delta > 0 else 1, "units")

    def _finish_layout(self) -> None:
        total = max(self.rows * ROW_H, self.winfo_height())
        self.configure(scrollregion=(0, 0, self.winfo_width(), total))
        if self.rows * ROW_H <= self.winfo_height():
            self.yview_moveto(0)

    def row_at(self, y: float) -> int:
        return int(self.canvasy(y) // ROW_H)

    def reveal(self, row: int) -> None:
        top, bottom = row * ROW_H, (row + 1) * ROW_H
        view_top, view_h = self.canvasy(0), self.winfo_height()
        total = max(self.rows * ROW_H, 1)
        if top < view_top:
            self.yview_moveto(top / total)
        elif bottom > view_top + view_h:
            self.yview_moveto((bottom - view_h) / total)


class LayersList(_List):
    """Top of the list = front of the stack. Rows: eye, lock, thumbnail, name."""

    THUMB = 22

    def __init__(self, master, icons: Icons) -> None:
        super().__init__(master)
        self.icons = icons
        self._items: List[Tuple[int, str, str, str, bool, bool]] = []  # id, name, kind, fill, visible, locked
        self.selected: Optional[int] = None
        self.on_select: Callable[[int], None] = lambda i: None
        self.on_toggle_visible: Callable[[int], None] = lambda i: None
        self.on_toggle_lock: Callable[[int], None] = lambda i: None
        self.on_rename: Callable[[int, str], None] = lambda i, n: None
        self.on_context: Callable[[int, int, int], None] = lambda i, x, y: None
        self.on_deselect: Callable[[], None] = lambda: None
        self._editor: Optional[tk.Entry] = None
        self._photos = []
        self._reveal_selected = False
        self.bind("<Button-1>", self._click)
        self.bind("<Double-Button-1>", self._double)
        self.bind("<Button-3>", self._context)

    def set_layers(self, items, selected: Optional[int]) -> None:
        """``items`` is bottom-to-top (document order)."""
        self._items = list(reversed(list(items)))
        self.selected = selected
        self.rows = len(self._items)
        self._reveal_selected = True
        self.schedule()

    def redraw(self) -> None:
        self.cancel_rename()
        self.delete("all")
        self._photos = []
        self.configure(bg=theme.resolve("well"))
        width = max(self.winfo_width(), 100)
        self._finish_layout()
        if self._reveal_selected:
            self._reveal_selected = False
            for row, item in enumerate(self._items):
                if item[0] == self.selected:
                    self.reveal(row)
        first, last = self.visible_rows()
        sel, hover = theme.resolve("accent"), theme.resolve("hover")
        text, muted, line = theme.resolve("text"), theme.resolve("muted"), theme.resolve("border")
        font = theme.font(10)
        if not self._items:
            self.create_text(width / 2, 40, text="No layers yet.\nPick a shape tool and drag\non the canvas.",
                             fill=muted, font=font, justify="center")
        for row in range(first, last):
            sid, name, kind, fill, visible, locked = self._items[row]
            y = row * ROW_H
            on = sid == self.selected
            if on:
                self.create_rectangle(0, y, width, y + ROW_H, fill=sel, outline="")
            fg = "#ffffff" if on else (text if visible else muted)
            eye = self.icons.photo("eye" if visible else "eye_off", 16, fg, 1.0 if visible else 0.6)
            self._photos.append(eye)
            self.create_image(16, y + ROW_H / 2, image=eye)
            lock = self.icons.photo("lock", 14, fg, 0.9) if locked else None
            if lock:
                self._photos.append(lock)
                self.create_image(40, y + ROW_H / 2, image=lock)
            tx, ty = 56, y + ROW_H / 2
            self._thumb(kind, tx, ty, fill, visible)
            self.create_text(tx + self.THUMB + 10, ty, text=name, anchor="w", fill=fg, font=font)
            self.create_line(0, y + ROW_H - 1, width, y + ROW_H - 1, fill=line)

    def _thumb(self, kind: str, x: int, y: float, fill: str, visible: bool) -> None:
        t = self.THUMB
        x1, y1, x2, y2 = x, y - t / 2, x + t, y + t / 2
        self.create_rectangle(x1 - 1, y1 - 1, x2 + 1, y2 + 1, fill="#ffffff", outline=theme.resolve("border"))
        pad = 3
        a, b, c, d = x1 + pad, y1 + pad, x2 - pad, y2 - pad
        color = fill
        stipple = "" if visible else "gray50"
        if kind == "oval":
            self.create_oval(a, b, c, d, fill=color, outline="", stipple=stipple)
        elif kind == "triangle":
            self.create_polygon((a + c) / 2, b, c, d, a, d, fill=color, outline="", stipple=stipple)
        elif kind == "polygon":
            self.create_polygon(a, (b + d) / 2, (a + c) / 2, b, c, b + 3, c - 2, d, a + 4, d,
                                fill=color, outline="", stipple=stipple)
        else:
            self.create_rectangle(a, b, c, d, fill=color, outline="", stipple=stipple)

    def _layer_at(self, event) -> Optional[Tuple[int, int]]:
        row = self.row_at(event.y)
        if 0 <= row < len(self._items):
            return self._items[row][0], row
        return None

    def _click(self, event) -> None:
        self.focus_set()
        hit = self._layer_at(event)
        if hit is None:
            self.on_deselect()
            return
        sid, _ = hit
        if event.x < 30:
            self.on_toggle_visible(sid)
        elif event.x < 52:
            self.on_toggle_lock(sid)
        else:
            self.on_select(sid)

    def _context(self, event) -> None:
        hit = self._layer_at(event)
        if hit:
            self.on_select(hit[0])
            self.on_context(hit[0], event.x_root, event.y_root)

    def _double(self, event) -> None:
        hit = self._layer_at(event)
        if hit and event.x >= 52:
            self.begin_rename(hit[0])

    def begin_rename(self, shape_id: int) -> None:
        self.cancel_rename()
        for row, item in enumerate(self._items):
            if item[0] == shape_id:
                break
        else:
            return
        self.reveal(row)
        y = row * ROW_H - self.canvasy(0)
        entry = tk.Entry(self, bd=0, relief="flat", highlightthickness=1,
                         highlightcolor=theme.resolve("accent"),
                         highlightbackground=theme.resolve("accent"),
                         bg=theme.resolve("well"), fg=theme.resolve("text"),
                         insertbackground=theme.resolve("text"), font=theme.font(11))
        entry.insert(0, item[1])
        entry.select_range(0, "end")
        self._editor = entry
        self.create_window(52, row * ROW_H + 5, window=entry, anchor="nw", tags=("editor",),
                           width=max(60, self.winfo_width() - 60), height=ROW_H - 10)
        entry.focus_set()
        entry.bind("<Return>", lambda e, s=shape_id: self._commit_rename(s))
        entry.bind("<Escape>", lambda e: self.cancel_rename())
        entry.bind("<FocusOut>", lambda e, s=shape_id: self._commit_rename(s))

    def _commit_rename(self, shape_id: int) -> None:
        entry = self._editor
        if entry is None:
            return
        name = entry.get().strip()
        self._editor = None
        self.delete("editor")
        entry.destroy()
        if name:
            self.on_rename(shape_id, name)
        self.schedule()

    def cancel_rename(self) -> None:
        if self._editor is not None:
            entry, self._editor = self._editor, None
            self.delete("editor")
            entry.destroy()

    @property
    def renaming(self) -> bool:
        return self._editor is not None


class HistoryList(_List):
    """Document history: click an entry to jump back (or forward) to it."""

    def __init__(self, master) -> None:
        super().__init__(master)
        self._labels: Sequence[str] = ()
        self._current = 0
        self._reveal_current = False
        self.on_jump: Callable[[int], None] = lambda i: None
        self.bind("<Button-1>", self._click)

    def set_history(self, labels: Sequence[str], current: int) -> None:
        self._labels, self._current = list(labels), current
        self.rows = len(self._labels)
        self._reveal_current = True
        self.schedule()

    def redraw(self) -> None:
        self.delete("all")
        self.configure(bg=theme.resolve("well"))
        width = max(self.winfo_width(), 100)
        font = theme.font(11)
        self._finish_layout()
        if self._reveal_current:
            self._reveal_current = False
            self.reveal(self._current)
        first, last = self.visible_rows()
        for i in range(first, last):
            label = self._labels[i]
            y = i * ROW_H
            on = i == self._current
            future = i > self._current
            if on:
                self.create_rectangle(0, y, width, y + ROW_H, fill=theme.resolve("accent"), outline="")
            color = "#ffffff" if on else theme.resolve("muted" if future else "text")
            self.create_text(14, y + ROW_H / 2, text=label, anchor="w", fill=color,
                             font=font)
            self.create_line(0, y + ROW_H - 1, width, y + ROW_H - 1, fill=theme.resolve("border"))

    def _click(self, event) -> None:
        row = self.row_at(event.y)
        if 0 <= row < len(self._labels) and row != self._current:
            self.on_jump(row)


class ListWithScrollbar(ctk.CTkFrame):
    def __init__(self, master, canvas_factory) -> None:
        super().__init__(master, fg_color="transparent")
        self.canvas = canvas_factory(self)
        bar = ctk.CTkScrollbar(self, command=self.canvas.yview, width=12)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)


class LayersPanel(ctk.CTkFrame):
    """Layer list plus a footer of layer actions."""

    def __init__(self, master, icons: Icons) -> None:
        super().__init__(master, fg_color="transparent")
        footer = ctk.CTkFrame(self, height=34, corner_radius=0, fg_color=theme.color("panel_alt"))
        footer.pack(side="bottom", fill="x")
        self.buttons = {}
        for name, icon, tip in (("up", "forward", "Bring forward"), ("down", "backward", "Send backward"),
                                ("duplicate", "duplicate", "Duplicate layer"),
                                ("delete", "delete", "Delete layer")):
            b = IconButton(footer, icons, icon, 16, tip, width=28, height=26, corner_radius=4)
            b.pack(side="left", padx=(6 if name == "up" else 0, 0), pady=4)
            self.buttons[name] = b
        self.list = ListWithScrollbar(self, lambda p: LayersList(p, icons))
        self.list.pack(fill="both", expand=True, padx=(8, 0), pady=(8, 0))
        self.layers: LayersList = self.list.canvas
        self.configure(fg_color=theme.color("panel"))


class HistoryPanel(ctk.CTkFrame):
    def __init__(self, master) -> None:
        super().__init__(master, fg_color=theme.color("panel"))
        self.list = ListWithScrollbar(self, HistoryList)
        self.list.pack(fill="both", expand=True, padx=(8, 0), pady=8)
        self.history: HistoryList = self.list.canvas
