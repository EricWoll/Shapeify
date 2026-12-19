"""Main window: builds the widgets and connects them to the Editor/Document.

Layout (like Photoshop / Krita):  menu bar / options bar / [toolbox | document
tab + canvas with rulers | dock of panels] / status bar.
"""
from __future__ import annotations

import os
import tkinter as tk
from typing import Dict, List, Optional

import customtkinter as ctk

from ..core import (
    ADDED, REMOVED, REORDERED, RESET, SELECTION, STATE, STYLE, TOOL, UPDATED,
    VIEW_TOOLS, Change, Editor, ShapeFileError, SHAPE_KINDS, load_file, save_file,
)
from .. import export, recent
from . import dialogs, theme
from .icons import Icons
from .widgets import (
    FILL, SEP, STROKE, ColorPanel, DocTab, HistoryPanel, LayersPanel, MenuBar, MenuItem,
    OptionsBar, PropertiesPanel, Ruler, ShapeCanvas, StatusBar, SwatchesPanel, TabGroup, Toolbox,
)

TOOL_KEYS = {"v": "select", "r": "rectangle", "o": "oval", "t": "triangle", "p": "polygon",
             "h": "hand", "z": "zoom"}
HINTS = {
    "select": "Click a layer to select it, drag to move. Space+drag or middle-drag pans.",
    "rectangle": "Drag to draw a rectangle. Shift = square.",
    "oval": "Drag to draw an ellipse. Shift = circle.",
    "triangle": "Drag to draw a triangle.",
    "polygon": "Drag to draw a polygon.",
    "hand": "Drag to pan the canvas.",
    "zoom": "Click to zoom in, Alt+click to zoom out.",
}
EMPTY_HINT = "Pick a shape tool (R  O  T  P)\nand drag on the canvas to draw"
RIGHT_DOCK_W = 270

SHORTCUTS_TEXT = """\
TOOLS
  V Move      R Rectangle   O Ellipse   T Triangle   P Polygon
  H Hand      Z Zoom        X Swap fill/stroke       D Default colors
  Hold Space  Pan temporarily
  Esc         Leave the tool / deselect

VIEW
  Mouse wheel       Scroll up/down (Shift = sideways)
  Ctrl + wheel      Zoom at the pointer
  Middle-drag       Pan
  Ctrl +  /  Ctrl -  Zoom in / out
  Ctrl 0 / Ctrl 1    Fit on screen / 100%
  Ctrl '  Grid       Ctrl R  Rulers       Tab  Hide panels

EDITING
  Ctrl+Z / Ctrl+Y    Undo / Redo
  Ctrl+J             Duplicate layer
  Delete             Delete layer
  Arrow keys         Nudge 1 px (Shift = 10)
  [  ]               Send backward / bring forward
  Ctrl+[  Ctrl+]     (Shift = to back / to front)
  F2                 Rename layer

FILE
  Ctrl+N New   Ctrl+O Open   Ctrl+S Save   Ctrl+Shift+S Save As

Double-click a swatch box in the toolbox for a full color dialog.
Click a state in the History panel to go back to it."""


class ShapeifyApp:
    def __init__(self, root: Optional[ctk.CTk] = None) -> None:
        if root is None:
            ctk.set_default_color_theme("blue")
            ctk.set_appearance_mode("dark")
            root = ctk.CTk()
        self.root = root
        self.root.configure(fg_color=theme.color("bg"))
        self.root.geometry("1360x860")
        self.root.minsize(1020, 640)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        self.editor = Editor()
        self.document = self.editor.document
        self.path: Optional[str] = None
        self.icons = Icons()
        self.target = FILL                  # which color the color panel edits
        self.rulers_on = True
        self.panels_hidden = False
        self._space = False
        self._refresh_job: Optional[str] = None
        self._drawn: Dict[int, object] = {}     # shape id -> the Shape object last drawn
        self._order: List[int] = []

        self._build_menus()
        self._build_layout()
        self._bind_keys()
        self.document.subscribe(self._on_document_change)
        self.editor.subscribe(self._on_editor_change)
        self._apply_theme()
        self._rebuild_canvas()
        self._on_tool()
        self._refresh_all()

    def run(self) -> None:
        self.root.mainloop()

    # -- menus -------------------------------------------------------------
    def _build_menus(self) -> None:
        e, d = self.editor, self.document
        sel = lambda: d.selected is not None
        free = lambda: d.selected is not None and not d.selected.locked
        item = MenuItem
        self.menu_specs: Dict[str, List[MenuItem]] = {
            "File": [
                item("New...", self.new, "Ctrl+N", ("<Control-n>",)),
                item("Open...", self.open, "Ctrl+O", ("<Control-o>",)),
                item("Start Screen...", self.show_start_screen),
                SEP,
                item("Save", self.save, "Ctrl+S", ("<Control-s>",)),
                item("Save As...", self.save_as, "Ctrl+Shift+S", ("<Control-Shift-S>", "<Control-Shift-s>")),
                SEP,
                item("Export PNG...", lambda: self.export_png(False), "", ()),
                item("Export PNG (transparent)...", lambda: self.export_png(True)),
                item("Export SVG...", self.export_svg),
                SEP,
                item("Exit", self.quit, "Ctrl+Q", ("<Control-q>",)),
            ],
            "Edit": [
                item("Undo", e.undo, "Ctrl+Z", ("<Control-z>",), enabled=lambda: d.can_undo),
                item("Redo", e.redo, "Ctrl+Y", ("<Control-y>", "<Control-Shift-Z>", "<Control-Shift-z>"),
                     enabled=lambda: d.can_redo),
                SEP,
                item("Duplicate Layer", e.duplicate_selected, "Ctrl+J", ("<Control-j>",), enabled=sel),
                item("Delete Layer", e.delete_selected, "Del", (), enabled=free),
                SEP,
                item("Deselect", e.deselect, "Ctrl+D", ("<Control-d>",), enabled=sel),
                item("Swap Fill and Stroke", e.swap_fill_stroke, "X"),
                item("Default Colors", e.reset_colors, "D"),
            ],
            "Layer": [
                item("Bring to Front", e.bring_to_front, "Ctrl+Shift+]",
                     ("<Control-braceright>", "<Control-Shift-bracketright>"), enabled=free),
                item("Bring Forward", e.bring_forward, "Ctrl+]", ("<Control-bracketright>",), enabled=free),
                item("Send Backward", e.send_backward, "Ctrl+[", ("<Control-bracketleft>",), enabled=free),
                item("Send to Back", e.send_to_back, "Ctrl+Shift+[",
                     ("<Control-braceleft>", "<Control-Shift-bracketleft>"), enabled=free),
                SEP,
                item("Show / Hide", e.toggle_visible, "", (), enabled=sel),
                item("Lock / Unlock", e.toggle_locked, "", (), enabled=sel),
                item("Rename...", self.rename_selected, "F2", ("<F2>",), enabled=sel),
                SEP,
                item("Align to Canvas", submenu=[
                    item("Left Edges", lambda: e.align_selected("left"), enabled=free),
                    item("Horizontal Centers", lambda: e.align_selected("hcenter"), enabled=free),
                    item("Right Edges", lambda: e.align_selected("right"), enabled=free),
                    SEP,
                    item("Top Edges", lambda: e.align_selected("top"), enabled=free),
                    item("Vertical Centers", lambda: e.align_selected("vcenter"), enabled=free),
                    item("Bottom Edges", lambda: e.align_selected("bottom"), enabled=free)]),
            ],
            "View": [
                item("Zoom In", lambda: self.zoom("in"), "Ctrl+=", ("<Control-equal>", "<Control-plus>")),
                item("Zoom Out", lambda: self.zoom("out"), "Ctrl+-", ("<Control-minus>",)),
                item("Fit on Screen", lambda: self.zoom("fit"), "Ctrl+0", ("<Control-0>",)),
                item("Actual Size (100%)", lambda: self.zoom("actual"), "Ctrl+1", ("<Control-1>",)),
                SEP,
                item("Grid", self.toggle_grid, "Ctrl+'", ("<Control-apostrophe>",),
                     checked=lambda: self.canvas.grid_visible),
                item("Rulers", self.toggle_rulers, "Ctrl+R", ("<Control-r>",), checked=lambda: self.rulers_on),
                item("Hide Panels", self.toggle_panels, "Tab", (), checked=lambda: self.panels_hidden),
                SEP,
                item("Light Interface", self.toggle_theme, checked=lambda: not theme.is_dark()),
            ],
            "Help": [
                item("Keyboard Shortcuts", self.show_shortcuts, "F1", ("<F1>",)),
                item("About Shapeify", self.show_about),
            ],
        }

    # -- construction ------------------------------------------------------
    def _build_layout(self) -> None:
        e, root = self.editor, self.root
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(2, weight=1)

        self.menubar = MenuBar(root)
        for title, items in self.menu_specs.items():
            self.menubar.add_menu(title, items)
        self.menubar.grid(row=0, column=0, sticky="ew")

        self.options = OptionsBar(root, self.icons)
        self.options.grid(row=1, column=0, sticky="ew")
        self.options.on_align = e.align_selected
        self.options.on_width = lambda w, live: e.set_stroke_width(w, live=True)
        self.options.on_width_end = e.end_live
        self.options.on_zoom = self.zoom
        self.options.on_toggle_stroke = e.toggle_stroke

        main = ctk.CTkFrame(root, fg_color="transparent", corner_radius=0)
        main.grid(row=2, column=0, sticky="nsew")
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)
        self.main = main

        self.toolbox = Toolbox(main, self.icons)
        self.toolbox.grid(row=0, column=0, sticky="ns")
        self.toolbox.on_tool = e.set_tool
        self.toolbox.swap.configure(command=e.swap_fill_stroke)
        self.toolbox.reset.configure(command=e.reset_colors)
        self.toolbox.chip.on_target = self.set_target
        self.toolbox.chip.on_open = self.choose_color_dialog

        center = ctk.CTkFrame(main, fg_color="transparent", corner_radius=0)
        center.grid(row=0, column=1, sticky="nsew")
        center.grid_columnconfigure(1, weight=1)
        center.grid_rowconfigure(2, weight=1)
        self.doctab = DocTab(center)
        self.doctab.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.corner = tk.Frame(center, width=22, height=22)
        self.corner.grid(row=1, column=0)
        self.hruler = Ruler(center, "horizontal")
        self.hruler.grid(row=1, column=1, sticky="ew")
        self.vruler = Ruler(center, "vertical")
        self.vruler.grid(row=2, column=0, sticky="ns")
        self.canvas = ShapeCanvas(center, 640, 480)
        self.canvas.grid(row=2, column=1, sticky="nsew")
        self.canvas.on_press = e.press
        self.canvas.on_drag = e.drag
        self.canvas.on_release = e.release
        self.canvas.on_context = self._shape_context_menu
        self.canvas.on_hover = self._on_hover
        self.canvas.on_view_change = self._on_view_change

        self.dock = ctk.CTkFrame(main, width=RIGHT_DOCK_W, corner_radius=0, fg_color=theme.color("panel"))
        self.dock.grid(row=0, column=2, sticky="ns")
        self.dock.grid_propagate(False)
        self.dock.grid_columnconfigure(0, weight=1)
        self.dock.grid_rowconfigure(1, weight=1)
        top = TabGroup(self.dock, height=330)
        top.grid(row=0, column=0, sticky="ew")
        top.pack_propagate(False)
        self.color_panel = ColorPanel(top.body)
        self.swatches = SwatchesPanel(top.body, self.pick_swatch)
        self.properties = PropertiesPanel(top.body, self.icons)
        top.add("Properties", self.properties)
        top.add("Color", self.color_panel)
        top.add("Swatches", self.swatches)
        self.top_dock = top
        bottom = TabGroup(self.dock)
        bottom.grid(row=1, column=0, sticky="nsew", pady=(2, 0))
        self.layers = LayersPanel(bottom.body, self.icons)
        self.history = HistoryPanel(bottom.body)
        bottom.add("Layers", self.layers)
        bottom.add("History", self.history)
        self.bottom_dock = bottom

        self.status = StatusBar(root, self.icons)
        self.status.grid(row=3, column=0, sticky="ew")
        self.status.on_zoom = self.zoom

        self._wire_panels()

    def _wire_panels(self) -> None:
        e, d = self.editor, self.document
        cp = self.color_panel
        cp.on_change = self._color_changed
        cp.on_commit = self._color_committed
        cp.on_none = lambda: e.set_stroke("")
        p = self.properties
        p.on_rename = lambda name: d.selected_id is not None and d.rename(d.selected_id, name)
        p.on_bounds = e.set_selected_bounds
        p.on_visible = e.toggle_visible
        p.on_lock = e.toggle_locked
        p.on_pick_color = self._pick_from_properties
        p.on_width = lambda w, live: e.set_stroke_width(w, live=True)
        p.on_width_end = e.end_live
        lp = self.layers
        lst = lp.layers
        lst.on_select = d.select
        lst.on_deselect = e.deselect
        lst.on_toggle_visible = lambda i: d.set_visible(i, not d.get(i).visible)
        lst.on_toggle_lock = lambda i: d.set_locked(i, not d.get(i).locked)
        lst.on_rename = d.rename
        lst.on_context = lambda i, x, y: self._popup(self._layer_menu_items(), x, y)
        lp.buttons["up"].configure(command=e.bring_forward)
        lp.buttons["down"].configure(command=e.send_backward)
        lp.buttons["duplicate"].configure(command=e.duplicate_selected)
        lp.buttons["delete"].configure(command=e.delete_selected)
        self.history.history.on_jump = d.jump_to

    def _bind_keys(self) -> None:
        for items in self.menu_specs.values():
            for it in self._flatten(items):
                for seq in it.keys:
                    self.root.bind(seq, lambda ev, c=it.command: self._shortcut(c, ev))
        r = self.root
        for key, tool in TOOL_KEYS.items():
            r.bind(f"<KeyPress-{key}>", lambda ev, t=tool: self._bare(lambda: self.editor.set_tool(t)))
            r.bind(f"<KeyPress-{key.upper()}>", lambda ev, t=tool: self._bare(lambda: self.editor.set_tool(t)))
        r.bind("<KeyPress-x>", lambda ev: self._bare(self.editor.swap_fill_stroke))
        r.bind("<KeyPress-d>", lambda ev: self._bare(self.editor.reset_colors))
        r.bind("<KeyPress-bracketleft>", lambda ev: self._bare(self.editor.send_backward))
        r.bind("<KeyPress-bracketright>", lambda ev: self._bare(self.editor.bring_forward))
        r.bind("<Escape>", lambda ev: self._bare(self.editor.cancel))
        r.bind("<Delete>", lambda ev: self._bare(self.editor.delete_selected))
        r.bind("<BackSpace>", lambda ev: self._bare(self.editor.delete_selected))
        r.bind("<Tab>", lambda ev: self._bare(self.toggle_panels))
        for key, (dx, dy) in {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}.items():
            r.bind(f"<KeyPress-{key}>", lambda ev, a=(dx, dy): self._bare(lambda: self.editor.nudge(a[0], a[1])))
            r.bind(f"<Shift-KeyPress-{key}>", lambda ev, a=(dx, dy): self._bare(lambda: self.editor.nudge(a[0] * 10, a[1] * 10)))
        r.bind("<KeyPress-space>", self._space_down)
        r.bind("<KeyRelease-space>", self._space_up)

    @staticmethod
    def _flatten(items):
        for it in items:
            if it.submenu:
                yield from ShapeifyApp._flatten(it.submenu)
            elif not it.separator:
                yield it

    def _typing(self) -> bool:
        try:
            return isinstance(self.root.focus_get(), (tk.Entry, tk.Text))
        except KeyError:
            return False

    def _bare(self, action) -> str:
        """Run a key action unless the user is typing in a text field."""
        if not self._typing():
            action()
            return "break"
        return ""

    def _shortcut(self, command, event=None) -> str:
        if command is not None:
            command()
        return "break"

    def _space_down(self, event) -> None:
        if not self._typing() and not self._space:
            self._space = True
            self.canvas.set_space_pan(True)

    def _space_up(self, event) -> None:
        if self._space:
            self._space = False
            self.canvas.set_space_pan(False)

    # -- theme ----------------------------------------------------------------
    def _apply_theme(self) -> None:
        r = theme.resolve
        self.canvas.apply_theme(r("workspace"), r("paper"), r("grid"), r("accent"), r("hint"), "#000000")
        for ruler in (self.hruler, self.vruler):
            ruler.apply_theme(r("ruler"), r("ruler_text"), r("border"), r("accent"))
        self.corner.configure(bg=r("ruler"))
        self.toolbox.chip.refresh()
        self.color_panel.refresh_theme()
        self.swatches.refresh_theme()
        for lst in (self.layers.layers, self.history.history):
            lst.schedule()
        self.properties.show(self.document.selected)

    def toggle_theme(self) -> None:
        ctk.set_appearance_mode("light" if theme.is_dark() else "dark")
        self.root.update_idletasks()
        self._apply_theme()

    # -- document -> views -------------------------------------------------------
    def _draw_shape(self, shape) -> None:
        self._drawn[shape.id] = shape
        self.canvas.draw(shape.id, shape.kind, shape.coords, shape.fill, shape.outline,
                         shape.stroke_width, shape.visible, shape.locked)

    def _rebuild_canvas(self) -> None:
        """Bring the canvas in line with the document, touching only what
        differs. Shapes are never mutated in place, so an unchanged shape is the
        very same object we drew last time; undo/redo of one small edit in a
        large drawing therefore redraws one item, not all of them."""
        c, d = self.canvas, self.document
        if tuple(c.artboard) != tuple(d.size):
            c.set_artboard(*d.size)
        current = {s.id: s for s in d.shapes}
        for shape_id in [i for i in self._drawn if i not in current]:
            c.erase(shape_id)
            del self._drawn[shape_id]
        for shape in d.shapes:
            if self._drawn.get(shape.id) is not shape:
                self._draw_shape(shape)
        order = [s.id for s in d.shapes]
        if order != self._order:
            c.restack(order)
            self._order = order
        self._update_overlay()

    def _update_overlay(self) -> None:
        shape = self.document.selected
        if shape is None or not shape.visible:
            self.canvas.hide_handles()
            return
        pts = [] if shape.locked else shape.handle_points()
        self.canvas.show_handles(pts, shape.bbox())

    def _on_document_change(self, change: Change) -> None:
        k, d = change.kind, self.document
        if k == RESET:
            self._rebuild_canvas()
        elif k in (ADDED, UPDATED) and change.shape_id is not None:
            self._draw_shape(d.get(change.shape_id))
            if k == ADDED:
                self._order.append(change.shape_id)
            if change.shape_id == d.selected_id:
                self._update_overlay()
        elif k == REMOVED and change.shape_id is not None:
            self.canvas.erase(change.shape_id)
            self._drawn.pop(change.shape_id, None)
            self._order = [s.id for s in d.shapes]
            self._update_overlay()
        elif k == REORDERED:
            self._order = [s.id for s in d.shapes]
            self.canvas.restack(self._order)
        elif k == SELECTION:
            self._update_overlay()
        self._schedule_refresh()

    def _on_editor_change(self, change: Change) -> None:
        if change.kind == TOOL:
            self._on_tool()
        self._schedule_refresh()

    def _on_tool(self) -> None:
        tool = self.editor.tool
        self.toolbox.set_tool(tool)
        self.options.set_tool(tool)
        self.canvas.set_draw_mode(tool in SHAPE_KINDS)
        self.canvas.set_view_tool(tool if tool in VIEW_TOOLS else None)
        self.status.set_message(HINTS[tool])

    def _schedule_refresh(self) -> None:
        if self._refresh_job is None:
            self._refresh_job = self.root.after_idle(self._refresh_all)

    def _refresh_all(self) -> None:
        if self._refresh_job is not None:
            try:
                self.root.after_cancel(self._refresh_job)
            except tk.TclError:
                pass
            self._refresh_job = None
        d, e = self.document, self.editor
        sel = d.selected
        self.layers.layers.set_layers(
            [(s.id, s.name, s.kind, s.fill, s.visible, s.locked) for s in d.shapes], d.selected_id)
        labels, current = d.history()
        self.history.history.set_history(labels, current)
        self.properties.show(sel)
        fill, stroke = (sel.fill, sel.outline) if sel is not None else (e.fill, e.stroke)
        chip = self.toolbox.chip
        chip.set_colors(fill, stroke)
        chip.set_target(self.target)
        self.color_panel.set_none_allowed(self.target == STROKE)
        self.color_panel.set_color(fill if self.target == FILL else stroke)
        self.swatches.set_recent(e.recent_colors)
        self.options.set_style(bool(e.stroke), e.stroke_width)
        self.options.set_align_enabled(sel is not None and not sel.locked)
        self.canvas.set_hint(EMPTY_HINT if not d.shapes else None)
        self._update_titles()

    def _update_titles(self) -> None:
        name = self.display_name
        d = self.document
        self.root.title(f"{'* ' if d.modified else ''}{name} - Shapeify")
        self.doctab.set_document(name, d.modified, d.size, self.canvas.zoom)
        self.status.set_info(f"{d.size[0]} \u00d7 {d.size[1]} px    {len(d.shapes)} layer{'s' if len(d.shapes) != 1 else ''}")

    @property
    def display_name(self) -> str:
        return os.path.basename(self.path) if self.path else "Untitled"

    # -- view ---------------------------------------------------------------------
    def zoom(self, action: str) -> None:
        c = self.canvas
        {"in": lambda: c.zoom_step(1), "out": lambda: c.zoom_step(-1),
         "fit": c.fit, "actual": c.actual_size}[action]()

    def _on_view_change(self) -> None:
        ox, oy = self.canvas.origin
        self.hruler.set_view(self.canvas.zoom, ox)
        self.vruler.set_view(self.canvas.zoom, oy)
        if not hasattr(self, "status"):
            return
        self.status.set_zoom(self.canvas.zoom)
        if hasattr(self, "doctab"):
            self._update_titles()

    def _on_hover(self, x, y) -> None:
        self.status.set_position(x, y)
        if x is None:
            self.hruler.set_marker(None)
            self.vruler.set_marker(None)
        else:
            vx, vy = self.canvas.to_view(x, y)
            self.hruler.set_marker(vx)
            self.vruler.set_marker(vy)

    def toggle_grid(self) -> None:
        self.canvas.set_grid(not self.canvas.grid_visible)

    def toggle_rulers(self) -> None:
        self.rulers_on = not self.rulers_on
        for w in (self.hruler, self.vruler, self.corner):
            (w.grid if self.rulers_on else w.grid_remove)()

    def toggle_panels(self) -> None:
        self.panels_hidden = not self.panels_hidden
        for w in (self.dock, self.toolbox):
            (w.grid_remove if self.panels_hidden else w.grid)()

    # -- colors -----------------------------------------------------------------------
    def set_target(self, target: str) -> None:
        self.target = target
        self._refresh_all()

    def _pick_from_properties(self, target: str) -> None:
        self.target = target
        self.top_dock.show("Color")
        self._refresh_all()

    def _color_changed(self, color: str, live: bool) -> None:
        (self.editor.set_fill if self.target == FILL else self.editor.set_stroke)(color, live=live)

    def _color_committed(self, color: str) -> None:
        self.editor.end_live(remember=color)

    def pick_swatch(self, color: str) -> None:
        (self.editor.set_fill if self.target == FILL else self.editor.set_stroke)(color)
        self.editor.remember_color(color)

    def choose_color_dialog(self, target: str) -> None:
        self.target = target
        current = self.toolbox.chip.fill if target == FILL else self.toolbox.chip.stroke
        color = dialogs.ask_color(self.root, current or None)
        if color:
            self.pick_swatch(color)
        else:
            self._refresh_all()

    # -- layers -------------------------------------------------------------------------
    def rename_selected(self) -> None:
        if self.document.selected_id is not None:
            self.bottom_dock.show("Layers")
            self.layers.layers.begin_rename(self.document.selected_id)

    def _layer_menu_items(self) -> List[MenuItem]:
        e = self.editor
        sel = self.document.selected
        free = sel is not None and not sel.locked
        return [
            MenuItem("Rename...", self.rename_selected),
            MenuItem("Duplicate", e.duplicate_selected),
            MenuItem("Hide" if sel is None or sel.visible else "Show", e.toggle_visible),
            MenuItem("Unlock" if sel is not None and sel.locked else "Lock", e.toggle_locked),
            SEP,
            MenuItem("Bring to Front", e.bring_to_front, enabled=lambda: free),
            MenuItem("Bring Forward", e.bring_forward, enabled=lambda: free),
            MenuItem("Send Backward", e.send_backward, enabled=lambda: free),
            MenuItem("Send to Back", e.send_to_back, enabled=lambda: free),
            SEP,
            MenuItem("Delete", e.delete_selected, enabled=lambda: free),
        ]

    def _popup(self, items, x: int, y: int) -> None:
        menu = self.menubar.build_menu(self.root, items)
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _shape_context_menu(self, x_root: int, y_root: int, shape_id: int) -> None:
        self.document.select(shape_id)
        self._popup(self._layer_menu_items(), x_root, y_root)

    # -- files -----------------------------------------------------------------------------
    def _confirm_discard(self) -> bool:
        """True if it is OK to replace the current drawing."""
        if not self.document.modified:
            return True
        answer = dialogs.ask_save_changes(self.root, self.display_name)
        if answer is None:
            return False
        return self.save() if answer else True

    def new(self) -> None:
        if not self._confirm_discard():
            return
        size = dialogs.ask_new_size(self.root, self.document.size)
        if size is None:
            return
        self.editor.new_drawing(size)
        self.canvas.fit()
        self.path = None
        self._refresh_all()

    def show_start_screen(self, startup: bool = False) -> bool:
        """Start screen: new document, open a file or open a recent one.

        Returns True when a drawing was chosen/created (or, when not at
        startup, nothing needed doing). At startup the editor window is hidden
        until this returns True; closing the start screen then returns False
        and the caller quits. Later (File > Start Screen) closing it just
        leaves the current drawing alone.
        """
        if not startup and (self.document.shapes or self.document.modified):
            return True
        while True:
            choice = dialogs.ask_start(self.root, recent.load(), self.document.size)
            if choice is None:
                return not startup
            kind, value = choice
            if kind == "new":
                if tuple(value) != tuple(self.document.size):
                    self.editor.new_drawing(value)
                    self.canvas.fit()
                    self._refresh_all()
                return True
            path = value or dialogs.ask_open_path(self.root)
            if path and self.open_path(path):
                return True
            if not startup:
                return True              # failed/cancelled open: stay where we were

    def open(self) -> None:
        if not self._confirm_discard():
            return
        path = dialogs.ask_open_path(self.root)
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> bool:
        try:
            drawing = load_file(path)
        except (ShapeFileError, OSError) as error:
            dialogs.show_error(self.root, "Could not open file", str(error))
            return False
        self.document.load(drawing.shapes, drawing.size, label=f"Open {os.path.basename(path)}")
        self.path = path
        self.canvas.fit()
        recent.add(path)
        self._refresh_all()
        self.status.flash(f"Opened {os.path.basename(path)}")
        return True

    def save(self) -> bool:
        if self.path is None:
            return self.save_as()
        return self._write(self.path)

    def save_as(self) -> bool:
        path = dialogs.ask_save_path(self.root, os.path.basename(self.path) if self.path else "drawing.shapeify")
        return bool(path) and self._write(path)

    def _write(self, path: str) -> bool:
        try:
            save_file(path, self.document.shapes, self.document.size)
        except OSError as error:
            dialogs.show_error(self.root, "Could not save file", str(error))
            return False
        self.path = path
        self.document.mark_saved()
        recent.add(path)
        self._refresh_all()
        self.status.flash(f"Saved {os.path.basename(path)}")
        return True

    def export_png(self, transparent: bool = False) -> None:
        stem = os.path.splitext(self.display_name)[0]
        path = dialogs.ask_export_path(self.root, stem + ".png")
        if not path:
            return
        try:
            export.export_png(path, self.document.shapes, self.document.size, 1.0, transparent)
        except OSError as error:
            dialogs.show_error(self.root, "Could not export", str(error))
            return
        self.status.flash(f"Exported {os.path.basename(path)}")

    def export_svg(self) -> None:
        stem = os.path.splitext(self.display_name)[0]
        path = dialogs.ask_export_svg_path(self.root, stem + ".svg")
        if not path:
            return
        try:
            save_file(path, self.document.shapes, self.document.size)   # the .svg extension picks SVG
        except OSError as error:
            dialogs.show_error(self.root, "Could not export", str(error))
            return
        self.status.flash(f"Exported {os.path.basename(path)}")

    def quit(self) -> None:
        if self._confirm_discard():
            self.root.destroy()

    # -- help ------------------------------------------------------------------------------------
    def show_shortcuts(self) -> None:
        dialogs.show_info(self.root, "Keyboard shortcuts", SHORTCUTS_TEXT, mono=True)

    def show_about(self) -> None:
        dialogs.show_info(self.root, "About Shapeify",
                          "Shapeify - a small vector shape editor.\nDraw shapes, arrange layers, "
                          "export PNG images.")
