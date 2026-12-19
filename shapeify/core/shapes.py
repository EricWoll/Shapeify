"""Shape data model. Pure Python: no tkinter imports anywhere in ``core``."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import List, Tuple

RECTANGLE = "rectangle"
OVAL = "oval"
TRIANGLE = "triangle"
POLYGON = "polygon"

SHAPE_KINDS = (RECTANGLE, OVAL, TRIANGLE, POLYGON)
BOX_KINDS = (RECTANGLE, OVAL)  # defined by two opposite corners

# Number of coordinate values (x, y, x, y, ...) each kind must have.
COORD_COUNT = {RECTANGLE: 4, OVAL: 4, TRIANGLE: 6, POLYGON: 10}

DEFAULT_FILL = "#3b82f6"
DEFAULT_STROKE_WIDTH = 2.0
DEFAULT_SIZE = 50  # half-extent of a shape placed with a single click

# A regular pentagon, scaled to fit a box (computed once).
_PENT = [(math.cos(-math.pi / 2 + 2 * math.pi * i / 5),
          math.sin(-math.pi / 2 + 2 * math.pi * i / 5)) for i in range(5)]
_PX0, _PX1 = min(p[0] for p in _PENT), max(p[0] for p in _PENT)
_PY0, _PY1 = min(p[1] for p in _PENT), max(p[1] for p in _PENT)


@dataclass
class Shape:
    """One drawable shape.

    ``coords`` is a flat ``[x1, y1, x2, y2, ...]`` list. For rectangles and
    ovals it is the two corners of the bounding box; for triangles and
    polygons it is the vertices.
    """

    id: int
    kind: str
    coords: List[float]
    fill: str = DEFAULT_FILL
    outline: str = ""            # stroke color; "" means no stroke
    stroke_width: float = DEFAULT_STROKE_WIDTH
    name: str = ""               # layer name
    visible: bool = True
    locked: bool = False

    def __post_init__(self) -> None:
        if self.kind not in COORD_COUNT:
            raise ValueError(f"unknown shape kind: {self.kind!r}")
        self.coords = [float(c) for c in self.coords]
        if len(self.coords) != COORD_COUNT[self.kind]:
            raise ValueError(
                f"{self.kind} needs {COORD_COUNT[self.kind]} coordinates, "
                f"got {len(self.coords)}"
            )

    def copy(self, **changes) -> "Shape":
        """An independent copy (coords are not shared), with optional changes."""
        changes.setdefault("coords", list(self.coords))
        return replace(self, **changes)

    def points(self) -> List[Tuple[float, float]]:
        return [(self.coords[i], self.coords[i + 1]) for i in range(0, len(self.coords), 2)]

    def bbox(self) -> Tuple[float, float, float, float]:
        xs, ys = self.coords[0::2], self.coords[1::2]
        return min(xs), min(ys), max(xs), max(ys)

    def set_bbox(self, x1: float, y1: float, x2: float, y2: float) -> None:
        """Scale and move the shape so its bounding box becomes the given box."""
        ox1, oy1, ox2, oy2 = self.bbox()
        nx1, nx2 = sorted((x1, x2))
        ny1, ny2 = sorted((y1, y2))
        sx = (nx2 - nx1) / (ox2 - ox1) if ox2 - ox1 > 1e-9 else 1.0
        sy = (ny2 - ny1) / (oy2 - oy1) if oy2 - oy1 > 1e-9 else 1.0
        for i in range(0, len(self.coords), 2):
            self.coords[i] = nx1 + (self.coords[i] - ox1) * sx
            self.coords[i + 1] = ny1 + (self.coords[i + 1] - oy1) * sy

    def move(self, dx: float, dy: float) -> None:
        for i in range(0, len(self.coords), 2):
            self.coords[i] += dx
            self.coords[i + 1] += dy

    # -- reshaping handles ---------------------------------------------------
    def handle_points(self) -> List[Tuple[float, float]]:
        """Where to show drag handles: the 4 corners of a box shape, or the
        vertices of a triangle/polygon."""
        if self.kind in BOX_KINDS:
            x1, y1, x2, y2 = self.coords
            return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        return self.points()

    def drag_handle(self, index: int, x: float, y: float) -> None:
        """Move handle ``index`` (see :meth:`handle_points`) to (x, y)."""
        if not 0 <= index < len(self.handle_points()):
            raise IndexError(f"handle index {index} out of range")
        if self.kind in BOX_KINDS:
            self.coords[0 if index in (0, 3) else 2] = float(x)
            self.coords[1 if index in (0, 1) else 3] = float(y)
        else:
            self.coords[index * 2] = float(x)
            self.coords[index * 2 + 1] = float(y)


def shape_in_box(kind: str, x1: float, y1: float, x2: float, y2: float) -> List[float]:
    """Coordinates for a ``kind`` shape that fills the box between two corners."""
    left, right = sorted((x1, x2))
    top, bottom = sorted((y1, y2))
    if kind in BOX_KINDS:
        return [left, top, right, bottom]
    if kind == TRIANGLE:
        return [(left + right) / 2, top, left, bottom, right, bottom]
    if kind == POLYGON:
        coords: List[float] = []
        for px, py in _PENT:
            coords.append(round(left + (px - _PX0) / (_PX1 - _PX0) * (right - left), 1))
            coords.append(round(top + (py - _PY0) / (_PY1 - _PY0) * (bottom - top), 1))
        return coords
    raise ValueError(f"unknown shape kind: {kind!r}")


def default_coords(kind: str, cx: float, cy: float) -> List[float]:
    """Coordinates for a new default-sized shape centred on (cx, cy)."""
    r = DEFAULT_SIZE
    return shape_in_box(kind, cx - r, cy - r, cx + r, cy + r)
