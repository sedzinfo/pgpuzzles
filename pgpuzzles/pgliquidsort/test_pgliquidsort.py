"""Tests of the rules, the levels and the shapes. Run them with
`python -m unittest pgpuzzles.pgliquidsort.test_pgliquidsort` in the top folder of the
repository."""

import json
import math
import random
import sys
import tempfile
import tkinter as tk
import unittest
from collections import Counter, deque
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.pgliquidsort.pgliquidsort import (
    INSIDE, LAYER, LAYERS, LEVELS_FILE, LIQUIDS, TIPS, TUBE_DEPTH, TUBE_WIDTH, App, Game, clip_below, compute_area,
    count_runs, find_closed, find_pours, get_surface, get_tilt, is_finished, pour_liquid, read_level, read_levels,
    solve, turn_points,
)
from pgpuzzles.helpers import get_key, load_progress, mix_color
from pgpuzzles.pgliquidsort.make_levels import (
    COLORS, FIRST_COLORS, NEW_TWISTS, compute_difficulty, deal_tubes, make_locks, write_tube,
)

LEVELS = read_levels()
LINES = [line for line in LEVELS_FILE.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]


def make_game(*lines, fewest=10):
    """Returns a game with these levels, written as in levels.txt but without the two numbers."""
    return Game(levels=[read_level(f"{fewest} 0 {line}") for line in lines])


def count_fewest_pours(tubes, locks):
    """Returns the fewest pours that finish every tube, or None. It tries everything, without shortcuts."""
    counts = {tubes: 0}
    queue = deque([tubes])
    while queue:
        position = queue.popleft()
        if all(not tube or is_finished(tube) for tube in position):
            return counts[position]
        for pour in find_pours(position, find_closed(position, locks)):
            after = pour_liquid(position, *pour)
            if after not in counts:
                counts[after] = counts[position] + 1
                queue.append(after)
    return None


class TestRules(unittest.TestCase):
    def test_pour_moves_all_of_the_color_on_top(self):
        game = make_game("rbb -")
        self.assertEqual(game.pour(0, 1).count, 2)
        self.assertEqual(game.tubes, ("r", "bb"))

    def test_pour_moves_only_what_there_is_room_for(self):
        game = make_game("gbb yyb")
        self.assertEqual(game.pour(0, 1).count, 1)
        self.assertEqual(game.tubes, ("gb", "yybb"))

    def test_pour_needs_the_same_color_or_an_empty_tube(self):
        game = make_game("rb ry gggb rrrr -")
        for source, target in ((0, 1), (0, 2), (0, 0), (4, 0), (3, 4)):
            self.assertIsNone(game.pour(source, target), (source, target))
        self.assertEqual(game.pours, 0)
        self.assertIsNotNone(game.pour(0, 4))

    def test_wrapped_tube_opens_when_the_color_of_its_ribbon_is_finished(self):
        game = make_game("bbb rrr gy=r b r -")
        self.assertIsNone(game.pour(2, 5))
        self.assertEqual(game.pour(3, 0).opened, set())
        self.assertIsNone(game.pour(2, 5))
        self.assertEqual(game.pour(4, 1).opened, {2})
        self.assertIsNotNone(game.pour(2, 5))

    def test_vines_wither_when_a_tube_beside_them_is_finished(self):
        game = make_game("rrr gy* bb ooo o r -")
        self.assertIsNone(game.pour(1, 6))
        self.assertEqual(game.pour(4, 3).opened, set())
        self.assertIsNone(game.pour(1, 6))
        self.assertEqual(game.pour(5, 0).opened, {1})
        self.assertIsNotNone(game.pour(1, 6))

    def test_tubes_at_the_ends_of_two_rows_are_not_beside_each_other(self):
        level = read_level("9 0 r r r r* r* r r r")
        self.assertEqual(level.locks[3].keys, {2})
        self.assertEqual(level.locks[4].keys, {5})

    def test_hidden_layers_show_with_all_of_their_color_once_on_top(self):
        game = make_game("RRBg - -")
        self.assertEqual(game.hidden[0], 3)
        self.assertTrue(game.pour(0, 1).revealed)
        self.assertEqual(game.hidden[0], 2)
        game.pour(0, 2)
        self.assertEqual(game.hidden[0], 0)

    def test_undo_takes_back_a_pour_but_still_counts_it(self):
        game = make_game("RRBg - -")
        game.pour(0, 1)
        game.undo()
        self.assertEqual(game.tubes, ("rrbg", "", ""))
        self.assertEqual(game.pours, 1)
        self.assertEqual(game.hidden[0], 2)
        game.undo()
        self.assertEqual(game.pours, 1)

    def test_stars_go_out_with_pours_and_hints_but_one_stays(self):
        game = make_game("rb br -", fewest=10)
        for pours, stars in ((0, 3), (12, 3), (13, 2), (16, 2), (17, 1)):
            game.pours = pours
            self.assertEqual(game.stars, stars, pours)
        game.hint()
        self.assertEqual(game.stars, 1)
        game.pours = 0
        self.assertEqual(game.stars, 2)

    def test_hints_lead_to_the_end(self):
        for level in (1, 9, 13, 50):
            game = Game(level)
            while not game.won:
                self.assertIsNotNone(game.pour(*game.hint()))
            self.assertEqual(game.stars, 1)

    def test_asking_again_about_a_position_is_free(self):
        game = make_game("rrbb bbrr - -")
        pour = game.hint()
        self.assertEqual(game.hint(), pour)
        game.pour(*pour)
        game.undo()
        game.hint()
        self.assertEqual(len(game.hinted), 1)

    def test_hint_for_a_lost_position_is_none_and_free(self):
        game = make_game("rgb gbr brg")
        self.assertTrue(game.stuck)
        self.assertIsNone(game.hint())
        self.assertEqual(game.stars, 3)

    def test_level_is_stuck_when_only_pointless_pours_are_left(self):
        self.assertTrue(make_game("rrr -").stuck)
        self.assertFalse(make_game("rrrb -").stuck)

    def test_next_level_starts_when_this_one_is_cleared(self):
        game = make_game("rrr r", "bbb b")
        game.next_level()
        self.assertEqual(game.level, 1)
        game.pour(1, 0)
        self.assertTrue(game.won)
        game.next_level()
        self.assertEqual((game.level, game.pours), (2, 0))
        game.pour(1, 0)
        game.next_level()
        self.assertEqual(game.level, 1)


class TestSolver(unittest.TestCase):
    def test_solver_finds_the_fewest_pours(self):
        rng = random.Random(1)
        results = Counter()
        for _ in range(150):
            tubes = deal_tubes(COLORS[:5], rng)[:-1]
            locks = make_locks(tubes, rng.randint(0, 1), rng.randint(0, 1), rng) or {}
            fewest = count_fewest_pours(tubes, locks)
            best, quick = solve(tubes, locks, weight=1, most=10 ** 6), solve(tubes, locks)
            self.assertEqual(None if best is None else len(best), fewest, (tubes, locks))
            self.assertEqual(quick is None, fewest is None, (tubes, locks))
            results[bool(locks), fewest is not None] += 1
        # Boards with and without locks, some of which can be solved and some not.
        self.assertEqual(len(results), 4)

    def test_solver_remembers_which_positions_can_be_solved(self):
        tubes = ("rrbb", "bbrr", "", "")
        known = {}
        pours = solve(tubes, {}, known)
        self.assertEqual(set(known.values()), {True})
        self.assertEqual(len(known), len(pours) + 1)
        self.assertEqual(solve(tubes, {}, known), [])


class TestLevels(unittest.TestCase):
    def test_levels_have_all_layers_of_their_colors(self):
        for number, level in enumerate(LEVELS, 1):
            colors = Counter("".join(level.tubes))
            self.assertEqual(set(colors.values()), {LAYERS}, number)
            self.assertLessEqual(colors.keys(), LIQUIDS.keys(), number)
            self.assertEqual(level.tubes.count(""), 2, number)
            self.assertFalse(any(map(is_finished, level.tubes)), number)

    def test_every_level_can_be_solved(self):
        game = Game(levels=LEVELS)
        for number, level in enumerate(LEVELS, 1):
            pours = solve(level.tubes, level.locks)
            self.assertIsNotNone(pours, number)
            self.assertGreaterEqual(len(pours), level.fewest, number)
            # Each pour joins two runs of a color at most.
            needed = sum(map(count_runs, level.tubes)) - len(set("".join(level.tubes)))
            self.assertGreaterEqual(level.fewest, needed, number)
            # The pours clear the level by the rules of the game too, not only by those of the solver.
            game.start(number)
            for pour in pours:
                self.assertIsNotNone(game.pour(*pour), (number, pour))
            self.assertTrue(game.won, number)

    def test_fewest_pours_are_right(self):
        for number in (*range(1, 14), 22, 33, 64):
            level = LEVELS[number - 1]
            self.assertEqual(len(solve(level.tubes, level.locks, weight=1, most=200_000)), level.fewest, number)

    def test_each_level_is_harder_than_the_one_before(self):
        difficulties = [float(line.split()[1]) for line in LINES]
        start = len(FIRST_COLORS)
        for number in range(start, len(LINES)):
            self.assertGreater(difficulties[number], difficulties[number - 1], number + 1)
        self.assertEqual([len(level.tubes) - 2 for level in LEVELS[:start]], list(FIRST_COLORS))

    def test_difficulties_are_those_the_levels_were_picked_for(self):
        for number in (5, 25, 45, 85):
            level = LEVELS[number - 1]
            difficulty = compute_difficulty(level.tubes, level.hidden, level.locks, {})
            self.assertAlmostEqual(difficulty, float(LINES[number - 1].split()[1]), 1, number)

    def test_new_twists_come_one_at_a_time(self):
        game = Game()
        news = {}
        for level in range(1, len(LEVELS) + 1):
            game.start(level)
            for twist in game.get_news():
                news[level] = twist
        self.assertEqual(news, NEW_TWISTS)

    def test_level_is_written_as_it_is_read(self):
        for line, level in zip(LINES, LEVELS):
            board = SimpleNamespace(**level._asdict())
            self.assertEqual([write_tube(index, board) for index in range(len(level.tubes))], line.split()[2:])


class TestDifficulty(unittest.TestCase):
    def test_difficulty_is_zero_if_nothing_can_go_wrong(self):
        self.assertEqual(compute_difficulty(("rrbb", "bbrr", "", ""), (0, 0, 0, 0), {}, {}), 0)

    def test_hidden_layers_make_a_level_harder(self):
        tubes = deal_tubes(COLORS[:9], random.Random(2))
        shown, hidden = [0] * len(tubes), [max(0, len(tube) - 1) for tube in tubes]
        known = {}
        self.assertGreater(compute_difficulty(tubes, hidden, {}, known), compute_difficulty(tubes, shown, {}, known))


class TestShapes(unittest.TestCase):
    def test_layers_are_equally_high_in_an_upright_tube(self):
        for layers in range(LAYERS + 1):
            self.assertEqual(get_surface(layers, 0), TUBE_DEPTH - layers * LAYER)

    def test_tilting_keeps_the_amount_of_liquid(self):
        shifted = [(x - TUBE_WIDTH / 2, y) for x, y in INSIDE]
        for layers in (0.5, 1, 2.3, 4):
            upright = compute_area(clip_below(INSIDE, get_surface(layers, 0)))
            for angle in (0.2, 0.7, 1.3):
                tilted = clip_below(turn_points(shifted, angle), get_surface(layers, angle))
                self.assertAlmostEqual(compute_area(tilted) / upright, 1, 2)

    def test_tube_tilts_until_the_liquid_reaches_its_lip(self):
        tilts = [get_tilt(layers) for layers in (0, 1, 2, 3, 4)]
        self.assertEqual(tilts, sorted(tilts, reverse=True))
        self.assertAlmostEqual(tilts[0], math.pi / 2, 3)
        self.assertAlmostEqual(get_surface(2, get_tilt(2)), 0, 2)

    def test_mix_color(self):
        self.assertEqual(mix_color("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(mix_color("#000000", "#ffffff", 1), "#ffffff")


class TestKeys(unittest.TestCase):
    def test_keys_are_named_in_lowercase(self):
        self.assertEqual(get_key(SimpleNamespace(keysym="Left", keycode=37)), "left")
        self.assertEqual(get_key(SimpleNamespace(keysym="U", keycode=85)), "u")

    @unittest.skipUnless(sys.platform == "win32", "only Windows numbers the letter keys by their Latin letters")
    def test_letter_keys_work_with_a_greek_layout(self):
        self.assertEqual(get_key(SimpleNamespace(keysym="Greek_theta", keycode=85)), "u")


class TestProgress(unittest.TestCase):
    def test_progress_file_that_cannot_be_read_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            self.assertEqual(load_progress(path), {})
            for text, progress in (("", {}), ("[1]", {}), ('{"level": 7}', {"level": 7})):
                path.write_text(text, encoding="utf-8")
                self.assertEqual(load_progress(path), progress)

    def test_level_goes_on_from_a_saved_board(self):
        game = make_game("RRBg - -")
        game.pour(0, 1)
        game.hint()
        game.pour(0, 2)
        game.undo()
        board = json.loads(json.dumps(game.get_board()))
        other = make_game("RRBg - -")
        self.assertTrue(other.resume(board))
        for name in ("tubes", "hidden", "history", "pours", "hinted"):
            self.assertEqual(getattr(other, name), getattr(game, name), name)

    def test_board_that_does_not_fit_the_level_is_left_out(self):
        game = make_game("rbb -")
        board = game.get_board()
        wrong = [
            None, {}, [1], {**board, "start": ["rb", "b"]}, {**board, "tubes": ["rbbb", ""]},
            {**board, "tubes": ["rb", "b", ""]}, {**board, "hidden": [4, 0]}, {**board, "history": [[1, 2]]},
        ]
        for other in wrong:
            self.assertFalse(game.resume(other), other)
        self.assertEqual(game.tubes, ("rbb", ""))
        self.assertTrue(game.resume(board))

    def test_board_with_infinity_is_left_out(self):
        game = make_game("rbb -")
        board = game.get_board()
        for other in ({**board, "pours": math.inf}, {**board, "hidden": [math.inf, 0]}):
            self.assertFalse(game.resume(other), other)
        self.assertTrue(game.resume(board))

    def test_load_progress_drops_values_of_the_wrong_type(self):
        cases = [
            ('{"level": 3.0}', {}),
            ('{"level": "3"}', {}),
            ('{"level": true}', {}),
            ('{"stars": []}', {}),
            ('{"stars": "abc"}', {}),
            ('{"stars": null}', {}),
            ('{"level": 3, "stars": {"1": 3, "2": 0, "3": 4, "4": 2.0, "5": "2", "x": 2, "6": true, "7": 1}}',
             {"level": 3, "stars": {"1": 3, "7": 1}}),
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            for text, expected in cases:
                path.write_text(text, encoding="utf-8")
                self.assertEqual(load_progress(path), expected, text)

    def test_app_starts_with_a_damaged_progress_file(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            for text in ('{"level": 3.0, "stars": []}', '{"level": 2, "board": 5, "stars": {"1": "x"}}'):
                path.write_text(text, encoding="utf-8")
                App(tk.Toplevel(root), path)


class TestBoards(unittest.TestCase):
    """The rules of the saved boards are tested in test_window.py: here a real game saves and resumes."""

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "progress.json"

    def test_each_level_keeps_its_own_board_in_the_file(self):
        app = App(self.root, self.path)
        pour = app.game.hint()
        app.pour(*pour)
        app.open_level(2)
        app.open_level(1)
        self.assertEqual(app.game.pours, 1)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["level"], 1)
        self.assertEqual(list(saved["boards"]), ["1"])
        self.assertNotIn("board", saved)
        other = App(tk.Toplevel(self.root), self.path)
        self.assertEqual((other.game.level, other.game.pours), (1, 1))
        other.on_key(SimpleNamespace(keysym="r", keycode=0))
        self.assertEqual(other.game.pours, 0)

    def test_a_file_with_the_old_single_board_is_still_read(self):
        game = Game(level=3)
        game.pour(*game.hint())
        self.path.write_text(json.dumps({"level": 3, "board": game.get_board()}), encoding="utf-8")
        app = App(self.root, self.path)
        self.assertEqual((app.game.level, app.game.pours), (3, 1))


class TestErase(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.app = App(self.root, Path(self.folder.name) / "progress.json")
        self.app.progress["stars"] = {"1": 3}

    def press(self, key):
        self.app.on_key(SimpleNamespace(keysym=key, keycode=0))

    def test_two_e_in_a_row_erase_the_stars(self):
        self.press("e")
        self.assertEqual(self.app.message, TIPS["erase"])
        self.press("e")
        self.assertNotIn("stars", self.app.progress)

    def test_any_other_key_takes_the_question_back(self):
        for other in ("t", "l", "h", "u", "right", "x"):
            self.press("e")
            self.press(other)
            self.assertNotEqual(self.app.message, TIPS["erase"], other)
            self.press("e")
            self.assertIn("stars", self.app.progress, other)
            self.press("x")

    def test_shift_before_e_keeps_the_question(self):
        self.press("e")
        self.press("Shift_L")
        self.press("E")
        self.assertNotIn("stars", self.app.progress)

    def test_a_click_takes_the_question_back(self):
        self.press("e")
        self.app.on_click(SimpleNamespace(x=1, y=1))
        self.press("e")
        self.assertIn("stars", self.app.progress)


if __name__ == "__main__":
    unittest.main()
