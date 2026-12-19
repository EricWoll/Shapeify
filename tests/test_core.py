"""Core logic tests. These never need tkinter, Pillow or a display."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from shapeify.core import (
    ADDED, ALIGN_MODES, REMOVED, REORDERED, RESET, SELECTION, STATE, UPDATED,
    Document, Drawing, Editor, Shape, ShapeFileError, SHAPE_KINDS, TARGET_HANDLE,
    TARGET_NONE, TARGET_SHAPE, dumps_json, dumps_text, load_file, loads,
    loads_json, loads_text, save_file, shape_in_box,
)

DEMO = os.path.join(os.path.dirname(__file__), "..", "examples", "demo.txt")


class ShapeTests(unittest.TestCase):
    def test_validates_coordinate_count(self):
        with self.assertRaises(ValueError):
            Shape(1, "triangle", [0, 0, 1, 1])
        with self.assertRaises(ValueError):
            Shape(1, "hexagon", [0, 0, 1, 1])

    def test_move_and_copy_is_independent(self):
        s = Shape(1, "rectangle", [0, 0, 10, 10])
        c = s.copy()
        s.move(5, -2)
        self.assertEqual(s.coords, [5, -2, 15, 8])
        self.assertEqual(c.coords, [0, 0, 10, 10])

    def test_box_shape_has_four_corner_handles(self):
        s = Shape(1, "rectangle", [10, 20, 50, 60])
        self.assertEqual(s.handle_points(), [(10, 20), (50, 20), (50, 60), (10, 60)])
        s.drag_handle(2, 70, 90)  # bottom-right corner
        self.assertEqual(s.coords, [10, 20, 70, 90])
        s.drag_handle(0, 0, 5)    # top-left corner
        self.assertEqual(s.coords, [0, 5, 70, 90])
        s.drag_handle(1, 80, 6)   # top-right: moves right edge and top edge
        self.assertEqual(s.coords, [0, 6, 80, 90])
        s.drag_handle(3, 1, 95)   # bottom-left
        self.assertEqual(s.coords, [1, 6, 80, 95])
        with self.assertRaises(IndexError):
            s.drag_handle(4, 0, 0)

    def test_polygon_handles_are_vertices(self):
        s = Shape(1, "triangle", [0, 0, 10, 0, 5, 8])
        self.assertEqual(len(s.handle_points()), 3)
        s.drag_handle(2, 6, 9)
        self.assertEqual(s.coords[4:], [6, 9])

    def test_shape_in_box_fills_box_in_any_corner_order(self):
        for kind in SHAPE_KINDS:
            a = shape_in_box(kind, 10, 20, 110, 70)
            b = shape_in_box(kind, 110, 70, 10, 20)
            self.assertEqual(a, b)
            x1, y1, x2, y2 = Shape(1, kind, a).bbox()
            for got, want in ((x1, 10), (x2, 110), (y1, 20), (y2, 70)):
                self.assertAlmostEqual(got, want, delta=0.1)

    def test_set_bbox_scales_and_moves_any_kind(self):
        for kind in SHAPE_KINDS:
            s = Shape(1, kind, shape_in_box(kind, 0, 0, 100, 50))
            s.set_bbox(200, 100, 400, 300)
            for got, want in zip(s.bbox(), (200, 100, 400, 300)):
                self.assertAlmostEqual(got, want, delta=0.1)

    def test_layer_defaults(self):
        s = Shape(1, "oval", [0, 0, 1, 1])
        self.assertEqual((s.name, s.visible, s.locked, s.outline), ("", True, False, ""))
        self.assertGreater(s.stroke_width, 0)


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.doc = Document()
        self.events = []
        self.doc.subscribe(self.events.append)

    def kinds(self):
        return [e.kind for e in self.events]

    def test_default_size_and_load_size(self):
        self.assertEqual(self.doc.size, (1280, 720))
        self.doc.load([], (800, 600))
        self.assertEqual(self.doc.size, (800, 600))
        self.doc.load([])                     # size kept when not given
        self.assertEqual(self.doc.size, (800, 600))

    def test_add_every_kind_centred_and_named(self):
        for kind in SHAPE_KINDS:
            s = self.doc.add(kind, (400, 300))
            x1, y1, x2, y2 = s.bbox()
            self.assertAlmostEqual((x1 + x2) / 2, 400, delta=1)
            self.assertAlmostEqual((y1 + y2) / 2, 300, delta=1)
        self.assertEqual(self.kinds(), [ADDED] * 4)
        self.assertEqual([s.id for s in self.doc.shapes], [1, 2, 3, 4])
        self.assertEqual([s.name for s in self.doc.shapes],
                         ["Rectangle 1", "Oval 1", "Triangle 1", "Polygon 1"])
        self.assertEqual(self.doc.add("oval", (0, 0)).name, "Oval 2")

    def test_selection_and_removal(self):
        a = self.doc.add("oval", (0, 0))
        self.doc.select(a.id)
        self.doc.remove(a.id)
        self.assertIsNone(self.doc.selected_id)
        self.assertEqual(self.kinds(), [ADDED, SELECTION, REMOVED, SELECTION])
        with self.assertRaises(KeyError):
            self.doc.select(999)

    def test_z_order(self):
        a, b, c = (self.doc.add("rectangle", (0, 0)) for _ in range(3))
        ids = lambda: [s.id for s in self.doc.shapes]
        self.doc.bring_forward(a.id)
        self.assertEqual(ids(), [b.id, a.id, c.id])
        self.doc.bring_forward(c.id)  # already on top: no change
        self.doc.send_backward(c.id)
        self.assertEqual(ids(), [b.id, c.id, a.id])
        self.doc.send_to_back(a.id)
        self.assertEqual(ids(), [a.id, b.id, c.id])
        self.doc.bring_to_front(a.id)
        self.assertEqual(ids(), [b.id, c.id, a.id])
        self.assertEqual(self.kinds().count(REORDERED), 4)

    def test_duplicate_is_offset_named_unlocked_copy_on_top(self):
        a = self.doc.add("oval", (100, 100), fill="#123456", outline="#111111", stroke_width=5)
        self.doc.set_locked(a.id, True)
        self.doc.add("rectangle", (0, 0))
        b = self.doc.duplicate(a.id)
        self.assertNotEqual(a.id, b.id)
        self.assertEqual(b.coords, [c + 20 for c in a.coords])
        self.assertEqual((b.fill, b.outline, b.stroke_width), ("#123456", "#111111", 5))
        self.assertEqual(b.name, "Oval 1 copy")
        self.assertFalse(b.locked)
        self.assertEqual(self.doc.shapes[-1].id, b.id)

    def test_layer_properties_notify_and_ignore_no_ops(self):
        s = self.doc.add("oval", (0, 0))
        n = len(self.events)
        self.doc.rename(s.id, "  Sun  ")
        self.doc.rename(s.id, "   ")             # blank names are ignored
        self.doc.set_visible(s.id, False)
        self.doc.set_locked(s.id, True)
        self.doc.set_stroke_width(s.id, 6)
        self.doc.set_visible(s.id, False)        # already hidden: no event
        self.assertEqual(self.kinds()[n:], [UPDATED] * 4)
        s = self.doc.get(s.id)
        self.assertEqual((s.name, s.visible, s.locked, s.stroke_width), ("Sun", False, True, 6.0))

    def test_snapshots_share_unchanged_shapes_and_never_see_later_edits(self):
        a = self.doc.add_box("rectangle", (0, 0, 10, 10))
        b = self.doc.add_box("oval", (20, 20, 30, 30))
        before = self.doc.get(a.id)
        self.doc.checkpoint("Move")
        self.doc.move(b.id, 5, 5)
        self.assertIs(self.doc.get(a.id), before)          # untouched shape is shared
        self.assertEqual(self.doc.get(b.id).coords, [25, 25, 35, 35])
        self.doc.undo()
        self.assertEqual(self.doc.get(b.id).coords, [20, 20, 30, 30])
        self.doc.redo()
        self.assertEqual(self.doc.get(b.id).coords, [25, 25, 35, 35])

    def test_many_layers_stay_fast(self):
        import time
        start = time.perf_counter()
        for i in range(2000):
            self.doc.add_box("rectangle", (i, i, i + 5, i + 5))
        self.assertLess(time.perf_counter() - start, 3.0)

    def test_set_bounds(self):
        s = self.doc.add_box("rectangle", (0, 0, 100, 50))
        self.doc.set_bounds(s.id, 10, 20, 200, 100)
        self.assertEqual(self.doc.get(s.id).bbox(), (10, 20, 210, 120))
        self.doc.undo()
        self.assertEqual(self.doc.get(s.id).bbox(), (0, 0, 100, 50))

    def test_modified_flag(self):
        self.assertFalse(self.doc.modified)
        s = self.doc.add("oval", (0, 0))
        self.assertTrue(self.doc.modified)
        self.doc.mark_saved()
        self.assertFalse(self.doc.modified)
        self.assertEqual(self.kinds()[-1], STATE)
        self.doc.select(s.id)  # selecting is not an edit
        self.assertFalse(self.doc.modified)
        self.doc.set_fill(s.id, "#000000")
        self.assertTrue(self.doc.modified)

    def test_load_replaces_clears_history_names_and_unmodifies(self):
        a = self.doc.add("oval", (0, 0))
        self.doc.select(a.id)
        self.doc.load([Shape(0, "oval", [0, 0, 1, 1]), Shape(0, "oval", [0, 0, 2, 2], name="Sun")])
        self.assertEqual(self.kinds()[-1], RESET)
        self.assertIsNone(self.doc.selected_id)
        self.assertFalse(self.doc.modified)
        self.assertFalse(self.doc.can_undo)
        ids = [s.id for s in self.doc.shapes]
        self.assertEqual(len(set(ids)), 2)
        self.assertNotIn(a.id, ids)
        self.assertEqual([s.name for s in self.doc.shapes], ["Oval 1", "Sun"])


class UndoTests(unittest.TestCase):
    def setUp(self):
        self.doc = Document()

    def test_undo_redo_add_and_remove(self):
        a = self.doc.add("oval", (0, 0))
        self.doc.remove(a.id)
        self.assertEqual(len(self.doc.shapes), 0)
        self.assertTrue(self.doc.undo())
        self.assertEqual([s.id for s in self.doc.shapes], [a.id])
        self.assertTrue(self.doc.undo())
        self.assertEqual(len(self.doc.shapes), 0)
        self.assertFalse(self.doc.undo())
        self.assertTrue(self.doc.redo())
        self.assertTrue(self.doc.redo())
        self.assertEqual(len(self.doc.shapes), 0)
        self.assertFalse(self.doc.redo())

    def test_undo_restores_layer_properties(self):
        a = self.doc.add("oval", (0, 0))
        self.doc.rename(a.id, "Sun")
        self.doc.set_visible(a.id, False)
        self.doc.undo(); self.doc.undo()
        self.assertEqual((self.doc.get(a.id).name, self.doc.get(a.id).visible), ("Oval 1", True))

    def test_new_edit_clears_redo(self):
        self.doc.add("oval", (0, 0))
        self.doc.undo()
        self.assertTrue(self.doc.can_redo)
        self.doc.add("oval", (0, 0))
        self.assertFalse(self.doc.can_redo)

    def test_snapshots_are_not_aliased(self):
        a = self.doc.add("rectangle", (50, 50))
        self.doc.checkpoint("Move")
        self.doc.move(a.id, 100, 100)
        self.doc.undo()
        self.assertEqual(self.doc.get(a.id).coords, [0, 0, 100, 100])

    def test_same_tag_checkpoints_merge_until_end_merge(self):
        self.doc.add("rectangle", (50, 50))
        for _ in range(5):
            self.doc.checkpoint("Nudge", "nudge")
            self.doc.move(1, 1, 0)
        self.doc.end_merge()
        self.doc.checkpoint("Nudge", "nudge")
        self.doc.move(1, 1, 0)
        self.doc.undo()
        self.assertEqual(self.doc.get(1).coords[0], 5)   # last nudge only
        self.doc.undo()
        self.assertEqual(self.doc.get(1).coords[0], 0)   # the five merged ones

    def test_live_fill_changes_merge_into_one_step(self):
        a = self.doc.add("oval", (0, 0))
        for color in ("#111111", "#222222", "#333333"):
            self.doc.set_fill(a.id, color, merge=True)
        self.assertEqual(self.doc.history()[0], ["Initial State", "Draw Oval", "Change Fill"])
        self.doc.undo()
        self.assertNotEqual(self.doc.get(a.id).fill, "#111111")

    def test_history_is_bounded(self):
        from shapeify.core import MAX_HISTORY
        for _ in range(MAX_HISTORY + 20):
            self.doc.add("oval", (0, 0))
        undone = 0
        while self.doc.undo():
            undone += 1
        self.assertEqual(undone, MAX_HISTORY)

    def test_history_labels_and_jump(self):
        a = self.doc.add("oval", (0, 0))
        self.doc.set_fill(a.id, "#000000")
        self.doc.rename(a.id, "Sun")
        labels, index = self.doc.history()
        self.assertEqual(labels, ["Initial State", "Draw Oval", "Change Fill", "Rename Layer"])
        self.assertEqual(index, 3)
        events = []
        self.doc.subscribe(events.append)
        self.doc.jump_to(1)                               # back to just after drawing
        self.assertEqual(self.doc.history(), (labels, 1))
        self.assertEqual((self.doc.get(a.id).name, self.doc.get(a.id).fill == "#000000"),
                         ("Oval 1", False))
        self.assertEqual([e.kind for e in events], [RESET])   # one redraw, not one per step
        self.doc.jump_to(3)
        self.assertEqual(self.doc.get(a.id).name, "Sun")
        self.doc.jump_to(0)
        self.assertEqual(len(self.doc.shapes), 0)
        self.doc.jump_to(99)                              # clamps to the newest state
        self.assertEqual(self.doc.history()[1], 3)
        n = len(events)
        self.doc.jump_to(3)                               # already there: no event
        self.assertEqual(len(events), n)

    def test_history_after_undo_keeps_redo_entries_in_order(self):
        self.doc.add("oval", (0, 0)); self.doc.add("rectangle", (0, 0))
        self.doc.undo(); self.doc.undo()
        self.assertEqual(self.doc.history(), (["Initial State", "Draw Oval", "Draw Rectangle"], 0))

    def test_history_origin_label(self):
        self.doc.load([], label="Open")
        self.assertEqual(self.doc.history()[0][0], "Open")


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.ed = Editor()
        self.doc = self.ed.document

    def draw(self, tool, x1, y1, x2, y2, constrain=False):
        self.ed.set_tool(tool)
        self.ed.press(x1, y1)
        self.ed.drag((x1 + x2) / 2, (y1 + y2) / 2, constrain)
        self.ed.drag(x2, y2, constrain)
        self.ed.release(x2, y2)

    def test_drag_to_draw_selects_and_returns_to_select_tool(self):
        self.draw("rectangle", 10, 10, 110, 60)
        self.assertEqual(len(self.doc.shapes), 1)
        self.assertEqual(self.doc.shapes[0].coords, [10, 10, 110, 60])
        self.assertEqual(self.doc.selected_id, self.doc.shapes[0].id)
        self.assertEqual(self.ed.tool, "select")

    def test_drag_to_draw_in_any_direction_is_one_undo_step(self):
        self.draw("oval", 200, 200, 100, 120)
        self.assertEqual(self.doc.shapes[0].coords, [100, 120, 200, 200])
        self.doc.undo()
        self.assertEqual(len(self.doc.shapes), 0)

    def test_shift_constrains_to_square(self):
        self.draw("rectangle", 0, 0, 100, 40, constrain=True)
        self.assertEqual(self.doc.shapes[0].coords, [0, 0, 100, 100])

    def test_click_places_default_size_shape(self):
        self.ed.set_tool("triangle")
        self.ed.press(300, 200)
        self.ed.release(300, 200)
        x1, y1, x2, y2 = self.doc.shapes[0].bbox()
        self.assertEqual(((x1 + x2) / 2, (y1 + y2) / 2), (300, 200))
        self.assertGreater(x2 - x1, 20)

    def test_tiny_jitter_counts_as_click(self):
        self.ed.set_tool("oval")
        self.ed.press(100, 100)
        self.ed.drag(101, 101)
        self.ed.release(101, 101)
        x1, _, x2, _ = self.doc.shapes[0].bbox()
        self.assertGreater(x2 - x1, 20)

    def test_new_shapes_use_default_style(self):
        self.ed.set_fill("#112233")
        self.ed.set_stroke("#ffffff")
        self.ed.set_stroke_width(6)
        self.draw("rectangle", 0, 0, 50, 50)
        s = self.doc.shapes[0]
        self.assertEqual((s.fill, s.outline, s.stroke_width), ("#112233", "#ffffff", 6.0))

    def test_drawing_over_existing_shape_draws_instead_of_selecting(self):
        self.draw("rectangle", 0, 0, 100, 100)
        first = self.doc.shapes[0]
        self.ed.set_tool("oval")
        self.ed.press(50, 50, TARGET_SHAPE, first.id)
        self.ed.drag(80, 80)
        self.ed.release(80, 80)
        self.assertEqual(len(self.doc.shapes), 2)
        self.assertEqual(first.coords, [0, 0, 100, 100])

    def test_view_tools_do_not_edit(self):
        self.draw("rectangle", 0, 0, 100, 100)
        for tool in ("hand", "zoom"):
            self.ed.set_tool(tool)
            self.ed.press(50, 50, TARGET_SHAPE, self.doc.shapes[0].id)
            self.ed.drag(90, 90)
            self.ed.release(90, 90)
        self.assertEqual(self.doc.shapes[0].coords, [0, 0, 100, 100])
        self.assertEqual(len(self.doc.shapes), 1)

    def test_move_is_one_labelled_undo_step_and_click_alone_is_not_an_edit(self):
        self.draw("rectangle", 0, 0, 100, 100)
        s = self.doc.shapes[0]
        self.doc.select(None)
        self.doc.mark_saved()
        self.ed.press(50, 50, TARGET_SHAPE, s.id)
        self.ed.release(50, 50)
        self.assertEqual(self.doc.selected_id, s.id)
        self.assertFalse(self.doc.modified)
        self.ed.press(50, 50, TARGET_SHAPE, s.id)
        self.ed.drag(60, 55)
        self.ed.drag(80, 70)
        self.ed.release(80, 70)
        self.assertEqual(self.doc.get(s.id).coords, [30, 20, 130, 120])
        self.assertEqual(self.doc.history()[0][-1], "Move")
        self.doc.undo()
        self.assertEqual(self.doc.get(s.id).coords, [0, 0, 100, 100])

    def test_handle_drag_reshapes_selected_shape(self):
        self.draw("rectangle", 0, 0, 100, 100)
        s = self.doc.shapes[0]
        self.ed.press(100, 100, TARGET_HANDLE, 2)
        self.ed.drag(150, 120)
        self.ed.release(150, 120)
        self.assertEqual(self.doc.get(s.id).coords, [0, 0, 150, 120])
        self.assertEqual(self.doc.history()[0][-1], "Resize")
        self.doc.undo()
        self.assertEqual(self.doc.get(s.id).coords, [0, 0, 100, 100])

    def test_locked_layer_can_be_selected_but_not_changed(self):
        self.draw("rectangle", 0, 0, 100, 100)
        s = self.doc.shapes[0]
        self.doc.set_locked(s.id, True)
        self.doc.select(None)
        self.ed.press(50, 50, TARGET_SHAPE, s.id)
        self.ed.drag(90, 90)
        self.ed.release(90, 90)
        self.assertEqual(self.doc.selected_id, s.id)
        self.assertEqual(s.coords, [0, 0, 100, 100])
        self.ed.press(100, 100, TARGET_HANDLE, 2)
        self.ed.drag(150, 150)
        self.ed.release(150, 150)
        self.assertEqual(s.coords, [0, 0, 100, 100])
        self.ed.nudge(5, 5); self.ed.set_fill("#000000"); self.ed.delete_selected()
        self.ed.bring_to_front(); self.ed.align_selected("left")
        self.ed.set_selected_bounds(5, 5, 5, 5)
        self.assertEqual((len(self.doc.shapes), s.coords, s.fill == "#000000"),
                         (1, [0, 0, 100, 100], False))
        self.assertEqual(self.ed.fill, "#000000")         # defaults still change

    def test_background_click_deselects_and_escape(self):
        self.draw("rectangle", 0, 0, 100, 100)
        self.ed.press(500, 500, TARGET_NONE)
        self.assertIsNone(self.doc.selected_id)
        self.ed.set_tool("oval")
        self.ed.cancel()
        self.assertEqual(self.ed.tool, "select")
        self.doc.select(self.doc.shapes[0].id)
        self.ed.cancel()
        self.assertIsNone(self.doc.selected_id)

    def test_fill_applies_to_selection_and_future_shapes(self):
        self.draw("rectangle", 0, 0, 100, 100)
        self.ed.set_fill("#0000ff")
        self.assertEqual(self.doc.shapes[0].fill, "#0000ff")
        self.draw("oval", 0, 0, 50, 50)
        self.assertEqual(self.doc.shapes[1].fill, "#0000ff")
        self.doc.select(None)
        self.ed.set_fill("#00ff00")  # nothing selected: only the default changes
        self.assertEqual(self.doc.shapes[0].fill, "#0000ff")

    def test_live_color_drag_is_one_undo_step_and_remembers_color(self):
        self.draw("rectangle", 0, 0, 100, 100)
        for c in ("#101010", "#202020", "#303030"):
            self.ed.set_fill(c, live=True)
        self.ed.end_live("#303030")
        self.assertEqual(self.doc.history()[0].count("Change Fill"), 1)
        self.assertEqual(self.ed.recent_colors, ("#303030",))
        self.ed.remember_color("#AABBCC"); self.ed.remember_color("#303030")
        self.assertEqual(self.ed.recent_colors, ("#303030", "#aabbcc"))
        for i in range(30):
            self.ed.remember_color(f"#0000{i:02x}")
        self.assertEqual(len(self.ed.recent_colors), 14)

    def test_stroke_toggle_swap_and_reset(self):
        self.draw("rectangle", 0, 0, 100, 100)
        self.ed.toggle_stroke()
        self.assertEqual(self.doc.shapes[0].outline, "#000000")
        self.ed.toggle_stroke()
        self.assertEqual(self.doc.shapes[0].outline, "")
        self.ed.swap_fill_stroke()                          # no stroke: nothing to swap
        self.assertEqual(self.ed.stroke, "")
        self.ed.set_fill("#ff0000"); self.ed.set_stroke("#0000ff")
        self.ed.swap_fill_stroke()
        self.assertEqual((self.doc.shapes[0].fill, self.doc.shapes[0].outline), ("#0000ff", "#ff0000"))
        self.ed.reset_colors()
        self.assertEqual(self.ed.stroke, "")

    def test_nudge_merges_into_one_undo_step_and_duplicate_selects_copy(self):
        self.draw("rectangle", 0, 0, 100, 100)
        for _ in range(3):
            self.ed.nudge(1, 0)
        self.assertEqual(self.doc.shapes[0].coords[0], 3)
        self.ed.duplicate_selected()
        self.assertEqual(len(self.doc.shapes), 2)
        self.assertEqual(self.doc.selected_id, self.doc.shapes[1].id)
        self.ed.undo(); self.ed.undo()
        self.assertEqual(self.doc.shapes[0].coords[0], 0)

    def test_set_bounds_enforces_minimum_size(self):
        self.draw("rectangle", 0, 0, 100, 100)
        self.ed.set_selected_bounds(10, 10, 0, -5)
        self.assertEqual(self.doc.shapes[0].bbox(), (10, 10, 11, 11))

    def test_align_to_artboard(self):
        self.doc.load([], (1000, 500))
        self.draw("rectangle", 100, 100, 200, 160)          # 100 x 60
        s = self.doc.shapes[0]
        expect = {"left": (0, 100), "hcenter": (450, 100), "right": (900, 100),
                  "top": (100, 0), "vcenter": (100, 220), "bottom": (100, 440)}
        self.assertEqual(set(expect), set(ALIGN_MODES))
        for mode, (x, y) in expect.items():
            self.doc.select(s.id)
            self.ed.set_selected_bounds(100, 100, 100, 60)
            self.ed.align_selected(mode)
            self.assertEqual(self.doc.get(s.id).bbox()[:2], (x, y), mode)
        self.assertEqual(self.doc.history()[0][-1], "Align bottom")
        with self.assertRaises(ValueError):
            self.ed.align_selected("middle")

    def test_toggle_visible_and_locked(self):
        self.draw("rectangle", 0, 0, 100, 100)
        self.ed.toggle_visible(); self.ed.toggle_locked()
        self.assertEqual((self.doc.shapes[0].visible, self.doc.shapes[0].locked), (False, True))
        self.ed.toggle_visible(); self.ed.toggle_locked()
        self.assertEqual((self.doc.shapes[0].visible, self.doc.shapes[0].locked), (True, False))

    def test_commands_without_selection_do_nothing(self):
        self.ed.delete_selected(); self.ed.duplicate_selected(); self.ed.nudge(1, 1)
        self.ed.bring_to_front(); self.ed.align_selected("left"); self.ed.toggle_visible()
        self.assertEqual(len(self.doc.shapes), 0)
        with self.assertRaises(ValueError):
            self.ed.set_tool("hexagon")

    def test_new_drawing_sets_size_and_label(self):
        self.draw("rectangle", 0, 0, 10, 10)
        self.ed.new_drawing((640, 480))
        self.assertEqual((self.doc.size, len(self.doc.shapes)), ((640, 480), 0))
        self.assertEqual(self.doc.history()[0], ["New Document"])


class StorageTests(unittest.TestCase):
    def sample(self):
        return [Shape(1, "rectangle", [1, 2, 3.5, 4], "#ffffff", "#000000", 3.0, "Box", True, False),
                Shape(2, "polygon", [0, 0, 1, 1, 2, 2, 3, 3, 4, 4], "red", "", 1.0, "Poly", False, True)]

    def test_json_round_trip_keeps_everything(self):
        drawing = loads(dumps_json(self.sample(), (1920, 1080)))
        self.assertEqual(drawing.size, (1920, 1080))
        key = lambda s: (s.kind, s.coords, s.fill, s.outline, s.stroke_width, s.name, s.visible, s.locked)
        self.assertEqual([key(s) for s in drawing.shapes], [key(s) for s in self.sample()])

    def test_text_round_trip(self):
        shapes = loads_text(dumps_text(self.sample()))
        self.assertEqual([(s.kind, s.coords, s.fill, s.outline) for s in shapes],
                         [(s.kind, s.coords, s.fill, s.outline) for s in self.sample()])

    def test_loads_detects_format(self):
        self.assertEqual(loads(dumps_json([], (10, 20))).size, (10, 20))
        old = loads("oval|red|[0,0,1,1]|\n")
        self.assertEqual((len(old.shapes), old.size), (1, (800, 600)))

    def test_loads_original_demo_file(self):
        drawing = load_file(DEMO)
        self.assertEqual(len(drawing.shapes), 29)
        self.assertEqual(drawing.size, (800, 600))
        self.assertEqual(drawing.shapes[0].kind, "rectangle")
        self.assertEqual(drawing.shapes[0].coords, [-73.0, -3.0, 834.0, 362.0])
        self.assertEqual(drawing.shapes[0].fill, "#5c88fc")

    def test_save_picks_format_by_extension_and_overwrites(self):
        with tempfile.TemporaryDirectory() as folder:
            native = os.path.join(folder, "a.shapeify")
            legacy = os.path.join(folder, "a.TXT")
            for _ in range(2):                              # twice: must overwrite, not append
                save_file(native, self.sample(), (300, 200))
                save_file(legacy, self.sample(), (300, 200))
            with open(native, "rb") as handle:
                self.assertEqual(handle.read(4), b"SHPF")      # native files are binary now
            self.assertEqual(len(load_file(native).shapes), 2)
            self.assertEqual(load_file(native).size, (300, 200))
            with open(legacy) as handle:
                self.assertEqual(len(handle.read().splitlines()), 2)
            self.assertEqual(load_file(legacy).size, (800, 600))

    def test_bad_text_raises_with_line_number(self):
        for bad in ["oval|red|[1,2]|", "oval|red|[1,2,3,4]", "blob|red|[1,2,3,4]|",
                    "oval|red|not-a-list|", "oval|red|[1,2,3,\"x\"]|"]:
            with self.assertRaises(ShapeFileError, msg=bad) as ctx:
                loads("oval|red|[0,0,1,1]|\n" + bad)
            self.assertIn("line 2", str(ctx.exception))

    def test_bad_json_is_rejected_with_clear_errors(self):
        good = json.loads(dumps_json(self.sample(), (100, 100)))
        def mutate(fn):
            data = json.loads(json.dumps(good)); fn(data); return json.dumps(data)
        cases = {
            "not json": "{ nope",
            "wrong format": mutate(lambda d: d.update(format="other")),
            "newer version": mutate(lambda d: d.update(version=99)),
            "bad size": mutate(lambda d: d.update(width=0)),
            "huge size": mutate(lambda d: d.update(height=10 ** 9)),
            "no shapes": mutate(lambda d: d.pop("shapes")),
            "bad kind": mutate(lambda d: d["shapes"][1].update(kind="blob")),
            "bad coords": mutate(lambda d: d["shapes"][1].update(coords=[1, 2])),
            "bad width": mutate(lambda d: d["shapes"][0].update(stroke_width="thick")),
        }
        for name, text in cases.items():
            with self.assertRaises(ShapeFileError, msg=name):
                loads(text)
        with self.assertRaises(ShapeFileError) as ctx:
            loads(cases["bad kind"])
        self.assertIn("shape 2", str(ctx.exception))

    def test_core_does_not_import_ui_packages(self):
        # Fresh interpreter, so other tests' imports can't interfere.
        code = ("import sys, shapeify.core; "
                "bad = [m for m in ('tkinter', 'customtkinter', 'PIL') if m in sys.modules]; "
                "sys.exit(len(bad))")
        root = os.path.join(os.path.dirname(__file__), "..")
        result = subprocess.run([sys.executable, "-c", code], cwd=root)
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()


class BinaryFormatTests(unittest.TestCase):
    def sample(self):
        return [Shape(1, "rectangle", [1.5, 2.25, 100, 50.125], "#ff0000", "#000000", 0.1, "Sk\u00fdlight \u2603"),
                Shape(2, "polygon", [0, 0, 10, 0, 12, 7, 5, 11, -3, 6], "#00ff00", "", 2.0, "", False, True),
                Shape(3, "oval", [5, 5, 9, 9], "", "#123456", 24.0, "Hole")]

    def test_roundtrip_is_exact(self):
        from shapeify.core import dumps_binary, loads_binary
        for compress in (True, False):
            drawing = loads_binary(dumps_binary(self.sample(), (1920, 1080), compress))
            self.assertEqual(drawing.size, (1920, 1080))
            for a, b in zip(self.sample(), drawing.shapes):
                self.assertEqual((a.kind, a.coords, a.fill, a.outline, a.stroke_width, a.name, a.visible, a.locked),
                                 (b.kind, b.coords, b.fill, b.outline, b.stroke_width, b.name, b.visible, b.locked))

    def test_smaller_than_json_and_empty_drawing(self):
        from shapeify.core import dumps_binary, loads_binary
        many = [Shape(i, "rectangle", [i, i, i + 5, i + 5], "#3b82f6", "", 2.0, f"Rectangle {i}") for i in range(500)]
        self.assertLess(len(dumps_binary(many, (800, 600))) * 5, len(dumps_json(many, (800, 600))))
        self.assertEqual(loads_binary(dumps_binary([], (10, 10))).shapes, [])

    def test_old_formats_still_load_via_load_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_json = os.path.join(tmp, "old.shapeify")
            with open(old_json, "w") as f:
                f.write(dumps_json(self.sample(), (300, 200)))      # version-1 file
            self.assertEqual(len(load_file(old_json).shapes), 3)
            self.assertEqual(load_file(old_json).size, (300, 200))
            self.assertEqual(len(load_file(DEMO).shapes), 29)         # legacy .txt

    def test_extension_picks_format(self):
        from shapeify.core.storage import MAGIC
        with tempfile.TemporaryDirectory() as tmp:
            for name, check in (("a.shapeify", lambda b: b[:4] == MAGIC), ("a.json", lambda b: b[:1] == b"{"),
                                ("a.txt", lambda b: b"|" in b), ("a.svg", lambda b: b.startswith(b"<svg"))):
                path = os.path.join(tmp, name)
                save_file(path, self.sample(), (300, 200))
                with open(path, "rb") as f:
                    self.assertTrue(check(f.read()), name)
            self.assertEqual(load_file(os.path.join(tmp, "a.json")).shapes[1].locked, True)

    def test_corrupt_files_are_reported_not_crashed(self):
        import struct, zlib
        from shapeify.core import dumps_binary, loads_bytes
        good = dumps_binary(self.sample(), (100, 100))
        flipped = bytearray(good); flipped[-3] ^= 0xFF
        newer = bytearray(good); newer[4] = 99
        def forge(payload, flags=0):       # valid checksum, hostile content
            return b"SHPF" + bytes([2, flags]) + struct.pack("<I", zlib.crc32(payload)) + payload
        bad = {
            "truncated": good[:len(good) // 2], "flipped byte": bytes(flipped), "newer": bytes(newer),
            "just magic": b"SHPF", "huge shape count": forge(struct.pack("<IIII", 10, 10, 4_000_000_000, 0)),
            "huge string count": forge(struct.pack("<IIII", 10, 10, 0, 4_000_000_000)),
            "bad size": forge(struct.pack("<IIII", 0, 10, 0, 0)),
            "not zlib": forge(b"garbage", flags=1),
            "bad kind": forge(struct.pack("<IIII", 5, 5, 1, 1) + struct.pack("<I", 0)
                              + struct.pack("<BBIIIdI", 9, 1, 0, 0, 0, 1.0, 0)),
            "coords past end": forge(struct.pack("<IIII", 5, 5, 1, 1) + struct.pack("<I", 0)
                                     + struct.pack("<BBIIIdI", 0, 1, 0, 0, 0, 1.0, 1000)),
            "string index out of range": forge(struct.pack("<IIII", 5, 5, 1, 0)
                                               + struct.pack("<BBIIIdI", 0, 1, 7, 0, 0, 1.0, 4) + bytes(32)),
        }
        for label, data in bad.items():
            with self.assertRaises(ShapeFileError, msg=label):
                loads_bytes(data)

    def test_decompression_bomb_is_refused(self):
        import struct, zlib
        from shapeify.core import loads_bytes, storage
        payload = zlib.compress(bytes(2_000_000))
        data = b"SHPF" + bytes([2, 1]) + struct.pack("<I", zlib.crc32(payload)) + payload
        old, storage.MAX_PAYLOAD = storage.MAX_PAYLOAD, 1000
        try:
            with self.assertRaises(ShapeFileError):
                loads_bytes(data)
        finally:
            storage.MAX_PAYLOAD = old

    def test_failed_save_keeps_the_old_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "keep.shapeify")
            save_file(path, self.sample(), (300, 200))
            before = open(path, "rb").read()
            with mock.patch("os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    save_file(path, [], (10, 10))
            self.assertEqual(open(path, "rb").read(), before)
            self.assertEqual(os.listdir(tmp), ["keep.shapeify"])     # no stray temp file

    def test_svg_is_well_formed(self):
        import xml.etree.ElementTree as ET
        from shapeify.core import dumps_svg
        shapes = self.sample() + [Shape(4, "oval", [0, 0, 4, 4], "#fff", "", 1.0, "A & <B>")]
        root = ET.fromstring(dumps_svg(shapes, (300, 200), "#ffffff"))
        tags = [child.tag.split("}")[1] for child in root]
        self.assertEqual(tags, ["rect", "rect", "ellipse", "ellipse"])   # background + 3 visible shapes
        self.assertEqual(root.get("width"), "300")
