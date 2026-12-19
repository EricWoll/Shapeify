"""The drawing document: layers (shapes), selection, undo history, notifications."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .shapes import DEFAULT_FILL, DEFAULT_STROKE_WIDTH, Shape, default_coords, shape_in_box

# Change kinds
ADDED = "added"          # shape_id: the new shape
REMOVED = "removed"      # shape_id: the removed shape
UPDATED = "updated"      # shape_id: geometry, colours, name, visibility or lock changed
REORDERED = "reordered"  # z-order changed
SELECTION = "selection"  # selection changed
RESET = "reset"          # everything replaced (open / undo / redo / history jump)
STATE = "state"          # only the saved/modified flag changed

_MODIFYING = (ADDED, REMOVED, UPDATED, REORDERED, RESET)
MAX_HISTORY = 100
DEFAULT_DOC_SIZE = (1280, 720)

Size = Tuple[int, int]


@dataclass(frozen=True)
class Change:
    kind: str
    shape_id: Optional[int] = None


Listener = Callable[[Change], None]
_Snapshot = Tuple[Tuple[Shape, ...], Optional[int]]


class Document:
    """An artboard of a given size holding shapes (layers) bottom-to-top.

    Undo: discrete edits (add, remove, recolour, reorder, rename, ...) record an
    undo step themselves. Continuous edits (``move``, ``drag_handle``,
    ``set_box``) do not, because one gesture makes many of them; whoever drives
    the gesture calls :meth:`checkpoint` once first. Every step has a label,
    which is what a History panel shows.

    Performance: a Shape in the document is never mutated once it is stored;
    every edit swaps in a modified copy. That lets undo snapshots share the
    shapes they have in common (a snapshot is just a tuple of references), so
    a step costs O(layers) pointer copies instead of copying every shape, and
    unchanged shapes can be recognised by identity.
    """

    def __init__(self, size: Size = DEFAULT_DOC_SIZE) -> None:
        self._shapes: List[Shape] = []
        self._by_id: Dict[int, Shape] = {}
        self._size: Size = size
        self._next_id = 1
        self._selected_id: Optional[int] = None
        self._listeners: List[Listener] = []
        self._undo: List[Tuple[_Snapshot, str]] = []   # (state before, label of the edit)
        self._redo: List[Tuple[_Snapshot, str]] = []   # (state after, label of the edit)
        self._origin_label = "Initial State"
        self._last_tag: Optional[str] = None
        self._modified = False
        self._name_counts: Dict[str, int] = {}

    # -- observation -------------------------------------------------------
    def subscribe(self, listener: Listener) -> Callable[[], None]:
        """Register ``listener``; returns a function that unsubscribes it."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _emit(self, kind: str, shape_id: Optional[int] = None) -> None:
        if kind in _MODIFYING:
            self._modified = True
        change = Change(kind, shape_id)
        for listener in list(self._listeners):
            listener(change)

    # -- queries -----------------------------------------------------------
    @property
    def size(self) -> Size:
        """Artboard (width, height) in pixels."""
        return self._size

    @property
    def shapes(self) -> Tuple[Shape, ...]:
        """Shapes ordered bottom to top."""
        return tuple(self._shapes)

    def get(self, shape_id: int) -> Shape:
        """The shape with this id. Treat it as read-only: use the edit methods."""
        try:
            return self._by_id[shape_id]
        except KeyError:
            raise KeyError(f"no shape with id {shape_id}") from None

    def index_of(self, shape_id: int) -> int:
        """Position in the z-order (0 = bottom)."""
        return self._index(shape_id)

    @property
    def selected_id(self) -> Optional[int]:
        return self._selected_id

    @property
    def selected(self) -> Optional[Shape]:
        return None if self._selected_id is None else self.get(self._selected_id)

    @property
    def modified(self) -> bool:
        """True if there are changes since the last load or mark_saved."""
        return self._modified

    def _index(self, shape_id: int) -> int:
        # Search from the top: recently added / edited shapes are the usual targets.
        shapes = self._shapes
        for i in range(len(shapes) - 1, -1, -1):
            if shapes[i].id == shape_id:
                return i
        raise KeyError(f"no shape with id {shape_id}")

    def _swap(self, shape_id: int, new: Shape) -> None:
        """Replace a stored shape by an edited copy (never mutate in place)."""
        self._shapes[self._index(shape_id)] = new
        self._by_id[shape_id] = new

    # -- undo / redo / history ---------------------------------------------
    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def checkpoint(self, label: str = "Edit", tag: Optional[str] = None) -> None:
        """Record an undo step, named ``label``, for the edit about to happen.

        Consecutive checkpoints with the same non-None ``tag`` are merged into
        one step (e.g. repeated arrow-key nudges, or dragging a color slider).
        """
        if tag is not None and tag == self._last_tag:
            return
        self._undo.append((self._snapshot(), label))
        del self._undo[:-MAX_HISTORY]
        self._redo.clear()
        self._last_tag = tag

    def end_merge(self) -> None:
        """Stop merging: the next tagged checkpoint starts a new step."""
        self._last_tag = None

    def history(self) -> Tuple[List[str], int]:
        """(labels of every state, index of the current state). State 0 is the
        initial state; state i is the result of the i-th edit."""
        labels = [self._origin_label] + [label for _, label in self._undo]
        labels += [label for _, label in reversed(self._redo)]
        return labels, len(self._undo)

    def undo(self) -> bool:
        if not self._step_undo():
            return False
        self._emit(RESET)
        return True

    def redo(self) -> bool:
        if not self._step_redo():
            return False
        self._emit(RESET)
        return True

    def jump_to(self, index: int) -> None:
        """Move to history state ``index`` (see :meth:`history`)."""
        _, current = self.history()
        index = max(0, min(index, len(self._undo) + len(self._redo)))
        changed = index != current
        while len(self._undo) > index:
            self._step_undo()
        while len(self._undo) < index:
            self._step_redo()
        if changed:
            self._emit(RESET)

    def _step_undo(self) -> bool:
        if not self._undo:
            return False
        before, label = self._undo.pop()
        self._redo.append((self._snapshot(), label))
        self._apply(before)
        return True

    def _step_redo(self) -> bool:
        if not self._redo:
            return False
        after, label = self._redo.pop()
        self._undo.append((self._snapshot(), label))
        self._apply(after)
        return True

    def _snapshot(self) -> _Snapshot:
        return tuple(self._shapes), self._selected_id

    def _apply(self, snapshot: _Snapshot) -> None:
        shapes, selected = snapshot
        self._shapes = list(shapes)
        self._by_id = {s.id: s for s in shapes}
        self._selected_id = selected if selected in self._by_id else None
        self._last_tag = None

    # -- adding / removing -------------------------------------------------
    def _new_name(self, kind: str) -> str:
        self._name_counts[kind] = self._name_counts.get(kind, 0) + 1
        return f"{kind.title()} {self._name_counts[kind]}"

    def add(self, kind: str, center: Tuple[float, float], fill: str = DEFAULT_FILL,
            outline: str = "", stroke_width: float = DEFAULT_STROKE_WIDTH) -> Shape:
        """Add a default-sized shape of ``kind`` centred on ``center``."""
        return self._add(Shape(0, kind, default_coords(kind, *center), fill, outline,
                               stroke_width), f"Draw {kind.title()}")

    def add_box(self, kind: str, box: Tuple[float, float, float, float],
                fill: str = DEFAULT_FILL, outline: str = "",
                stroke_width: float = DEFAULT_STROKE_WIDTH) -> Shape:
        """Add a shape of ``kind`` filling the box between two corners."""
        return self._add(Shape(0, kind, shape_in_box(kind, *box), fill, outline,
                               stroke_width), f"Draw {kind.title()}")

    def _add(self, shape: Shape, label: str) -> Shape:
        self.checkpoint(label)
        shape.id = self._take_id()
        if not shape.name:
            shape.name = self._new_name(shape.kind)
        self._shapes.append(shape)
        self._by_id[shape.id] = shape
        self._emit(ADDED, shape.id)
        return shape

    def duplicate(self, shape_id: int, offset: Tuple[float, float] = (20, 20)) -> Shape:
        """Copy a shape, offset slightly, on top of everything."""
        source = self.get(shape_id)
        copy = source.copy(name=f"{source.name} copy", locked=False)
        copy.move(*offset)
        return self._add(copy, "Duplicate Layer")

    def remove(self, shape_id: int) -> None:
        self.checkpoint("Delete Layer")
        self._shapes.pop(self._index(shape_id))
        del self._by_id[shape_id]
        was_selected = self._selected_id == shape_id
        if was_selected:
            self._selected_id = None
        self._emit(REMOVED, shape_id)
        if was_selected:
            self._emit(SELECTION)

    def load(self, shapes: Iterable[Shape], size: Optional[Size] = None,
             label: str = "Initial State") -> None:
        """Replace the whole drawing (open / new). Clears undo history and
        marks the document unmodified."""
        self._name_counts = {}
        loaded = [s.copy(id=self._take_id()) for s in shapes]
        for shape in loaded:
            if not shape.name:
                shape.name = self._new_name(shape.kind)
        self._shapes = loaded
        self._by_id = {s.id: s for s in loaded}
        if size is not None:
            self._size = (int(size[0]), int(size[1]))
        self._selected_id = None
        self._undo.clear()
        self._redo.clear()
        self._origin_label = label
        self._last_tag = None
        self._emit(RESET)
        self._modified = False

    def mark_saved(self) -> None:
        self._modified = False
        self._emit(STATE)

    def _take_id(self) -> int:
        shape_id = self._next_id
        self._next_id += 1
        return shape_id

    # -- selection ---------------------------------------------------------
    def select(self, shape_id: Optional[int]) -> None:
        if shape_id is not None and shape_id not in self._by_id:
            raise KeyError(f"no shape with id {shape_id}")
        if shape_id != self._selected_id:
            self._selected_id = shape_id
            self._emit(SELECTION, shape_id)

    # -- continuous edits (caller calls checkpoint() once per gesture) ------
    def move(self, shape_id: int, dx: float, dy: float) -> None:
        new = self.get(shape_id).copy()
        new.move(dx, dy)
        self._swap(shape_id, new)
        self._emit(UPDATED, shape_id)

    def drag_handle(self, shape_id: int, index: int, x: float, y: float) -> None:
        new = self.get(shape_id).copy()
        new.drag_handle(index, x, y)
        self._swap(shape_id, new)
        self._emit(UPDATED, shape_id)

    def set_box(self, shape_id: int, x1: float, y1: float, x2: float, y2: float) -> None:
        """Refit a shape to the box between two corners."""
        shape = self.get(shape_id)
        self._swap(shape_id, shape.copy(coords=shape_in_box(shape.kind, x1, y1, x2, y2)))
        self._emit(UPDATED, shape_id)

    # -- discrete edits ----------------------------------------------------
    def _edit(self, shape_id: int, label: str, attr: str, value, merge: bool = False) -> None:
        shape = self.get(shape_id)
        if getattr(shape, attr) == value:
            return
        self.checkpoint(label, f"{attr}{shape_id}" if merge else None)
        self._swap(shape_id, shape.copy(**{attr: value}))
        self._emit(UPDATED, shape_id)

    def set_fill(self, shape_id: int, color: str, merge: bool = False) -> None:
        """``merge=True`` folds a run of changes (a slider drag) into one step."""
        self._edit(shape_id, "Change Fill", "fill", color, merge)

    def set_outline(self, shape_id: int, color: str, merge: bool = False) -> None:
        """Set the stroke color; an empty string means no stroke."""
        self._edit(shape_id, "Change Stroke", "outline", color, merge)

    def set_stroke_width(self, shape_id: int, width: float, merge: bool = False) -> None:
        self._edit(shape_id, "Change Stroke Width", "stroke_width", float(width), merge)

    def rename(self, shape_id: int, name: str) -> None:
        name = name.strip()
        if name:
            self._edit(shape_id, "Rename Layer", "name", name)

    def set_visible(self, shape_id: int, visible: bool) -> None:
        self._edit(shape_id, "Show Layer" if visible else "Hide Layer", "visible", visible)

    def set_locked(self, shape_id: int, locked: bool) -> None:
        self._edit(shape_id, "Lock Layer" if locked else "Unlock Layer", "locked", locked)

    def set_bounds(self, shape_id: int, x: float, y: float, w: float, h: float,
                   label: str = "Transform") -> None:
        """Scale/move a shape so its bounding box is (x, y, w, h)."""
        shape = self.get(shape_id)
        before = shape.bbox()
        if (x, y, x + w, y + h) == before:
            return
        self.checkpoint(label)
        new = shape.copy()
        new.set_bbox(x, y, x + w, y + h)
        self._swap(shape_id, new)
        self._emit(UPDATED, shape_id)

    # -- z-order -----------------------------------------------------------
    def _move_in_order(self, shape_id: int, new_index: int, label: str) -> None:
        i = self._index(shape_id)
        new_index = max(0, min(len(self._shapes) - 1, new_index))
        if new_index == i:
            return
        self.checkpoint(label)
        self._shapes.insert(new_index, self._shapes.pop(i))
        self._emit(REORDERED, shape_id)

    def bring_forward(self, shape_id: int) -> None:
        self._move_in_order(shape_id, self._index(shape_id) + 1, "Bring Forward")

    def send_backward(self, shape_id: int) -> None:
        self._move_in_order(shape_id, self._index(shape_id) - 1, "Send Backward")

    def bring_to_front(self, shape_id: int) -> None:
        self._move_in_order(shape_id, len(self._shapes) - 1, "Bring to Front")

    def send_to_back(self, shape_id: int) -> None:
        self._move_in_order(shape_id, 0, "Send to Back")
