"""UI tests. They need a display (run under xvfb-run on a headless machine)."""
import os
import tempfile
import unittest
from unittest import mock

import customtkinter as ctk

from shapeify.core import load_file
from shapeify.ui import ShapeifyApp, dialogs, theme

DEMO = os.path.join(os.path.dirname(__file__), "..", "examples", "demo.txt")


class AppTest(unittest.TestCase):
    def setUp(self):
        ctk.set_appearance_mode("dark")
        self.app = ShapeifyApp()
        self.app.root.geometry("1360x860+0+0")
        self.app.root.update()
        self.d, self.e, self.c = self.app.document, self.app.editor, self.app.canvas

    def tearDown(self):
        self.app.root.update()
        self.app.root.destroy()

    def pump(self):
        self.app.root.update()

    def draw(self, tool, a=(100, 100), b=(220, 180)):
        self.e.set_tool(tool)
        self.app.canvas.on_press(*a, "none", None)
        self.app.canvas.on_drag(*b, False)
        self.app.canvas.on_release(*b)
        self.pump()

    def key(self, keysym, **kw):
        self.app.root.event_generate(f"<{keysym}>", **kw)
        self.pump()

    def test_starts_empty_with_hint_and_dark_theme(self):
        self.assertEqual(len(self.d.shapes), 0)
        self.assertTrue(theme.is_dark())
        self.assertTrue(self.c.find_withtag("hint"))
        self.assertEqual(set(self.app.menubar.titles), {"File", "Edit", "Layer", "View", "Help"})

    def test_draw_adds_layer_and_selects_it(self):
        self.draw("rectangle")
        self.assertEqual(len(self.d.shapes), 1)
        self.assertEqual(self.d.selected.kind, "rectangle")
        self.assertFalse(self.c.find_withtag("hint"))
        self.assertEqual(self.app.layers.layers.rows, 1)
        self.assertEqual(self.e.tool, "select")
        self.assertEqual(self.app.history.history._labels[-1], "Draw Rectangle")

    def test_tool_keys_and_typing_guard(self):
        self.app.root.focus_force()
        self.key("KeyPress-o")
        self.assertEqual(self.e.tool, "oval")
        self.key("KeyPress-h")
        self.assertEqual(self.e.tool, "hand")
        self.key("Escape")
        self.assertEqual(self.e.tool, "select")
        self.draw("rectangle")
        self.app.top_dock.show("Properties")
        self.pump()
        entry = self.app.properties._name._entry
        entry.focus_force()
        self.pump()
        self.key("KeyPress-r")  # typing must not switch tools
        self.assertEqual(self.e.tool, "select")

    def test_undo_redo_and_history_jump(self):
        self.draw("rectangle")
        self.draw("oval", (300, 300), (400, 380))
        self.assertEqual(len(self.d.shapes), 2)
        self.e.undo(); self.pump()
        self.assertEqual(len(self.d.shapes), 1)
        self.assertEqual(len(self.c._layers), 1)
        self.e.redo(); self.pump()
        self.app.history.history.on_jump(0)
        self.pump()
        self.assertEqual(len(self.d.shapes), 0)
        self.assertEqual(len(self.c._layers), 0)

    def test_hit_test_prefers_handles_and_respects_artboard(self):
        self.draw("rectangle", (100, 100), (200, 200))
        sid = self.d.selected_id
        hx, hy = self.c.to_view(100, 100)
        self.assertEqual(self.c.hit_test(hx, hy)[0], "handle")
        mx, my = self.c.to_view(150, 150)
        self.assertEqual(self.c.hit_test(mx, my), ("shape", sid))
        self.d.set_bounds(sid, -500, -500, 200, 200)  # entirely off the artboard
        self.pump()
        ox, oy = self.c.to_view(-400, -400)
        self.assertEqual(self.c.hit_test(ox, oy)[0], "none")

    def test_zoom_and_pan(self):
        z0 = self.c.zoom
        self.app.zoom("in"); self.pump()
        self.assertGreater(self.c.zoom, z0)
        self.assertEqual(self.app.status.zoom_text, f"{self.c.zoom * 100:.0f}%")
        self.app.zoom("actual"); self.assertAlmostEqual(self.c.zoom, 1.0)
        ox = self.c.origin[0]
        self.c.pan_by(30, 0)
        self.assertAlmostEqual(self.c.origin[0], ox + 30)
        self.app.zoom("fit")
        self.assertAlmostEqual(self.c.to_doc(*self.c.to_view(123, 45))[0], 123)
        for _ in range(40):
            self.c.zoom_step(1)
        self.assertLessEqual(self.c.zoom, 16.0)

    def test_hand_tool_pans_instead_of_editing(self):
        self.e.set_tool("hand"); self.pump()
        before = self.c.origin
        self.c._press(mock.Mock(x=200, y=200, state=0))
        self.c._drag(mock.Mock(x=230, y=215, state=0))
        self.c._release(mock.Mock(x=230, y=215, state=0))
        self.assertEqual((self.c.origin[0] - before[0], self.c.origin[1] - before[1]), (30, 15))
        self.assertEqual(len(self.d.shapes), 0)

    def test_color_panel_edits_selection_with_one_undo_step(self):
        self.draw("rectangle")
        n = len(self.d.history()[0])
        cp = self.app.color_panel
        for color in ("#ff0000", "#ee0000", "#dd0000"):
            cp.on_change(color, True)
        cp.on_commit("#dd0000")
        self.pump()
        self.assertEqual(self.d.selected.fill, "#dd0000")
        self.assertEqual(len(self.d.history()[0]), n + 1)
        self.assertEqual(self.e.recent_colors[0], "#dd0000")
        self.assertEqual(self.app.toolbox.chip.fill, "#dd0000")

    def test_stroke_target_and_none(self):
        self.draw("oval")
        self.app.set_target("stroke")
        self.app.pick_swatch("#112233")
        self.assertEqual(self.d.selected.outline, "#112233")
        self.app.color_panel.on_none()
        self.assertEqual(self.d.selected.outline, "")

    def test_layers_panel_actions(self):
        self.draw("rectangle"); self.draw("oval", (300, 300), (380, 380))
        a, b = (s.id for s in self.d.shapes)
        lst = self.app.layers.layers
        lst.on_select(a); self.assertEqual(self.d.selected_id, a)
        lst.on_toggle_visible(b); self.assertFalse(self.d.get(b).visible)
        self.assertEqual(self.c.itemcget(self.c._layers[b].item, "state"), "hidden")
        lst.on_toggle_lock(a); self.assertTrue(self.d.get(a).locked)
        lst.on_rename(a, "Sky"); self.assertEqual(self.d.get(a).name, "Sky")
        self.app.layers.buttons["duplicate"].invoke(); self.pump()
        self.assertEqual(len(self.d.shapes), 3)

    def test_properties_edit_bounds(self):
        self.draw("rectangle", (100, 100), (200, 200))
        self.app.properties.on_bounds(10, 20, 50, 60)
        self.pump()
        self.assertEqual(self.d.selected.bbox(), (10, 20, 60, 80))

    def test_open_demo_save_roundtrip_and_title(self):
        self.assertTrue(self.app.open_path(DEMO)); self.pump()
        self.assertEqual(len(self.d.shapes), 29)
        self.assertEqual(self.d.size, (800, 600))
        self.assertEqual(self.c.artboard, (800, 600))
        self.assertIn("demo.txt", self.app.root.title())
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.shapeify")
            with mock.patch.object(dialogs, "ask_save_path", lambda *a, **k: path):
                self.assertTrue(self.app.save_as())
            self.assertFalse(self.d.modified)
            self.assertEqual(len(load_file(path).shapes), 29)

    def test_bad_file_shows_error_and_keeps_document(self):
        self.draw("rectangle")
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.txt")
            with open(bad, "w") as f:
                f.write("nonsense")
            with mock.patch.object(dialogs, "show_error") as err:
                self.assertFalse(self.app.open_path(bad))
            err.assert_called_once()
        self.assertEqual(len(self.d.shapes), 1)

    def test_new_document_dialog_result_sets_size(self):
        with mock.patch.object(dialogs, "ask_new_size", lambda *a, **k: (640, 480)):
            self.app.new()
        self.pump()
        self.assertEqual(self.d.size, (640, 480))
        self.assertEqual(self.c.artboard, (640, 480))

    def test_start_screen_new_open_recent_and_cancel(self):
        with mock.patch.object(dialogs, "ask_start", lambda *a, **k: ("new", (1024, 768))):
            self.app.show_start_screen()
        self.assertEqual(self.d.size, (1024, 768))
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"SHAPEIFY_CONFIG_DIR": tmp}):
                with mock.patch.object(dialogs, "ask_start", lambda *a, **k: ("open", DEMO)):
                    self.app.show_start_screen()
                self.assertEqual(len(self.d.shapes), 29)
                from shapeify import recent
                self.assertEqual(recent.load(), [os.path.abspath(DEMO)])
        with mock.patch.object(dialogs, "ask_start", side_effect=AssertionError):
            self.app.show_start_screen()       # drawing already open: never asks

    def test_real_dialogs_build_and_return_values(self):
        from shapeify.ui.widgets import NewDocumentDialog, StartDialog
        for make, expect in ((lambda: StartDialog(self.app.root, [DEMO]), ("new", (800, 600))),
                             (lambda: NewDocumentDialog(self.app.root), (800, 600))):
            dlg = make()
            dlg._wvar.set("800"); dlg._hvar.set("600")
            dlg.after(100, lambda d=dlg: d.finish("create" if hasattr(d, "_error") and isinstance(d, StartDialog) else "ok"))
            self.assertEqual(dlg.show(), expect)
        dlg = StartDialog(self.app.root, [DEMO])
        dlg._wvar.set("abc")
        dlg.after(100, lambda: (dlg.finish("create"), dlg.after(50, lambda: dlg.finish(("open", DEMO)))))
        self.assertEqual(dlg.show(), ("open", DEMO))

    def test_start_screen_cancel_keeps_default(self):
        with mock.patch.object(dialogs, "ask_start", lambda *a, **k: None):
            self.assertTrue(self.app.show_start_screen())          # closing later: no change
            self.assertFalse(self.app.show_start_screen(startup=True))  # closing at launch: quit
        self.assertEqual(self.d.size, (1280, 720))

    def test_startup_keeps_asking_until_a_file_opens(self):
        answers = iter([("open", "/does/not/exist.shapeify"), ("new", (640, 480))])
        with mock.patch.object(dialogs, "ask_start", lambda *a, **k: next(answers)), \
                mock.patch.object(dialogs, "show_error"):
            self.assertTrue(self.app.show_start_screen(startup=True))
        self.assertEqual(self.d.size, (640, 480))

    def test_recent_list_order_and_missing_files(self):
        from shapeify import recent
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"SHAPEIFY_CONFIG_DIR": tmp}):
            a, b = os.path.join(tmp, "a.txt"), os.path.join(tmp, "b.txt")
            for p in (a, b):
                open(p, "w").close()
            recent.add(a); recent.add(b); recent.add(a)
            self.assertEqual(recent.load(), [a, b])
            os.remove(b)
            self.assertEqual(recent.load(), [a])

    def test_unsaved_changes_prompt_cancels_new(self):
        self.draw("rectangle")
        with mock.patch.object(dialogs, "ask_save_changes", lambda *a, **k: None):
            self.app.new()
        self.assertEqual(len(self.d.shapes), 1)

    def test_export_png(self):
        self.draw("rectangle")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.png")
            with mock.patch.object(dialogs, "ask_export_path", lambda *a, **k: path):
                self.app.export_png(True)
            self.assertTrue(os.path.getsize(path) > 0)

    def test_export_svg(self):
        self.draw("rectangle")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.svg")
            with mock.patch.object(dialogs, "ask_export_svg_path", lambda *a, **k: path):
                self.app.export_svg()
            self.assertIn("<rect", open(path).read())

    def test_theme_toggle_view_toggles(self):
        self.app.toggle_theme(); self.pump()
        self.assertFalse(theme.is_dark())
        self.app.toggle_theme(); self.assertTrue(theme.is_dark())
        self.app.toggle_grid(); self.assertTrue(self.c.grid_visible)
        self.app.toggle_rulers(); self.assertFalse(self.app.hruler.winfo_ismapped())
        self.app.toggle_panels(); self.pump()
        self.assertFalse(self.app.dock.winfo_ismapped())
        self.app.toggle_panels()

    def test_menus_build_with_correct_enabled_states(self):
        menu = self.app.menubar.menu_for("Edit")
        self.assertEqual(menu.entrycget(0, "state"), "disabled")   # nothing to undo
        self.draw("rectangle")
        menu = self.app.menubar.menu_for("Edit")
        self.assertEqual(menu.entrycget(0, "state"), "normal")
        for title in self.app.menubar.titles:
            self.app.menubar.menu_for(title)

    def test_shortcut_ctrl_j_and_delete(self):
        self.draw("rectangle")
        self.app.root.focus_force()
        self.key("Control-j")
        self.assertEqual(len(self.d.shapes), 2)
        self.key("Delete")
        self.assertEqual(len(self.d.shapes), 1)

    def test_nudge_and_locked_layer(self):
        self.draw("rectangle", (100, 100), (200, 200))
        x0 = self.d.selected.bbox()[0]
        self.app.root.focus_force()
        self.key("Right")
        self.assertEqual(self.d.selected.bbox()[0], x0 + 1)
        self.e.toggle_locked()
        self.key("Right")
        self.assertEqual(self.d.selected.bbox()[0], x0 + 1)


if __name__ == "__main__":
    unittest.main()
