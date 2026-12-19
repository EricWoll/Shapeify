# Shapeify

A shape editor with a Photoshop / Krita-style interface, built with Python,
tkinter, [customtkinter](https://github.com/TomSchimansky/CustomTkinter) and
Pillow. Dark by default, with a light option (View > Light Interface).

## Install and run

    pip install -r requirements.txt     # customtkinter + pillow
    python main.py                      # or: python -m shapeify [file]

On launch only a start screen is shown (closing it quits); it offers a new canvas (presets or custom size), Open, and
recent files (also File > Start Screen). Pass a file to skip it:
`python -m shapeify drawing.shapeify`.

Needs Python 3.9+ with tkinter. On some Linux distributions tkinter is a
separate package (`python3-tk`), and a system-packaged Pillow may need
`python3-pil.imagetk`.

Why the extra packages: **customtkinter** provides the themed widgets (buttons,
sliders, tabs); **Pillow** draws the anti-aliased icons, the color picker image
and PNG export.

## The interface

- **Menu bar**: File, Edit, Layer, View, Help (every item shows its shortcut).
- **Options bar**: changes with the tool: align buttons for Move, stroke
  switch and width for the shape tools, zoom buttons for Hand and Zoom.
- **Toolbox** (left): Move, Rectangle, Ellipse, Triangle, Polygon, Hand, Zoom,
  and the fill/stroke chip. Click a square to choose which color you are
  editing; double-click for a full color dialog.
- **Canvas**: an artboard of any size on a workspace, with rulers, optional
  grid, zoom (5% to 1600%) and pan. Wheel scrolls, Ctrl+wheel zooms at the
  pointer, middle-drag or Space+drag pans.
- **Panels** (right): Properties (name, X/Y/W/H, colors, stroke width), Color
  (picker, sliders, hex), Swatches (presets and recent colors), Layers (eye,
  lock, thumbnail, double-click to rename) and History (click any step to go
  back or forward to it).
- **Status bar**: zoom controls, document size, pointer position.

## Files

| Extension | What it is |
|---|---|
| `.shapeify` | Native format: compact binary (zlib-compressed, checksummed). About 8x smaller than JSON and 3x faster to write. Holds canvas size and every layer property. |
| `.json` | The same data as readable JSON, for diffs and debugging. |
| `.txt` | The original line-per-shape text format (no names/visibility/lock). |
| `.svg` | Export only (File > Export SVG), for other programs. |

Files are detected by content when opening, so old JSON `.shapeify` files still
open. Saving is atomic (written to a temp file, then renamed), so a crash or a
full disk can never destroy your previous version. **File > Export PNG** writes
an anti-aliased image (optionally transparent).
Note: shapes on screen use Tk's canvas, whose edges are not anti-aliased; the
exported PNG is.

## Keys

| Keys | Action |
|---|---|
| V R O T P H Z | Move, Rectangle, Ellipse, Triangle, Polygon, Hand, Zoom |
| X / D | Swap fill and stroke / default colors |
| Space (hold) | Pan |
| Ctrl+Z, Ctrl+Y | Undo, Redo |
| Ctrl+J, Delete | Duplicate layer, delete layer |
| Ctrl+D, Esc | Deselect |
| Arrow keys (+Shift) | Nudge 1 px (10 px) |
| [ ] (+Ctrl) | Backward / forward (+Shift: to back / to front) |
| F2 | Rename layer |
| Ctrl + / - / 0 / 1 | Zoom in / out / fit / 100% |
| Ctrl+' , Ctrl+R, Tab | Grid, rulers, hide panels |
| Ctrl+N / O / S / Shift+S | New / Open / Save / Save As |

## Layout

    shapeify/
      core/            logic only; no tkinter or other UI imports
        shapes.py        Shape data, handles, fitting shapes to a box
        document.py      layers, z-order, selection, labeled undo history
        editor.py        tools, gestures, default colors, align, commands
        storage.py       .shapeify (binary), .json, legacy .txt, SVG out
      export.py        PNG export (Pillow)
      ui/
        theme.py         light/dark color pairs
        icons.py         anti-aliased icons drawn with Pillow (no image files)
        widgets/         canvas, rulers, menu bar, toolbox, options bar,
                         color/swatch/properties/layer/history panels, dialogs
        dialogs.py       file dialogs and message boxes
        app.py           builds the window and wires widgets to the Editor
    tests/             unittest suite
    examples/demo.txt  a sample drawing

Run the tests (a display is needed for the UI tests; on a headless Linux
machine use `xvfb-run -a`):

    python -m unittest discover -s tests -t .
