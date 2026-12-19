"""Reading and writing drawings.

Two formats:

* ``.shapeify`` (JSON): the native format. Keeps the artboard size and every
  layer property (name, visibility, lock, stroke width).
* ``.txt``: the original Shapeify text format, one shape per line
  ``kind|fill|[x1, y1, x2, y2, ...]|outline``. It is still read and written
  (it cannot hold layer properties), so old drawings keep working.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Iterable, List, Tuple

from .shapes import DEFAULT_STROKE_WIDTH, SHAPE_KINDS, Shape

FORMAT = "shapeify"
VERSION = 1
LEGACY_SIZE = (800, 600)   # the artboard old text files were drawn for
MAX_SIZE = 20000


class ShapeFileError(ValueError):
    """The file is not a valid Shapeify drawing."""


@dataclass
class Drawing:
    shapes: List[Shape]
    size: Tuple[int, int] = LEGACY_SIZE


# -- legacy text format ---------------------------------------------------------
def dumps_text(shapes: Iterable[Shape]) -> str:
    return "".join(f"{s.kind}|{s.fill}|{s.coords}|{s.outline}\n" for s in shapes)


def loads_text(text: str) -> List[Shape]:
    """Parse the text format. Returned shapes have placeholder ids (0)."""
    shapes: List[Shape] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        parts = line.split("|")
        if len(parts) != 4:
            raise ShapeFileError(f"line {number}: expected 4 '|'-separated fields")
        kind, fill, coord_text, outline = parts
        if kind not in SHAPE_KINDS:
            raise ShapeFileError(f"line {number}: unknown shape {kind!r}")
        try:
            coords = json.loads(coord_text)
        except json.JSONDecodeError:
            raise ShapeFileError(f"line {number}: bad coordinate list") from None
        if not _numbers(coords):
            raise ShapeFileError(f"line {number}: coordinates must be numbers")
        try:
            shapes.append(Shape(0, kind, coords, fill, outline))
        except ValueError as err:
            raise ShapeFileError(f"line {number}: {err}") from None
    return shapes


def _numbers(value) -> bool:
    return isinstance(value, list) and all(
        isinstance(c, (int, float)) and not isinstance(c, bool) for c in value)


# -- native JSON format ---------------------------------------------------------
def dumps_json(shapes: Iterable[Shape], size: Tuple[int, int]) -> str:
    return json.dumps({
        "format": FORMAT, "version": VERSION, "width": size[0], "height": size[1],
        "shapes": [{
            "kind": s.kind, "name": s.name, "fill": s.fill, "stroke": s.outline,
            "stroke_width": s.stroke_width, "coords": s.coords,
            "visible": s.visible, "locked": s.locked,
        } for s in shapes],
    }, indent=2) + "\n"


def loads_json(text: str) -> Drawing:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        raise ShapeFileError(f"not valid JSON: {err}") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ShapeFileError("not a Shapeify drawing")
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise ShapeFileError("this drawing was made by a newer version of Shapeify")
    width, height = data.get("width"), data.get("height")
    for value in (width, height):
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= MAX_SIZE:
            raise ShapeFileError("bad artboard size")
    items = data.get("shapes")
    if not isinstance(items, list):
        raise ShapeFileError("missing shapes list")
    shapes: List[Shape] = []
    for number, item in enumerate(items, start=1):
        try:
            if not isinstance(item, dict) or item.get("kind") not in SHAPE_KINDS:
                raise ValueError(f"unknown shape {item.get('kind')!r}" if isinstance(item, dict)
                                 else "not an object")
            if not _numbers(item.get("coords")):
                raise ValueError("coordinates must be numbers")
            width_value = item.get("stroke_width", DEFAULT_STROKE_WIDTH)
            if not isinstance(width_value, (int, float)) or isinstance(width_value, bool):
                raise ValueError("stroke_width must be a number")
            shapes.append(Shape(
                0, item["kind"], item["coords"], str(item.get("fill", "")),
                str(item.get("stroke", "")), float(width_value), str(item.get("name", "")),
                bool(item.get("visible", True)), bool(item.get("locked", False))))
        except ValueError as err:
            raise ShapeFileError(f"shape {number}: {err}") from None
    return Drawing(shapes, (width, height))


# -- either format ---------------------------------------------------------------
def loads(text: str) -> Drawing:
    """Parse a drawing in either format (detected from the content)."""
    if text.lstrip().startswith("{"):
        return loads_json(text)
    return Drawing(loads_text(text), LEGACY_SIZE)


def save_file(path: str, shapes: Iterable[Shape], size: Tuple[int, int]) -> None:
    """Write JSON, or the legacy text format if ``path`` ends in .txt."""
    shapes = list(shapes)
    text = dumps_text(shapes) if path.lower().endswith(".txt") else dumps_json(shapes, size)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def load_file(path: str) -> Drawing:
    with open(path, "r", encoding="utf-8") as handle:
        return loads(handle.read())
