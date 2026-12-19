"""Editing behaviour: tools, mouse gestures, style defaults and commands.

The Editor turns "pointer pressed here / dragged there" and "user chose
Duplicate" into Document operations. It has no UI dependency, so all of this
can be tested without a window; the UI just forwards events to it. Coordinates
are document (artboard) pixels.
"""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from .document import Change, Document
from .shapes import DEFAULT_FILL, DEFAULT_STROKE_WIDTH, SHAPE_KINDS, Shape

TOOL_SELECT = "select"
TOOL_HAND = "hand"   # pan the view (handled by the UI)
TOOL_ZOOM = "zoom"   # zoom the view (handled by the UI)
VIEW_TOOLS = (TOOL_HAND, TOOL_ZOOM)
TOOLS = (TOOL_SELECT,) + SHAPE_KINDS + VIEW_TOOLS

# What the pointer was over when pressed.
TARGET_NONE = "none"
TARGET_SHAPE = "shape"    # value: shape id
TARGET_HANDLE = "handle"  # value: handle index of the selected shape

# Change kinds emitted by the Editor itself
TOOL = "tool"    # current tool changed
STYLE = "style"  # default fill / stroke / recent colors changed

DEFAULT_STROKE = "#000000"
MIN_DRAG = 3        # pixels of movement before a press becomes a drag-to-draw
MAX_RECENT = 14

ALIGN_MODES = ("left", "hcenter", "right", "top", "vcenter", "bottom")


class Editor:
    def __init__(self, document: Optional[Document] = None) -> None:
        self.document = document or Document()
        self._tool = TOOL_SELECT
        self._fill = DEFAULT_FILL
        self._stroke = ""                      # "" = no stroke
        self._stroke_width = DEFAULT_STROKE_WIDTH
        self._recent: List[str] = []
        self._listeners: List[Callable[[Change], None]] = []
        self._reset_gesture()

    # -- observation -------------------------------------------------------
    def subscribe(self, listener: Callable[[Change], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _emit(self, kind: str) -> None:
        for listener in list(self._listeners):
            listener(Change(kind))

    # -- tool ----------------------------------------------------------------
    @property
    def tool(self) -> str:
        return self._tool

    def set_tool(self, tool: str) -> None:
        if tool not in TOOLS:
            raise ValueError(f"unknown tool: {tool!r}")
        self._reset_gesture()
        if tool != self._tool:
            self._tool = tool
            self._emit(TOOL)

    # -- default style (used for new shapes; also applied to the selection) ---
    @property
    def fill(self) -> str:
        return self._fill

    @property
    def stroke(self) -> str:
        """Stroke color for new shapes ('' = none)."""
        return self._stroke

    @property
    def stroke_width(self) -> float:
        return self._stroke_width

    @property
    def recent_colors(self) -> Tuple[str, ...]:
        return tuple(self._recent)

    def _editable(self) -> Optional[Shape]:
        shape = self.document.selected
        return shape if shape is not None and not shape.locked else None

    def set_fill(self, color: str, live: bool = False) -> None:
        """Use ``color`` for new shapes and recolour the selected layer.
        ``live=True`` is for a drag (slider, picker): the changes merge into one
        undo step; call :meth:`end_live` when the drag ends."""
        self._fill = color
        self._emit(STYLE)
        shape = self._editable()
        if shape is not None:
            self.document.set_fill(shape.id, color, merge=live)

    def set_stroke(self, color: str, live: bool = False) -> None:
        """Stroke color ('' removes the stroke), for new shapes and the selection."""
        self._stroke = color
        self._emit(STYLE)
        shape = self._editable()
        if shape is not None:
            self.document.set_outline(shape.id, color, merge=live)

    def set_stroke_width(self, width: float, live: bool = False) -> None:
        self._stroke_width = max(0.5, float(width))
        self._emit(STYLE)
        shape = self._editable()
        if shape is not None:
            self.document.set_stroke_width(shape.id, self._stroke_width, merge=live)

    def end_live(self, remember: Optional[str] = None) -> None:
        """A live drag ended: stop merging undo steps, remember the color used."""
        self.document.end_merge()
        if remember:
            self.remember_color(remember)

    def remember_color(self, color: str) -> None:
        color = color.lower()
        if color in self._recent:
            self._recent.remove(color)
        self._recent.insert(0, color)
        del self._recent[MAX_RECENT:]
        self._emit(STYLE)

    def swap_fill_stroke(self) -> None:
        """Swap the two colors (only when there is a stroke to swap with)."""
        if not self._stroke:
            return
        fill, stroke = self._fill, self._stroke
        self.set_fill(stroke)
        self.set_stroke(fill)

    def reset_colors(self) -> None:
        self.set_fill(DEFAULT_FILL)
        self.set_stroke("")

    def toggle_stroke(self) -> None:
        """Turn the stroke on (black) or off."""
        self.set_stroke("" if self._stroke else DEFAULT_STROKE)

    # -- pointer gestures ----------------------------------------------------
    def _reset_gesture(self) -> None:
        self._mode: Optional[str] = None  # 'move' | 'handle' | 'draw'
        self._start = (0.0, 0.0)
        self._last = (0.0, 0.0)
        self._moved = False
        self._active_id: Optional[int] = None
        self._handle = 0

    def press(self, x: float, y: float, target_kind: str = TARGET_NONE,
              target_value: Optional[int] = None) -> None:
        self._reset_gesture()
        self._start = self._last = (x, y)
        doc = self.document
        if self._tool in VIEW_TOOLS:
            return                      # the view handles these
        if self._tool != TOOL_SELECT:
            self._mode = "draw"         # drawing starts anywhere, even over a shape
        elif target_kind == TARGET_HANDLE and self._editable() is not None:
            self._mode, self._handle = "handle", int(target_value or 0)
        elif target_kind == TARGET_SHAPE and target_value is not None:
            doc.select(target_value)
            if not doc.get(target_value).locked:   # a locked layer can be picked, not moved
                self._mode, self._active_id = "move", target_value
        else:
            doc.select(None)

    def drag(self, x: float, y: float, constrain: bool = False) -> None:
        """Pointer moved with the button held. ``constrain`` keeps drawn
        shapes square (equal width and height)."""
        doc = self.document
        if self._mode == "move" and self._active_id is not None:
            dx, dy = x - self._last[0], y - self._last[1]
            if dx or dy:
                self._begin_edit("Move")
                doc.move(self._active_id, dx, dy)
                self._last = (x, y)
        elif self._mode == "handle" and doc.selected_id is not None:
            self._begin_edit("Resize")
            doc.drag_handle(doc.selected_id, self._handle, x, y)
        elif self._mode == "draw":
            sx, sy = self._start
            if constrain:
                side = max(abs(x - sx), abs(y - sy))
                x = sx + (side if x >= sx else -side)
                y = sy + (side if y >= sy else -side)
            if self._active_id is None:
                if max(abs(x - sx), abs(y - sy)) < MIN_DRAG:
                    return
                shape = doc.add_box(self._tool, (sx, sy, x, y), self._fill, self._stroke,
                                    self._stroke_width)
                self._active_id = shape.id
            else:
                doc.set_box(self._active_id, sx, sy, x, y)

    def _begin_edit(self, label: str) -> None:
        if not self._moved:  # one undo step per gesture, and only if it moved
            self.document.checkpoint(label)
            self._moved = True

    def release(self, x: float, y: float) -> None:
        if self._mode == "draw":
            doc = self.document
            shape_id = self._active_id
            if shape_id is None:  # plain click: drop a default-size shape
                shape_id = doc.add(self._tool, (x, y), self._fill, self._stroke,
                                   self._stroke_width).id
            doc.select(shape_id)
            self.set_tool(TOOL_SELECT)  # one shape per tool pick
        self._reset_gesture()

    def cancel(self) -> None:
        """Escape: leave the drawing tool, otherwise deselect."""
        if self._tool != TOOL_SELECT:
            self.set_tool(TOOL_SELECT)
        else:
            self.document.select(None)

    def deselect(self) -> None:
        self.document.select(None)

    # -- commands on the selection --------------------------------------------
    def delete_selected(self) -> None:
        shape = self._editable()
        if shape is not None:
            self.document.remove(shape.id)

    def duplicate_selected(self) -> None:
        if self.document.selected_id is not None:
            copy = self.document.duplicate(self.document.selected_id)
            self.document.select(copy.id)

    def nudge(self, dx: float, dy: float) -> None:
        shape = self._editable()
        if shape is not None:
            self.document.checkpoint("Nudge", "nudge")  # repeated nudges = one step
            self.document.move(shape.id, dx, dy)

    def set_selected_bounds(self, x: float, y: float, w: float, h: float) -> None:
        shape = self._editable()
        if shape is not None:
            self.document.set_bounds(shape.id, x, y, max(1.0, w), max(1.0, h))

    def align_selected(self, mode: str) -> None:
        """Align the selection to the artboard edges or centre."""
        if mode not in ALIGN_MODES:
            raise ValueError(f"unknown alignment: {mode!r}")
        shape = self._editable()
        if shape is None:
            return
        width, height = self.document.size
        x1, y1, x2, y2 = shape.bbox()
        w, h = x2 - x1, y2 - y1
        x, y = x1, y1
        if mode == "left":
            x = 0
        elif mode == "hcenter":
            x = (width - w) / 2
        elif mode == "right":
            x = width - w
        elif mode == "top":
            y = 0
        elif mode == "vcenter":
            y = (height - h) / 2
        elif mode == "bottom":
            y = height - h
        self.document.set_bounds(shape.id, x, y, w, h, label=f"Align {mode}")

    def toggle_visible(self) -> None:
        shape = self.document.selected
        if shape is not None:
            self.document.set_visible(shape.id, not shape.visible)

    def toggle_locked(self) -> None:
        shape = self.document.selected
        if shape is not None:
            self.document.set_locked(shape.id, not shape.locked)

    def bring_to_front(self) -> None:
        self._arrange(self.document.bring_to_front)

    def bring_forward(self) -> None:
        self._arrange(self.document.bring_forward)

    def send_backward(self) -> None:
        self._arrange(self.document.send_backward)

    def send_to_back(self) -> None:
        self._arrange(self.document.send_to_back)

    def _arrange(self, action: Callable[[int], None]) -> None:
        if self._editable() is not None:
            action(self.document.selected_id)

    def undo(self) -> None:
        self.document.undo()

    def redo(self) -> None:
        self.document.redo()

    def new_drawing(self, size: Optional[Tuple[int, int]] = None) -> None:
        self.document.load([], size, label="New Document")
