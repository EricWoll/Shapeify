"""Reading and writing drawings.

Formats (reading detects the format from the content, not the extension):

* ``.shapeify``: the native format, **binary, version 2** (see below). Small
  and fast: about 1/8 the size of the JSON form and 3x quicker to write.
* ``.json``: the same data as readable JSON (version 1 ``.shapeify`` files
  were this, and are still read). Handy for diffs and debugging.
* ``.txt``: the original Shapeify text format, one shape per line
  ``kind|fill|[x1, y1, x2, y2, ...]|outline``. Still read and written (it
  cannot hold layer properties), so old drawings keep working.
* SVG can be written (``dumps_svg``) for use in other programs.

Binary layout (little endian)::

    "SHPF"  version:u8  flags:u8 (bit 0 = payload is zlib-compressed)  crc32:u32
    payload:
      width:u32 height:u32 shape_count:u32 string_count:u32
      string_count x ( length:u32  utf-8 bytes )      <- colors and names, each stored once
      shape_count  x ( kind:u8 flags:u8 (1 visible, 2 locked)
                       fill:u32 stroke:u32 name:u32     <- indexes into the string table
                       stroke_width:f64  coord_count:u32  coords:f64 x coord_count )

``crc32`` covers the payload as stored, so a damaged file is reported as such
instead of loading garbage. Files are written atomically (temp file + rename),
so a crash while saving never destroys the previous version.
"""
from __future__ import annotations

import json
import os
import struct
import tempfile
import zlib
from dataclasses import dataclass
from typing import Iterable, List, Tuple
from xml.sax.saxutils import quoteattr

from .shapes import DEFAULT_STROKE_WIDTH, SHAPE_KINDS, Shape

FORMAT = "shapeify"
VERSION = 1                # version of the JSON form
BINARY_VERSION = 2
MAGIC = b"SHPF"
MAX_PAYLOAD = 1 << 30      # refuse to inflate more than 1 GiB (decompression bombs)
_KINDS = ("rectangle", "oval", "triangle", "polygon")
_HEAD = struct.Struct("<4sBBI")
_COUNTS = struct.Struct("<IIII")
_RECORD = struct.Struct("<BBIIIdI")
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


# -- native binary format ----------------------------------------------------------
def dumps_binary(shapes: Iterable[Shape], size: Tuple[int, int], compress: bool = True) -> bytes:
    shapes = list(shapes)
    strings: List[bytes] = []
    index = {}

    def sid(text: str) -> int:
        i = index.get(text)
        if i is None:
            i = index[text] = len(strings)
            strings.append(text.encode("utf-8"))
        return i

    body = bytearray()
    for s in shapes:
        n = len(s.coords)
        body += _RECORD.pack(_KINDS.index(s.kind), (1 if s.visible else 0) | (2 if s.locked else 0),
                             sid(s.fill), sid(s.outline), sid(s.name), s.stroke_width, n)
        body += struct.pack(f"<{n}d", *s.coords)
    head = bytearray(_COUNTS.pack(size[0], size[1], len(shapes), len(strings)))
    for raw in strings:
        head += struct.pack("<I", len(raw)) + raw
    payload = bytes(head + body)
    if compress:
        payload = zlib.compress(payload, 6)
    return _HEAD.pack(MAGIC, BINARY_VERSION, 1 if compress else 0, zlib.crc32(payload)) + payload


def loads_binary(data: bytes) -> Drawing:
    if len(data) < _HEAD.size or data[:4] != MAGIC:
        raise ShapeFileError("not a Shapeify drawing")
    _, version, flags, crc = _HEAD.unpack_from(data)
    if version > BINARY_VERSION:
        raise ShapeFileError("this drawing was made by a newer version of Shapeify")
    payload = data[_HEAD.size:]
    if zlib.crc32(payload) != crc:
        raise ShapeFileError("the file is damaged (checksum mismatch)")
    if flags & 1:
        try:
            inflater = zlib.decompressobj()
            payload = inflater.decompress(payload, MAX_PAYLOAD)
            if inflater.unconsumed_tail:
                raise ShapeFileError("the file is too large to open")
        except zlib.error:
            raise ShapeFileError("the file is damaged (bad compressed data)") from None
    try:
        return _parse_payload(payload)
    except (struct.error, IndexError, UnicodeDecodeError, ValueError, OverflowError) as err:
        if isinstance(err, ShapeFileError):
            raise
        raise ShapeFileError(f"the file is damaged ({err})") from None


def _parse_payload(payload: bytes) -> Drawing:
    width, height, count, nstrings = _COUNTS.unpack_from(payload, 0)
    for value in (width, height):
        if not 1 <= value <= MAX_SIZE:
            raise ShapeFileError("bad artboard size")
    pos = _COUNTS.size
    # Counts come from the file: bound them by the bytes that exist before looping.
    if nstrings * 4 > len(payload) - pos or count * _RECORD.size > len(payload) - pos:
        raise ShapeFileError("the file is damaged (counts do not fit the data)")
    strings: List[str] = []
    for _ in range(nstrings):
        (length,) = struct.unpack_from("<I", payload, pos)
        pos += 4
        if length > len(payload) - pos:
            raise ShapeFileError("the file is damaged (truncated text)")
        strings.append(payload[pos:pos + length].decode("utf-8"))
        pos += length
    shapes: List[Shape] = []
    unpack, size = _RECORD.unpack_from, _RECORD.size
    for number in range(1, count + 1):
        kind, flags, fill, stroke, name, stroke_width, n = unpack(payload, pos)
        pos += size
        if kind >= len(_KINDS):
            raise ShapeFileError(f"shape {number}: unknown shape kind {kind}")
        if n * 8 > len(payload) - pos:
            raise ShapeFileError(f"shape {number}: truncated coordinates")
        coords = list(struct.unpack_from(f"<{n}d", payload, pos))
        pos += n * 8
        try:
            shapes.append(Shape(0, _KINDS[kind], coords, strings[fill], strings[stroke],
                                stroke_width, strings[name], bool(flags & 1), bool(flags & 2)))
        except ValueError as err:
            raise ShapeFileError(f"shape {number}: {err}") from None
    return Drawing(shapes, (width, height))


# -- SVG (write only) -------------------------------------------------------------------
def dumps_svg(shapes: Iterable[Shape], size: Tuple[int, int], background: str = "") -> str:
    """The drawing as an SVG document (hidden layers are left out)."""
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{size[0]}" height="{size[1]}" '
           f'viewBox="0 0 {size[0]} {size[1]}">']
    if background:
        out.append(f'<rect width="100%" height="100%" fill={quoteattr(background)}/>')
    for s in shapes:
        if not s.visible:
            continue
        paint = (f'fill={quoteattr(s.fill or "none")}'
                 + (f' stroke={quoteattr(s.outline)} stroke-width="{s.stroke_width:g}"' if s.outline else ""))
        title = f"<title>{_xml_text(s.name)}</title>" if s.name else ""
        if s.kind == "rectangle":
            x1, y1, x2, y2 = s.coords
            out.append(f'<rect x="{min(x1, x2):g}" y="{min(y1, y2):g}" width="{abs(x2 - x1):g}" '
                       f'height="{abs(y2 - y1):g}" {paint}>{title}</rect>')
        elif s.kind == "oval":
            x1, y1, x2, y2 = s.coords
            out.append(f'<ellipse cx="{(x1 + x2) / 2:g}" cy="{(y1 + y2) / 2:g}" rx="{abs(x2 - x1) / 2:g}" '
                       f'ry="{abs(y2 - y1) / 2:g}" {paint}>{title}</ellipse>')
        else:
            pts = " ".join(f"{x:g},{y:g}" for x, y in s.points())
            out.append(f'<polygon points="{pts}" stroke-linejoin="miter" {paint}>{title}</polygon>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def _xml_text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# -- any format ---------------------------------------------------------------------------
def loads(text: str) -> Drawing:
    """Parse a drawing given as text (JSON or the legacy text format)."""
    if text.lstrip().startswith("{"):
        return loads_json(text)
    return Drawing(loads_text(text), LEGACY_SIZE)


def loads_bytes(data: bytes) -> Drawing:
    """Parse a drawing in any format, detected from the content."""
    if data[:4] == MAGIC:
        return loads_binary(data)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ShapeFileError("not a Shapeify drawing") from None
    return loads(text)


def _write_atomic(path: str, data: bytes) -> None:
    """Write via a temp file in the same folder, then rename over ``path``."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, temp = tempfile.mkstemp(prefix=".shapeify-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def save_file(path: str, shapes: Iterable[Shape], size: Tuple[int, int]) -> None:
    """Write by extension: ``.txt`` legacy text, ``.json`` readable JSON,
    ``.svg`` SVG, anything else (``.shapeify``) the binary format."""
    shapes = list(shapes)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".txt":
        data = dumps_text(shapes).encode("utf-8")
    elif ext == ".json":
        data = dumps_json(shapes, size).encode("utf-8")
    elif ext == ".svg":
        data = dumps_svg(shapes, size).encode("utf-8")
    else:
        data = dumps_binary(shapes, size)
    _write_atomic(path, data)


def load_file(path: str) -> Drawing:
    with open(path, "rb") as handle:
        return loads_bytes(handle.read())
