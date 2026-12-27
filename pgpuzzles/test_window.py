"""Tests of window.py, the window code that the games share, with a small stand-in game. Run them with
`python -m unittest pgpuzzles.test_window` in the top folder of the repository."""

import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

from pgpuzzles import window
from pgpuzzles.window import BASE_THEMES, ERASE_TIP, GameWindow, Window, catch_errors, run_game

CONTROLS = [(["Click"], "Pour"), (["←", "→"], "Other level")]


class StandInGame:
    """A game with three levels. A level is cleared after three moves. It saves how many moves were made."""

    def __init__(self):
        self.levels = [1, 2, 3]
        self.level = 1
        self.moves = 0
        self.stars = 2

    def start(self, level=None):
        if level is not None:
            self.level = level
        self.moves = 0

    def move(self):
        self.moves += 1

    @property
    def won(self):
        return self.moves >= 3

    def get_board(self):
        return {"level": self.level, "moves": self.moves}

    def resume(self, board):
        try:
            if board["level"] != self.level or not 0 <= board["moves"] <= 3:
                return False
            self.moves = board["moves"]
        except (KeyError, TypeError):
            return False
        return True


class NoResumeGame(StandInGame):
    """A game that saves only its level, as Pipe Connect does."""

    def __getattribute__(self, name):
        if name in ("resume", "get_board"):
            raise AttributeError(name)
        return super().__getattribute__(name)


class StandInApp(GameWindow):
    THEMES = {mode: {**BASE_THEMES[mode], "frame": "#888888"} for mode in BASE_THEMES}
    TITLE = "Stand-in"
    FONTS = {"extra": (20, "bold")}

    def __init__(self, root, progress_file=None, game=None, theme=None):
        self.numbers_drawn = 0
        self.resets = 0
        super().__init__(root, game or StandInGame(), progress_file, theme)
        self.open_window(*self.get_design_size(660, 600))
        self.reset_board()
        self.apply_theme()

    def make_layout(self):
        self.make_side_layout(660, 600)

    def reset_board(self):
        self.resets += 1
        self.message = ""

    def draw_static(self):
        self.canvas.delete("all")
        self.draw_controls(CONTROLS, 52, 28, 76)
        self.draw_theme_switch()

    def draw(self):
        self.canvas.delete("overlay")

    def draw_numbers(self):
        self.numbers_drawn += 1

    def play(self, moves=1):
        """Makes moves, and keeps the board as a game does after each one."""
        for _ in range(moves):
            self.game.move()
            self.save_board()


class WindowTestCase(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "progress.json"

    def make_app(self, game=None, theme=None):
        return StandInApp(self.root, self.path, game, theme)

    def saved(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def press(self, app, key):
        app.handle_key(key)


class TestWindow(WindowTestCase):
    def test_remember_writes_the_file(self):
        app = self.make_app()
        app.remember(letters=True)
        self.assertEqual(self.saved()["letters"], True)
        self.assertTrue(app.progress["letters"])

    def test_remember_survives_a_file_that_cannot_be_written(self):
        app = StandInApp(self.root, Path(self.folder.name) / "no" / "such" / "folder" / "progress.json")
        app.remember(letters=True)
        self.assertTrue(app.progress["letters"])

    def test_remember_without_a_file_only_keeps_the_value(self):
        app = StandInApp(self.root)
        app.remember(letters=True)
        self.assertTrue(app.progress["letters"])
        self.assertFalse(self.path.exists())

    def test_toggle_theme_saves_the_theme(self):
        app = self.make_app(theme="dark")
        app.toggle_theme()
        self.assertEqual((app.theme, self.saved()["theme"]), ("light", "light"))
        self.assertEqual(app.canvas.cget("bg"), app.THEMES["light"]["page"])
        app.toggle_theme()
        self.assertEqual((app.theme, self.saved()["theme"]), ("dark", "dark"))
        self.assertEqual(self.make_app().theme, "dark")

    def test_theme_is_the_remembered_one_then_the_given_one_then_the_system_one(self):
        self.assertEqual(self.make_app(theme="light").theme, "light")
        self.path.write_text('{"theme": "dark"}', encoding="utf-8")
        self.assertEqual(self.make_app(theme="light").theme, "dark")
        self.path.write_text('{"theme": "pink"}', encoding="utf-8")
        with mock.patch.object(window, "get_system_theme", return_value="light"):
            self.assertEqual(self.make_app().theme, "light")
            self.assertEqual(self.make_app(theme="dark").theme, "dark")

    def test_a_theme_in_the_file_that_is_not_a_name_is_left_out(self):
        with mock.patch.object(window, "get_system_theme", return_value="light"):
            for value in ('["dark"]', '{"dark": 1}', "1", "null", "true"):
                self.path.write_text(f'{{"theme": {value}}}', encoding="utf-8")
                self.assertEqual(self.make_app().theme, "light", value)
                self.assertEqual(self.make_app(theme="dark").theme, "dark", value)

    def test_window_has_a_title_a_canvas_of_its_size_and_fonts(self):
        app = self.make_app()
        self.assertEqual(self.root.title(), "Stand-in")
        self.assertEqual((int(app.canvas.cget("width")), int(app.canvas.cget("height"))), (app.width, app.height))
        self.assertEqual(set(app.fonts), set(window.BASE_FONTS) | {"extra"})
        self.assertEqual(app.fonts["extra"].actual("weight"), "bold")
        self.assertEqual(app.scale(10), round(10 * app.u))

    def test_fonts_are_in_pixels_of_the_window_and_a_game_font_wins_over_a_base_one(self):
        class BigBody(StandInApp):
            FONTS = {"body": (40, "bold")}

        app = self.make_app()
        self.assertEqual(int(app.fonts["body"].cget("size")), -app.scale(window.BASE_FONTS["body"][0]))
        big = BigBody(tk.Toplevel(self.root), self.path)
        self.assertEqual(int(big.fonts["body"].cget("size")), -big.scale(40))
        self.assertEqual(big.fonts["body"].cget("weight"), "bold")

    def test_the_text_scaling_is_set_before_the_fonts_are_made(self):
        steps = []

        class Steps(StandInApp):
            def make_fonts(self):
                steps.append("fonts")
                super().make_fonts()

        with mock.patch.object(window, "set_text_scaling", lambda root, family: steps.append((root, family))):
            app = Steps(self.root, self.path)
        self.assertEqual(steps, [(self.root, app.family), "fonts"])

    def test_the_theme_colors_the_window_and_its_title_bar(self):
        dark = []
        with mock.patch.object(window, "set_title_bar", lambda root, flag: dark.append(flag)):
            app = self.make_app(theme="dark")
            self.assertEqual(self.root.cget("bg"), app.THEMES["dark"]["page"])
            app.toggle_theme()
            self.assertEqual(self.root.cget("bg"), app.THEMES["light"]["page"])
        self.assertEqual(dark, [True, False])

    def test_the_window_fits_a_small_screen_grows_on_a_big_one_and_keeps_its_size(self):
        sizes = []
        for monitor in ((100, 50, 800, 600), (0, 0, 2560, 1440)):
            with mock.patch.object(window, "get_monitor", return_value=monitor):
                app = StandInApp(tk.Toplevel(self.root), self.path)
            self.assertLessEqual(app.width, monitor[2], monitor)
            self.assertLessEqual(app.height, monitor[3], monitor)
            self.assertEqual([int(v) for v in app.root.tk.splitlist(app.root.resizable())], [0, 0])
            sizes.append((app.width, app.height))
        self.assertGreater(sizes[1][1], sizes[0][1])

    def test_side_layout_puts_the_cards_inside_the_window(self):
        app = self.make_app()
        for box in (app.card_box, app.level_box, app.keys_box, app.switch_box):
            self.assertTrue(0 <= box[0] < box[2] <= app.width and 0 <= box[1] < box[3] <= app.height, box)
        self.assertLess(app.level_box[2], app.card_box[0])

    def test_controls_and_the_switch_are_drawn(self):
        app = self.make_app()
        switch = app.canvas.find_withtag("switch")
        self.assertGreater(len(switch), 3)
        texts = [app.canvas.itemcget(item, "text") for item in app.canvas.find_all() if app.canvas.type(item) == "text"]
        for text in ("Click", "←", "→", "Pour", "Other level", "Dark mode"):
            self.assertIn(text, texts)

    def test_the_shared_rows_follow_the_rows_of_the_game(self):
        app = self.make_app()
        rows = ["Pour", "Other level", "Theme", "Erase progress", "Quit"]
        y = {
            app.canvas.itemcget(item, "text"): app.canvas.coords(item)[1]
            for item in app.canvas.find_all() if app.canvas.type(item) == "text"
        }
        heights = [y[row] for row in rows]
        self.assertEqual(heights, sorted(set(heights)))
        self.assertEqual([keys for keys, action in Window.SHARED_CONTROLS], [["T"], ["Esc"]])

    def test_card_has_a_border_only_when_asked(self):
        app = self.make_app()
        app.canvas.delete("all")
        app.draw_card((0, 0, 50, 50), tags="plain")
        app.draw_card((0, 0, 50, 50), tags="framed", outline="#ff0000")
        self.assertEqual({app.canvas.itemcget(i, "outline") for i in app.canvas.find_withtag("plain")}, {""})
        self.assertIn("#ff0000", {app.canvas.itemcget(i, "outline") for i in app.canvas.find_withtag("framed")})

    def test_esc_closes_the_window_and_t_changes_the_theme(self):
        top = tk.Toplevel(self.root)
        app = StandInApp(top, self.path, theme="dark")
        self.assertTrue(app.handle_key("t"))
        self.assertEqual(app.theme, "light")
        self.assertFalse(app.handle_key("x"))
        self.assertTrue(app.handle_key("escape"))
        self.assertFalse(top.winfo_exists())

    def test_closing_the_window_cancels_what_is_planned(self):
        apps = [StandInApp(tk.Toplevel(self.root)) for _ in range(2)]
        planned = {app.root.after(60000, app.draw) for app in apps}
        for app in apps:
            app.handle_key("escape")
        left = self.root.tk.splitlist(self.root.tk.call("after", "info"))
        self.assertEqual(planned & set(left), set())


class TestSmokeTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.destroy)

    def destroy(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def test_an_error_in_a_callback_is_reported_and_closes_the_window(self):
        gave_up = []
        errors = catch_errors(self.root, give_up=lambda: (gave_up.append(1), self.root.destroy()), wait_ms=5000)
        self.root.after(1, lambda: 1 / 0)
        self.root.mainloop()
        self.assertEqual([type(error) for error in errors], [ZeroDivisionError])
        # The error closed the window, not the watchdog.
        self.assertEqual(gave_up, [])

    def test_the_watchdog_closes_the_window(self):
        catch_errors(self.root, wait_ms=20)
        self.root.mainloop()

    def test_the_watchdog_calls_give_up_if_there_is_one(self):
        called = []
        catch_errors(self.root, give_up=lambda: (called.append(1), self.root.destroy()), wait_ms=20)
        self.root.mainloop()
        self.assertEqual(called, [1])


class TestRunGame(unittest.TestCase):
    def setUp(self):
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("no display")

    def close_windows(self):
        """Closes the window that run_game() opened and left open because it ended with an error."""
        try:
            tk._default_root.destroy()
        except (AttributeError, tk.TclError):
            pass

    def run_smoke(self, play):
        """Runs run_game() as the build workflow does, and returns its exit code."""
        self.addCleanup(self.close_windows)
        with mock.patch.object(sys, "argv", ["game", "--smoke-test"]), mock.patch.object(window, "enable_dpi_awareness"):
            try:
                run_game(StandInApp, play)
            except SystemExit as stop:
                return stop.code
        return 0

    def test_a_smoke_test_that_plays_without_errors_exits_with_0(self):
        def play(root, app):
            errors = catch_errors(root)
            root.after(5, root.destroy)
            return errors

        self.assertEqual(self.run_smoke(play), 0)

    def test_a_smoke_test_that_meets_an_error_exits_with_1(self):
        def play(root, app):
            errors = catch_errors(root)
            root.after(5, lambda: 1 / 0)
            return errors

        self.assertEqual(self.run_smoke(play), 1)

    def test_a_smoke_test_that_raises_exits_with_1(self):
        def play(root, app):
            raise RuntimeError("broken")

        self.assertEqual(self.run_smoke(play), 1)

    def test_a_smoke_test_never_gets_the_progress_file(self):
        files = []

        class Recording(StandInApp):
            def __init__(self, root, progress_file=None):
                files.append(progress_file)
                super().__init__(root, progress_file)

        def play(root, app):
            errors = catch_errors(root)
            root.after(5, root.destroy)
            return errors

        self.addCleanup(self.close_windows)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            with mock.patch.object(sys, "argv", ["game", "--smoke-test"]), mock.patch.object(window, "enable_dpi_awareness"):
                run_game(Recording, play, path)
            self.assertFalse(path.exists())
        self.assertEqual(files, [None])

    def test_a_game_that_raises_without_a_smoke_test_raises(self):
        def play(root, app):
            raise RuntimeError("broken")

        self.addCleanup(self.close_windows)
        with mock.patch.object(sys, "argv", ["game"]), mock.patch.object(window, "enable_dpi_awareness"):
            with mock.patch.object(StandInApp, "__init__", side_effect=RuntimeError("broken")):
                with self.assertRaises(RuntimeError):
                    run_game(StandInApp, play, Path("nowhere.json"))


class TestBoards(WindowTestCase):
    def test_a_move_keeps_the_level_and_its_board(self):
        app = self.make_app()
        app.play(2)
        self.assertEqual(self.saved()["level"], 1)
        self.assertEqual(self.saved()["boards"], {"1": {"level": 1, "moves": 2}})
        self.assertNotIn("board", self.saved())

    def test_the_app_starts_on_the_saved_level_with_its_board(self):
        app = self.make_app()
        app.open_level(2)
        app.play(2)
        other = self.make_app()
        self.assertEqual((other.game.level, other.game.moves), (2, 2))

    def test_leaving_a_level_keeps_its_board_and_coming_back_resumes_it(self):
        app = self.make_app()
        app.play(2)
        app.open_level(2)
        self.assertEqual((app.game.level, app.game.moves), (2, 0))
        app.play(1)
        app.open_level(1)
        self.assertEqual((app.game.level, app.game.moves), (1, 2))
        app.open_level(2)
        self.assertEqual((app.game.level, app.game.moves), (2, 1))
        self.assertEqual(self.saved()["boards"], {"1": {"level": 1, "moves": 2}, "2": {"level": 2, "moves": 1}})

    def test_opening_a_level_resets_the_window_and_draws_it(self):
        app = self.make_app()
        resets = app.resets
        app.open_level(2)
        self.assertEqual(app.resets, resets + 1)

    def test_a_level_that_is_not_there_is_ignored(self):
        app = self.make_app()
        app.play(1)
        for level in (0, 4, -1):
            app.open_level(level)
            self.assertEqual((app.game.level, app.game.moves), (1, 1))

    def test_r_restarts_the_level_at_once_and_drops_its_board(self):
        app = self.make_app()
        app.play(2)
        app.open_level(2)
        app.play(1)
        self.press(app, "r")
        self.assertEqual((app.game.level, app.game.moves), (2, 0))
        self.assertEqual(self.saved()["boards"], {"1": {"level": 1, "moves": 2}})
        self.assertEqual(self.saved()["level"], 2)

    def test_a_restarted_level_stays_fresh_when_the_player_goes_back_to_it(self):
        app = self.make_app()
        app.play(2)
        self.press(app, "r")
        app.open_level(2)
        app.open_level(1)
        self.assertEqual(app.game.moves, 0)

    def test_a_cleared_level_drops_its_board_and_starts_fresh_the_next_time(self):
        app = self.make_app()
        app.play(2)
        self.assertIn("1", self.saved()["boards"])
        app.play(1)
        self.assertTrue(app.game.won)
        self.assertNotIn("1", self.saved()["boards"])
        app.open_level(2)
        app.open_level(1)
        self.assertEqual((app.game.level, app.game.moves), (1, 0))

    def test_a_cleared_board_in_the_file_starts_fresh(self):
        self.path.write_text(json.dumps({"level": 1, "boards": {"1": {"level": 1, "moves": 3}}}), encoding="utf-8")
        self.assertEqual(self.make_app().game.moves, 0)

    def test_e_e_forgets_the_stars_and_every_board_and_opens_level_1_fresh(self):
        app = self.make_app()
        app.remember(stars={"1": 3}, theme="light", letters=True)
        app.play(2)
        app.open_level(3)
        app.play(1)
        self.press(app, "e")
        self.assertEqual(app.message, ERASE_TIP)
        self.assertIn("boards", self.saved())
        self.press(app, "e")
        self.assertEqual((app.game.level, app.game.moves), (1, 0))
        saved = self.saved()
        self.assertEqual((saved["level"], saved["theme"], saved["letters"]), (1, "light", True))
        self.assertNotIn("stars", saved)
        self.assertNotIn("boards", saved)
        app.open_level(3)
        self.assertEqual(app.game.moves, 0)

    def test_the_question_to_erase_is_taken_back_by_any_other_key(self):
        app = self.make_app()
        app.remember(stars={"1": 3})
        for other in ("x", "left", "t", "u"):
            self.press(app, "e")
            self.assertEqual(app.message, ERASE_TIP)
            self.press(app, other)
            self.assertEqual(app.message, "", other)
            self.press(app, "e")
            self.assertIn("stars", app.progress, other)
            self.press(app, "x")

    def test_another_message_under_the_board_is_not_the_question(self):
        app = self.make_app()
        app.remember(stars={"1": 3})
        app.message = "Build a bridge between the marked islands."
        self.press(app, "e")
        self.assertEqual(app.message, ERASE_TIP)
        self.assertEqual(self.saved()["stars"], {"1": 3})

    def test_shift_before_e_keeps_the_question(self):
        app = self.make_app()
        app.remember(stars={"1": 3})
        for modifier in ("shift_l", "control_l", "alt_l", "caps_lock"):
            self.press(app, "e")
            self.press(app, modifier)
            self.press(app, "e")
            self.assertNotIn("stars", app.progress, modifier)
            app.remember(stars={"1": 3})

    def test_the_question_to_erase_shows_under_the_board(self):
        app = self.make_app()
        count = app.numbers_drawn
        self.press(app, "e")
        self.assertEqual(app.numbers_drawn, count + 1)
        self.press(app, "x")
        self.assertEqual((app.message, app.numbers_drawn), ("", count + 2))

    def test_an_old_file_with_one_board_is_read_as_the_board_of_its_level_once(self):
        self.path.write_text(json.dumps({"level": 2, "board": {"level": 2, "moves": 2}, "stars": {"1": 3}}), encoding="utf-8")
        app = self.make_app()
        self.assertEqual((app.game.level, app.game.moves), (2, 2))
        self.assertNotIn("board", app.progress)
        self.assertEqual(app.progress["boards"], {"2": {"level": 2, "moves": 2}})
        app.open_level(1)
        self.assertNotIn("board", self.saved())
        self.assertEqual(self.saved()["boards"], {"2": {"level": 2, "moves": 2}})
        self.assertEqual(self.saved()["stars"], {"1": 3})

    def test_the_new_board_of_a_level_wins_over_an_old_one(self):
        self.path.write_text(json.dumps({
            "level": 1, "board": {"level": 1, "moves": 1}, "boards": {"1": {"level": 1, "moves": 2}},
        }), encoding="utf-8")
        self.assertEqual(self.make_app().game.moves, 2)

    def test_an_old_board_of_a_level_that_is_not_there_is_dropped(self):
        self.path.write_text(json.dumps({"level": 9, "board": {"level": 9, "moves": 1}}), encoding="utf-8")
        app = self.make_app()
        self.assertEqual((app.game.level, app.game.moves), (1, 0))
        self.assertNotIn("board", app.progress)

    def test_boards_that_do_not_fit_start_the_level_fresh(self):
        for boards in (5, [1], None, {"1": 5}, {"1": None}, {"1": {}}, {"1": {"level": 2, "moves": 1}},
                       {"1": {"level": 1, "moves": 9}}, {"x": 1}):
            self.path.write_text(json.dumps({"level": 1, "boards": boards}), encoding="utf-8")
            app = self.make_app()
            self.assertEqual((app.game.level, app.game.moves), (1, 0), boards)
            app.play(1)
            self.assertEqual(self.saved()["boards"]["1"], {"level": 1, "moves": 1})

    def test_the_launcher_reads_only_level_and_stars_and_they_stay_as_they_are(self):
        app = self.make_app()
        app.remember(stars={"1": 3})
        app.play(1)
        app.open_level(2)
        saved = self.saved()
        self.assertEqual((saved["level"], saved["stars"]), (2, {"1": 3}))

    def test_a_game_without_resume_and_get_board_keeps_only_the_level(self):
        app = self.make_app(NoResumeGame())
        app.play(1)
        self.assertEqual(self.saved(), {"level": 1})
        app.open_level(2)
        app.open_level(1)
        self.assertEqual((app.game.level, app.game.moves), (1, 0))
        self.assertNotIn("boards", self.saved())
        self.press(app, "r")
        self.assertEqual(self.saved()["level"], 1)
        self.path.write_text('{"level": 3, "board": {"x": 1}}', encoding="utf-8")
        self.assertEqual(self.make_app(NoResumeGame()).game.level, 3)

    def test_the_best_stars_are_kept(self):
        app = self.make_app()
        app.game.stars = 2
        app.remember_stars()
        app.game.stars = 1
        app.remember_stars()
        app.game.level = 2
        app.game.stars = 3
        app.remember_stars()
        self.assertEqual(self.saved()["stars"], {"1": 2, "2": 3})


class TestDrawing(WindowTestCase):
    def test_three_stars_are_drawn_and_the_first_ones_are_lit(self):
        app = self.make_app()
        app.draw_stars(100, 100, 10, 2, "stars")
        items = app.canvas.find_withtag("stars")
        fills = [app.canvas.itemcget(item, "fill") for item in items]
        self.assertEqual(fills, [app.colors["accent"]] * 2 + [app.colors["track"]])

    def test_the_card_of_a_cleared_level_is_drawn_in_the_middle_and_replaced(self):
        app = self.make_app()
        app.game.level = 3
        for _ in range(2):
            app.draw_overlay()
        items = app.canvas.find_withtag("overlay")
        texts = [app.canvas.itemcget(item, "text") for item in items if app.canvas.type(item) == "text"]
        self.assertEqual(texts, ["Level 3 cleared", "That was the last level. Click for the first"])
        x0, y0, x1, y1 = app.canvas.bbox("overlay")
        cx, cy = app.get_overlay_center()
        self.assertLess(abs((x0 + x1) / 2 - cx), 3)
        self.assertLess(abs((y0 + y1) / 2 - cy), 8)


class TestThemes(unittest.TestCase):
    def test_both_base_themes_have_the_same_colors(self):
        self.assertEqual(set(BASE_THEMES["dark"]), set(BASE_THEMES["light"]))
        for mode in BASE_THEMES.values():
            for color in mode.values():
                self.assertRegex(color, r"^#[0-9a-f]{6}$")

    def test_a_window_without_themes_of_its_own_uses_the_base_ones(self):
        self.assertIs(Window.THEMES, BASE_THEMES)
        self.assertIs(GameWindow.THEMES, BASE_THEMES)


if __name__ == "__main__":
    unittest.main()
