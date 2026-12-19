"""The editing viewport: an artboard on a workspace, with zoom and pan.

All coordinates in its API are *document* pixels (artboard space); it converts
to and from screen pixels itself. It knows nothing about the document or the
editing rules: it is told what to draw and reports raw gestures through
callback attributes. It also draws the editor chrome: artboard, grid,
selection box with handles, and an empty-state hint.
"""
from __future__ import annotations

import sys
import tkinter as tk
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Tuple

HANDLE_RADIUS = 5
HIT_SLOP = 3          # screen pixels of tolerance when clicking
MIN_ZOOM, MAX_ZOOM = 0.05, 16.0
ZOOM_STEPS = (0.05, 0.1, 0.125, 0.25, 0.333, 0.5, 0.667, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0)
FIT_MARGIN = 40
FAR = 100000          # extent of the masks that hide everything outside the artboard
GRID_STEPS = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000)
SHIFT, CONTROL, ALT = 0x0001, 0x0004, 0x0008 | 0x20000


def _noop(*_args, **_kwargs) -> None:
    pass


@dataclass
class _Layer:
    kind: str
    coords: List[float]
    fill: str
    outline: str
    width: float
    visible: bool
    locked: bool
    item: int


class ShapeCanvas(tk.Canvas):
    """Callbacks (assign after construction); x, y are document pixels:

    on_press(x, y, target_kind, target_value)
        target_kind is 'handle' (value = handle index), 'shape'
        (value = shape id) or 'none'.
    on_drag(x, y, shift)       mouse moved with the left button held
    on_release(x, y)
    on_context(x_root, y_root, shape_id)   right-click on a shape
    on_hover(x, y)             pointer position; (None, None) when it leaves
    on_view_change()           zoom or pan changed
    """

    def __init__(self, master: tk.Misc, width: int = 800, height: int = 600,
                 bg: str = "#1e1e1e", **kwargs) -> None:
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, **kwargs)
        self.on_press: Callable[[float, float, str, Optional[int]], None] = _noop
        self.on_drag: Callable[[float, float, bool], None] = _noop
        self.on_release: Callable[[float, float], None] = _noop
        self.on_context: Callable[[int, int, int], None] = _noop
        self.on_hover: Callable[[Optional[float], Optional[float]], None] = _noop
        self.on_view_change: Callable[[], None] = _noop

        self._creators = {
            "rectangle": self.create_rectangle, "oval": self.create_oval,
            "triangle": self.create_polygon, "polygon": self.create_polygon,
        }
        self._layers: Dict[int, _Layer] = {}
        self._item_to_shape: Dict[int, int] = {}
        self._handles: List[int] = []
        self._handle_index: Dict[int, int] = {}
        self._handle_pts: List[Tuple[float, float]] = []
        self._sel_bbox: Optional[Tuple[float, float, float, float]] = None

        self._art = (800, 600)
        self.zoom = 1.0
        self._ox = self._oy = 0.0
        self._auto_fit = True

        self._draw_mode = False
        self._view_tool: Optional[str] = None   # 'hand' | 'zoom' | None
        self._space_down = False
        self._panning = False
        self._pan_last = (0, 0)
        self._hover_cursor = ""

        self._grid_visible = False
        self._colors = {"workspace": "#1e1e1e", "paper": "#ffffff", "grid": "#d8dce6",
                        "accent": "#2d7ff0", "hint": "#5f5f5f", "frame": "#000000"}
        self._hint_text: Optional[str] = None
        self._hint_font = None

        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<ButtonPress-2>", self._pan_start)
        self.bind("<B2-Motion>", self._pan_move)
        self.bind("<ButtonRelease-2>", self._pan_end)
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self.on_hover(None, None))
        self.bind("<Configure>", self._on_configure)
        self.bind("<MouseWheel>", lambda e: self._wheel(e, e.delta))
        self.bind("<Button-4>", lambda e: self._wheel(e, 120))
        self.bind("<Button-5>", lambda e: self._wheel(e, -120))
        context = ["<Button-3>", "<Control-Button-1>"]
        if sys.platform == "darwin":
            context.append("<Button-2>")
        for sequence in context:
            self.bind(sequence, self._context)
        self._ensure_artboard_items()
        self._apply_view()

    # -- coordinates -------------------------------------------------------
    @property
    def origin(self) -> Tuple[float, float]:
        """Screen position of the artboard's top-left corner."""
        return self._ox, self._oy

    def to_view(self, x: float, y: float) -> Tuple[float, float]:
        return self._ox + x * self.zoom, self._oy + y * self.zoom

    def to_doc(self, x: float, y: float) -> Tuple[float, float]:
        return (x - self._ox) / self.zoom, (y - self._oy) / self.zoom

    def _view_size(self) -> Tuple[int, int]:
        width, height = self.winfo_width(), self.winfo_height()
        if width <= 1 or height <= 1:  # not mapped yet
            width, height = int(self.cget("width")), int(self.cget("height"))
        return width, height

    def _flat(self, coords: Iterable[float]) -> List[float]:
        out: List[float] = []
        for i, value in enumerate(coords):
            out.append((self._ox if i % 2 == 0 else self._oy) + value * self.zoom)
        return out

    # -- appearance --------------------------------------------------------
    def apply_theme(self, workspace: str, paper: str, grid: str, accent: str,
                    hint: str, frame: str) -> None:
        self._colors = {"workspace": workspace, "paper": paper, "grid": grid,
                        "accent": accent, "hint": hint, "frame": frame}
        self.configure(bg=workspace)
        self.itemconfigure("paper", fill=paper)
        self.itemconfigure("mask", fill=workspace)
        self.itemconfigure("frame", outline=frame)
        self.itemconfigure("grid", fill=grid)
        self.itemconfigure("handle", outline=accent)
        self.itemconfigure("selbox", outline=accent)
        self.itemconfigure("hint", fill=hint)

    def set_grid(self, visible: bool) -> None:
        self._grid_visible = visible
        self._apply_view()

    @property
    def grid_visible(self) -> bool:
        return self._grid_visible

    def set_hint(self, text: Optional[str]) -> None:
        """Faint centred text shown on an empty canvas (None to hide)."""
        if text == self._hint_text:
            return
        self._hint_text = text
        self.delete("hint")
        if text:
            if self._hint_font is None:
                from .. import theme
                self._hint_font = theme.font(13)
            self.create_text(0, 0, text=text, fill=self._colors["hint"], font=self._hint_font,
                             justify="center", tags=("hint",))
            self._center_hint()

    def _center_hint(self) -> None:
        width, height = self._view_size()
        self.coords("hint", width / 2, height / 2)

    # -- artboard ------------------------------------------------------------
    @property
    def artboard(self) -> Tuple[int, int]:
        return self._art

    def set_artboard(self, width: int, height: int) -> None:
        self._art = (width, height)
        self._auto_fit = True
        self.fit()

    def _ensure_artboard_items(self) -> None:
        if self.find_withtag("paper"):
            return
        c = self._colors
        self.create_rectangle(0, 0, 0, 0, fill=c["paper"], outline="", tags=("paper",))
        for _ in range(4):
            self.create_rectangle(0, 0, 0, 0, fill=c["workspace"], outline="", tags=("mask",))
        self.create_rectangle(0, 0, 0, 0, fill="", outline=c["frame"], tags=("frame",))
        self.tag_lower("paper")

    def _apply_view(self) -> None:
        """Reposition everything after a zoom/pan/resize/artboard change."""
        self._ensure_artboard_items()
        aw, ah = self._art
        x1, y1 = self.to_view(0, 0)
        x2, y2 = self.to_view(aw, ah)
        self.coords("paper", x1, y1, x2, y2)
        self.coords("frame", x1 - 0.5, y1 - 0.5, x2 + 0.5, y2 + 0.5)
        top, bottom, left, right = self.find_withtag("mask")
        self.coords(top, -FAR, -FAR, FAR, y1)
        self.coords(bottom, -FAR, y2, FAR, FAR)
        self.coords(left, -FAR, y1, x1, y2)
        self.coords(right, x2, y1, FAR, y2)
        for layer in self._layers.values():
            self._place(layer)
        self._draw_grid(x1, y1, x2, y2)
        self._place_overlay()
        self._center_hint()
        self.tag_lower("paper")
        self._raise_overlay()
        self.on_view_change()

    def _place(self, layer: _Layer) -> None:
        self.coords(layer.item, *self._flat(layer.coords))
        self.itemconfigure(layer.item, width=self._stroke(layer))

    def _stroke(self, layer: _Layer) -> float:
        return max(1.0, layer.width * self.zoom) if layer.outline else 1.0

    def _draw_grid(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self.delete("grid")
        if not self._grid_visible:
            return
        step = next((s for s in GRID_STEPS if s * self.zoom >= 14), GRID_STEPS[-1])
        width, height = self._view_size()
        vx1, vx2 = max(x1, 0), min(x2, width)
        vy1, vy2 = max(y1, 0), min(y2, height)
        color = self._colors["grid"]
        aw, ah = self._art
        for gx in range(step, aw, step):
            x = x1 + gx * self.zoom
            if vx1 <= x <= vx2:
                self.create_line(x, vy1, x, vy2, fill=color, dash=(2, 4), tags=("grid",))
        for gy in range(step, ah, step):
            y = y1 + gy * self.zoom
            if vy1 <= y <= vy2:
                self.create_line(vx1, y, vx2, y, fill=color, dash=(2, 4), tags=("grid",))

    def _on_configure(self, _event: tk.Event) -> None:
        if self._auto_fit:
            self.fit()
        else:
            self._apply_view()

    # -- zoom and pan ----------------------------------------------------------
    def set_zoom(self, zoom: float, anchor: Optional[Tuple[float, float]] = None) -> None:
        """Zoom, keeping the document point under ``anchor`` (screen coords;
        default: the middle of the view) fixed."""
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        width, height = self._view_size()
        ax, ay = anchor if anchor is not None else (width / 2, height / 2)
        dx, dy = self.to_doc(ax, ay)
        self.zoom = zoom
        self._ox, self._oy = ax - dx * zoom, ay - dy * zoom
        self._auto_fit = False
        self._apply_view()

    def zoom_step(self, direction: int, anchor: Optional[Tuple[float, float]] = None) -> None:
        """Move to the next preset zoom level up (+1) or down (-1)."""
        current = self.zoom
        if direction > 0:
            target = next((z for z in ZOOM_STEPS if z > current * 1.001), MAX_ZOOM)
        else:
            target = next((z for z in reversed(ZOOM_STEPS) if z < current / 1.001), MIN_ZOOM)
        self.set_zoom(target, anchor)

    def fit(self) -> None:
        """Show the whole artboard, centred."""
        width, height = self._view_size()
        aw, ah = self._art
        zoom = min((width - 2 * FIT_MARGIN) / aw, (height - 2 * FIT_MARGIN) / ah)
        self.zoom = max(MIN_ZOOM, min(4.0, zoom))
        self._ox, self._oy = (width - aw * self.zoom) / 2, (height - ah * self.zoom) / 2
        self._auto_fit = True
        self._apply_view()

    def actual_size(self) -> None:
        self.set_zoom(1.0)

    def pan_by(self, dx: float, dy: float) -> None:
        """Scroll the view. Items are shifted in one Tk call, instead of
        recomputing every shape's coordinates (that is only needed on zoom)."""
        if dx == 0 and dy == 0:
            return
        self._ox += dx
        self._oy += dy
        self._auto_fit = False
        self.move("all", dx, dy)
        self._draw_grid(*self._paper_box())
        self._center_hint()
        self._raise_overlay()
        self.on_view_change()

    def _paper_box(self):
        aw, ah = self._art
        return (*self.to_view(0, 0), *self.to_view(aw, ah))

    # -- shapes ------------------------------------------------------------------
    def draw(self, shape_id: int, kind: str, coords: Iterable[float], fill: str, outline: str,
             width: float = 1.0, visible: bool = True, locked: bool = False) -> None:
        """Create the shape's canvas item, or update it if it exists."""
        coords = list(coords)
        layer = self._layers.get(shape_id)
        if layer is None:
            item = self._creators[kind](*self._flat(coords), fill=fill, outline=outline or "")
            layer = _Layer(kind, coords, fill, outline, width, visible, locked, item)
            self._layers[shape_id] = layer
            self._item_to_shape[item] = shape_id
            if kind in ("triangle", "polygon"):
                self.itemconfigure(item, joinstyle="miter")
            self._raise_overlay()
        else:
            layer.coords, layer.fill, layer.outline = coords, fill, outline
            layer.width, layer.visible, layer.locked = width, visible, locked
        self.itemconfigure(layer.item, fill=fill, outline=outline or "",
                           state="normal" if visible else "hidden")
        self._place(layer)

    def erase(self, shape_id: int) -> None:
        layer = self._layers.pop(shape_id, None)
        if layer is not None:
            self._item_to_shape.pop(layer.item, None)
            self.delete(layer.item)

    def clear_shapes(self) -> None:
        self.hide_handles()
        for layer in self._layers.values():
            self.delete(layer.item)
        self._layers.clear()
        self._item_to_shape.clear()

    def restack(self, shape_ids_bottom_to_top: Iterable[int]) -> None:
        for shape_id in shape_ids_bottom_to_top:
            layer = self._layers.get(shape_id)
            if layer is not None:
                self.tag_raise(layer.item)
        self._raise_overlay()

    def _raise_overlay(self) -> None:
        for tag in ("grid", "mask", "frame", "selbox", "handle", "hint"):
            self.tag_raise(tag)

    # -- selection overlay --------------------------------------------------------
    def show_handles(self, points: Iterable[Tuple[float, float]],
                     bbox: Optional[Tuple[float, float, float, float]] = None) -> None:
        """Show a dashed selection box (if ``bbox``) and draggable handles at
        document ``points``. Existing handles are moved rather than recreated,
        so the handle under the pointer keeps working while it is dragged."""
        self._handle_pts = list(points)
        self._sel_bbox = bbox
        self._place_overlay()
        self._raise_overlay()

    def _place_overlay(self) -> None:
        self.delete("selbox")
        if self._sel_bbox is not None:
            x1, y1 = self.to_view(*self._sel_bbox[:2])
            x2, y2 = self.to_view(*self._sel_bbox[2:])
            self.create_rectangle(x1, y1, x2, y2, outline=self._colors["accent"],
                                  dash=(4, 3), tags=("selbox",))
        if len(self._handles) != len(self._handle_pts):
            for item in self._handles:
                self.delete(item)
            self._handles.clear()
            self._handle_index.clear()
            for index in range(len(self._handle_pts)):
                item = self.create_rectangle(0, 0, 0, 0, fill="white",
                                             outline=self._colors["accent"], width=1.5,
                                             tags=("handle",))
                self._handles.append(item)
                self._handle_index[item] = index
        r = HANDLE_RADIUS
        for item, (x, y) in zip(self._handles, self._handle_pts):
            vx, vy = self.to_view(x, y)
            self.coords(item, vx - r + 1, vy - r + 1, vx + r - 1, vy + r - 1)

    def hide_handles(self) -> None:
        self._handle_pts, self._sel_bbox = [], None
        self.delete("selbox")
        for item in self._handles:
            self.delete(item)
        self._handles.clear()
        self._handle_index.clear()

    # -- tools and cursors -----------------------------------------------------------
    def set_draw_mode(self, enabled: bool) -> None:
        """In draw mode the pointer is a crosshair everywhere."""
        self._draw_mode = enabled
        self._update_cursor()

    def set_view_tool(self, tool: Optional[str]) -> None:
        """'hand' (drag pans), 'zoom' (click zooms) or None."""
        self._view_tool = tool
        self._update_cursor()

    def set_space_pan(self, down: bool) -> None:
        """Space held: dragging pans, whatever the tool."""
        self._space_down = down
        self._update_cursor()

    def _update_cursor(self) -> None:
        if self._panning or self._space_down or self._view_tool == "hand":
            cursor = "fleur"
        elif self._view_tool == "zoom":
            cursor = "plus"
        elif self._draw_mode:
            cursor = "crosshair"
        else:
            cursor = self._hover_cursor
        if str(self.cget("cursor")) != cursor:
            self.configure(cursor=cursor)

    # -- hit testing and events ----------------------------------------------------------
    def hit_test(self, x: float, y: float) -> Tuple[str, Optional[int]]:
        """What is at screen point (x, y)? Returns ('handle', index),
        ('shape', id) or ('none', None). The topmost item wins; handles are
        always on top. Shapes outside the artboard are clipped, so not hit."""
        s = HIT_SLOP
        dx, dy = self.to_doc(x, y)
        inside = 0 <= dx <= self._art[0] and 0 <= dy <= self._art[1]
        for item in reversed(self.find_overlapping(x - s, y - s, x + s, y + s)):
            if item in self._handle_index:
                return "handle", self._handle_index[item]
            shape_id = self._item_to_shape.get(item)
            if shape_id is not None and inside and self._layers[shape_id].visible:
                return "shape", shape_id
        return "none", None

    def _pan_active(self) -> bool:
        return self._space_down or self._view_tool == "hand"

    def _press(self, event: tk.Event) -> None:
        if self._pan_active():
            self._pan_start(event)
        elif self._view_tool == "zoom":
            self.zoom_step(-1 if event.state & ALT else 1, (event.x, event.y))
        else:
            kind, value = self.hit_test(event.x, event.y)
            self.on_press(*self.to_doc(event.x, event.y), kind, value)

    def _drag(self, event: tk.Event) -> None:
        if self._panning:
            self._pan_move(event)
        elif self._view_tool != "zoom":
            self.on_drag(*self.to_doc(event.x, event.y), bool(event.state & SHIFT))

    def _release(self, event: tk.Event) -> None:
        if self._panning:
            self._pan_end(event)
        elif self._view_tool != "zoom":
            self.on_release(*self.to_doc(event.x, event.y))

    def _pan_start(self, event: tk.Event) -> None:
        self._panning = True
        self._pan_last = (event.x, event.y)
        self._update_cursor()

    def _pan_move(self, event: tk.Event) -> None:
        if self._panning:
            self.pan_by(event.x - self._pan_last[0], event.y - self._pan_last[1])
            self._pan_last = (event.x, event.y)

    def _pan_end(self, _event: tk.Event) -> None:
        self._panning = False
        self._update_cursor()

    def _wheel(self, event: tk.Event, delta: float) -> None:
        steps = delta / 120.0 if abs(delta) >= 120 else delta / 4.0
        if event.state & CONTROL:
            self.set_zoom(self.zoom * 1.15 ** steps, (event.x, event.y))
        elif event.state & SHIFT:
            self.pan_by(steps * 50, 0)
        else:
            self.pan_by(0, steps * 50)

    def _hover(self, event: tk.Event) -> None:
        self.on_hover(*self.to_doc(event.x, event.y))
        kind, _ = self.hit_test(event.x, event.y)
        self._hover_cursor = {"handle": "sizing", "shape": "fleur"}.get(kind, "")
        self._update_cursor()

    def _context(self, event: tk.Event) -> None:
        kind, value = self.hit_test(event.x, event.y)
        if kind == "shape" and value is not None:
            self.on_context(event.x_root, event.y_root, value)
