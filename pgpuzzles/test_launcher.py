"""Tests of the launcher. Run them with `python -m unittest pgpuzzles.test_launcher` in the top folder of
the repository."""

import json
import os
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pgpuzzles import launcher
from pgpuzzles.launcher import (
    COLUMNS, GAMES, TIPS, App, find_game, get_command, get_environment, get_folder, get_progress,
)

PACKAGE = Path(launcher.__file__).resolve().parent


class TestGames(unittest.TestCase):
    def test_every_game_folder_is_listed(self):
        folders = sorted(path.name for path in PACKAGE.iterdir() if (path / "__init__.py").exists())
        self.assertEqual([game.name for game in GAMES], folders)

    def test_each_game_starts_with_python_m(self):
        for game in GAMES:
            self.assertTrue((PACKAGE / game.name / "__main__.py").exists(), game.name)

    def test_titles_are_the_titles_of_the_windows(self):
        for game in GAMES:
            source = Path(game.module.__file__).read_text(encoding="utf-8")
            self.assertIn(f'root.title("{game.title}")', source, game.name)

    def test_find_game(self):
        self.assertEqual(find_game("pgbridges").title, "Bridges")
        self.assertIsNone(find_game("bridges"))


class TestCommand(unittest.TestCase):
    def test_from_python(self):
        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertEqual(get_command("pgbridges"), [sys.executable, "-m", "pgpuzzles", "pgbridges"])
            self.assertEqual(
                get_command("pgbridges", smoke_test=True), [sys.executable, "-m", "pgpuzzles", "pgbridges", "--smoke-test"]
            )
            self.assertEqual(get_environment(), dict(os.environ))
            self.assertEqual(get_folder(), PACKAGE.parent)

    def test_from_the_executable(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(get_command("pgbridges"), [sys.executable, "pgbridges"])
            self.assertEqual(get_environment()["PYINSTALLER_RESET_ENVIRONMENT"], "1")
            self.assertIsNone(get_folder())

    def test_a_name_that_is_no_game_stops(self):
        result = subprocess.run(
            [sys.executable, "-m", "pgpuzzles", "nosuchgame"], cwd=PACKAGE.parent, capture_output=True, text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("pgbridges", result.stderr)


class TestProgress(unittest.TestCase):
    def test_level_and_stars(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            game = SimpleNamespace(module=SimpleNamespace(PROGRESS_FILE=path))
            self.assertIsNone(get_progress(game, 100))
            path.write_text(json.dumps({"level": 12, "stars": {"1": 3, "2": 2, "3": 1}}), encoding="utf-8")
            self.assertEqual(get_progress(game, 100), (12, 6))
            path.write_text(json.dumps({"level": 12}), encoding="utf-8")
            self.assertEqual(get_progress(game, 100), (12, 0))
            path.write_text(json.dumps({"level": 101, "stars": {"1": 3}}), encoding="utf-8")
            self.assertIsNone(get_progress(game, 100))
            path.write_text("not json", encoding="utf-8")
            self.assertIsNone(get_progress(game, 100))

    def test_games_that_keep_no_progress(self):
        self.assertIsNone(get_progress(SimpleNamespace(module=SimpleNamespace()), 0))
        for name in ("pgarrowuntangle", "pgblockfall"):
            self.assertIsNone(get_progress(find_game(name), 0))


class FakeProcess:
    """Stands in for a game that the launcher started: open until returncode is set."""

    def __init__(self):
        self.returncode = None

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode = 1


class TestWindow(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.root.withdraw()
        self.started = []

        def start(command, **options):
            process = FakeProcess()
            self.started.append((command, options, process))
            return process

        patcher = mock.patch.object(launcher.subprocess, "Popen", start)
        patcher.start()
        self.addCleanup(patcher.stop)
        # On Linux get_monitor() runs xrandr through subprocess.run(), which would get the fake Popen
        # above: these tests take the whole screen as the monitor, as get_monitor() does on Windows.
        patcher = mock.patch.object(
            launcher, "get_monitor", lambda root: (0, 0, root.winfo_screenwidth(), root.winfo_screenheight())
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app = App(self.root, None)

    def tearDown(self):
        self.root.destroy()

    def press(self, key):
        self.app.on_key(SimpleNamespace(keysym=key, keycode=0))

    def click_card(self, index):
        x0, y0, x1, y1 = self.app.card_boxes[index]
        self.app.on_click(SimpleNamespace(x=(x0 + x1) / 2, y=(y0 + y1) / 2))

    def test_the_cards_fit_in_the_window(self):
        for x0, y0, x1, y1 in self.app.card_boxes:
            self.assertTrue(0 < x0 < x1 < self.app.width and 0 < y0 < y1 < self.app.height)
        self.assertEqual(len(self.app.card_boxes), len(GAMES))

    def test_the_arrow_keys_choose_a_card(self):
        self.assertIsNone(self.app.selected)
        self.press("Right")
        self.assertEqual(self.app.selected, 0)
        self.press("Right")
        self.assertEqual(self.app.selected, 1)
        self.press("Down")
        self.assertEqual(self.app.selected, 1 + COLUMNS)
        self.press("Up")
        self.press("Left")
        self.assertEqual(self.app.selected, 0)
        self.press("Left")
        self.assertEqual(self.app.selected, 0)
        for _ in range(len(GAMES)):
            self.press("Down")
        self.assertEqual(self.app.selected, (len(GAMES) - 1) // COLUMNS * COLUMNS)

    def test_enter_starts_the_chosen_game(self):
        self.press("Return")
        self.assertEqual(self.started, [])
        self.press("Right")
        self.press("Return")
        self.assertEqual(self.started[0][0][-1], GAMES[0].name)
        self.assertEqual(self.app.message, TIPS["start"].format(GAMES[0].title))

    def test_a_game_that_is_open_does_not_start_again(self):
        game = find_game("pgbridges")
        index = GAMES.index(game)
        self.click_card(index)
        self.click_card(index)
        self.assertEqual(len(self.started), 1)
        self.assertEqual(self.app.message, TIPS["open"].format(game.title))
        self.assertIn("OPEN", self.texts())
        # It closes: the launcher forgets it, keeps how it ended, and starts it again on a click.
        self.started[0][2].returncode = 0
        self.app.check_games()
        self.assertEqual(self.app.running, {})
        self.assertEqual(self.app.exit_codes, {game.name: 0})
        self.assertNotIn("OPEN", self.texts())
        self.click_card(index)
        self.assertEqual(len(self.started), 2)

    def test_a_game_that_can_not_start(self):
        def fail(command, **options):
            raise OSError("no such file")

        with mock.patch.object(launcher.subprocess, "Popen", fail):
            self.click_card(0)
        self.assertEqual(self.app.message, TIPS["failed"].format(GAMES[0].title, "no such file"))
        self.assertEqual(self.app.running, {})

    def test_the_cards_show_the_level_and_the_stars(self):
        game = find_game("pgliquidsort")
        self.app.places[game.name] = (12, 31)
        self.app.draw()
        self.assertIn(f"Level 12 of {self.app.levels[game.name]}", self.texts())
        self.assertIn("31", self.texts())

    def test_both_themes_draw(self):
        for _ in range(2):
            self.press("t")
            self.assertIn("PUZZLES", self.texts())
            self.assertEqual(self.app.canvas.cget("bg"), launcher.THEMES[self.app.theme]["page"])

    def texts(self):
        canvas = self.app.canvas
        return [canvas.itemcget(item, "text") for item in canvas.find_all() if canvas.type(item) == "text"]


if __name__ == "__main__":
    unittest.main()
