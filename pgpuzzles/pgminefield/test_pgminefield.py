"""Tests of the rules, the solver and the levels. Run them with
`python -m unittest pgpuzzles.pgminefield.test_pgminefield` in the top folder of the repository."""

import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.pgminefield.pgminefield import (
    LEVELS_FILE, LIVES, TIPS, App, Game, Solver, count_mines, get_key, get_neighbors, load_progress, open_area, read_level,
    read_levels, solve_board,
)
from pgpuzzles.pgminefield.make_levels import LEVELS, measure

LEVEL_LIST = read_levels()
LINES = [line for line in LEVELS_FILE.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]


def make_game(*rows):
    """Returns a game of one level written as in levels.txt, without the two numbers in front."""
    return Game(levels=[read_level("0 0 " + " ".join(rows))])


# A wall of mines splits the board: the opening is in the left part, and only the count of mines
# left shows that the right part is safe.
WALL = ("..#..", "..#..", "..#..", "..#..", "o.#..")
WALL_MINES = {2, 7, 12, 17, 22}


class TestRules(unittest.TestCase):
    def test_numbers_count_the_mines_around(self):
        self.assertEqual(count_mines(3, 3, {0}), [0, 1, 0, 1, 1, 0, 0, 0, 0])
        self.assertEqual(len(get_neighbors(3, 3)[4]), 8)
        self.assertEqual(len(get_neighbors(3, 3)[0]), 3)

    def test_the_opening_is_open_from_the_start_and_opens_its_zeros(self):
        game = make_game(*WALL)
        self.assertEqual(game.numbers[20], 0)
        self.assertEqual(game.opened, {cell for cell in range(25) if cell % 5 < 2})

    def test_a_number_stops_the_opening(self):
        game = make_game(*WALL)
        self.assertEqual(game.numbers[1], 2)
        self.assertNotIn(3, game.opened)
        self.assertNotIn(2, game.opened)

    def test_opening_a_zero_opens_the_cells_around_it(self):
        game = make_game(*WALL)
        result = game.open(4)
        self.assertEqual(result.cell, 4)
        self.assertEqual(game.numbers[4], 0)
        self.assertEqual(set(result.opened), {3, 4, 8, 9, 13, 14, 18, 19, 23, 24})
        self.assertFalse(result.hit)
        self.assertTrue(game.won)

    def test_opening_a_number_opens_only_that_cell(self):
        game = make_game(*WALL)
        self.assertEqual(game.open(3).opened, [3])
        self.assertEqual(game.numbers[3], 2)

    def test_opening_an_open_cell_does_nothing(self):
        game = make_game(*WALL)
        self.assertIsNone(game.open(0))

    def test_opening_a_mine_costs_a_life_and_it_stays_shown(self):
        game = make_game(*WALL)
        result = game.open(2)
        self.assertTrue(result.hit)
        self.assertEqual(game.lives, LIVES - 1)
        self.assertIsNone(game.open(2))
        self.assertEqual(game.mines_left, 4)

    def test_level_is_lost_when_the_lives_are_gone_and_starts_again(self):
        game = make_game(*WALL)
        for cell in (2, 7, 12):
            game.open(cell)
        self.assertTrue(game.lost)
        self.assertIsNone(game.open(3))
        self.assertIsNone(game.flag(3))
        game.start()
        self.assertFalse(game.lost)
        self.assertEqual(game.hits, [])
        self.assertEqual(game.lives, LIVES)

    def test_flags_toggle_and_block_opening(self):
        game = make_game(*WALL)
        self.assertTrue(game.flag(2))
        self.assertIsNone(game.open(2))
        self.assertEqual(game.mines_left, 4)
        self.assertFalse(game.flag(2))
        self.assertEqual(game.mines_left, 5)
        self.assertIsNotNone(game.open(2))

    def test_open_cells_cannot_be_flagged(self):
        game = make_game(*WALL)
        self.assertIsNone(game.flag(0))
        self.assertEqual(game.flags, set())

    def test_opening_takes_flags_off_the_cells_it_opens(self):
        game = make_game(*WALL)
        game.flag(24)
        game.open(4)
        self.assertNotIn(24, game.flags)

    def test_level_is_won_when_every_safe_cell_is_open(self):
        game = make_game(*WALL)
        self.assertFalse(game.won)
        game.open(4)
        self.assertTrue(game.won)
        self.assertIsNone(game.open(2))

    def test_cleared_level_flags_the_mines_that_are_left(self):
        game = make_game(*WALL)
        game.open(7)
        game.flag(2)
        self.assertEqual(game.mines_left, 3)
        game.open(4)
        self.assertTrue(game.won)
        self.assertEqual(game.flags, WALL_MINES - {7})
        self.assertEqual(game.mines_left, 0)

    def test_stars_go_out_with_mines_hit_and_hints_but_one_stays(self):
        game = make_game(*WALL)
        self.assertEqual(game.stars, 3)
        game.open(2)
        self.assertEqual(game.stars, 2)
        game.open(7)
        self.assertEqual(game.stars, 1)
        game.hinted.add((3, "safe"))
        self.assertEqual(game.stars, 1)
        game.start()
        self.assertEqual(game.stars, 3)
        game.hinted.add((3, "safe"))
        self.assertEqual(game.stars, 2)

    def test_next_level_starts_when_this_one_is_cleared(self):
        game = Game(levels=[read_level("0 0 " + " ".join(WALL))] * 2)
        game.next_level()
        self.assertEqual(game.level, 1)
        game.open(4)
        game.next_level()
        self.assertEqual(game.level, 2)
        self.assertFalse(game.won)
        game.open(4)
        game.next_level()
        self.assertEqual(game.level, 1)


class TestSolver(unittest.TestCase):
    def solve(self, *rows):
        level = read_level("0 0 " + " ".join(rows))
        return solve_board(level.width, level.height, level.mines, level.opening)

    def test_single_number_is_enough(self):
        result = self.solve(*WALL)
        self.assertGreater(result.steps["single"], 0)

    def test_the_count_of_mines_left_clears_what_numbers_cannot(self):
        result = self.solve(*WALL)
        self.assertTrue(result.cleared)
        self.assertEqual(result.steps["count"], 1)

    def test_pair_uses_the_closed_cells_of_one_number_inside_another(self):
        cons = {10: (frozenset({1, 2}), 1), 11: (frozenset({1, 2, 3}), 1)}
        solver = Solver(4, 4, 5, [0] * 16, set())
        self.assertEqual(solver.find_singles(cons), [])
        found = solver.find_pairs(cons)
        self.assertEqual([(d.rule, d.safe, d.evidence[3]) for d in found], [("pair", {3}, (10, 11))])

    def test_group_needs_several_numbers_that_no_pair_settles(self):
        cons = {
            10: (frozenset({1, 5}), 1), 11: (frozenset({3, 4, 5}), 2),
            12: (frozenset({0, 1, 3, 4}), 1), 13: (frozenset({0, 2, 3, 5}), 1),
        }
        solver = Solver(4, 4, 5, [0] * 16, set(), explain=True)
        self.assertEqual(solver.find_singles(cons) + solver.find_pairs(cons), [])
        (found,) = solver.find_groups(cons)
        self.assertEqual((found.rule, found.safe, found.mines), ("group", {0, 1, 2, 3}, {4, 5}))
        self.assertTrue(all(found.evidence[cell] for cell in found.safe | found.mines))

    def test_a_guess_is_not_a_deduction(self):
        # Two safe cells stay closed that no number and no count tells from the mines.
        result = self.solve("o....", ".....", "#..#.", "#...#")
        self.assertFalse(result.cleared)
        self.assertEqual(result.closed, 2)

    def test_solver_never_claims_a_wrong_cell(self):
        for level in LEVEL_LIST:
            numbers = count_mines(level.width, level.height, level.mines)
            solver = Solver(
                level.width, level.height, len(level.mines), numbers,
                open_area(get_neighbors(level.width, level.height), numbers, set(), level.opening),
            )
            for deduction in solver.run():
                self.assertFalse(deduction.safe & level.mines)
                self.assertTrue(deduction.mines <= level.mines)

    def test_the_levels_use_every_rule(self):
        used = set()
        for level in LEVEL_LIST:
            used |= set(solve_board(level.width, level.height, level.mines, level.opening).steps)
        self.assertEqual(used, {"single", "pair", "group", "count"})


class TestHints(unittest.TestCase):
    def test_hints_clear_a_level_by_logic(self):
        for number in (1, 25, 60, 100):
            game = Game(number)
            while not game.won:
                hint = game.hint()
                self.assertIsNotNone(hint, number)
                if hint.kind == "safe":
                    self.assertNotIn(hint.cell, game.mines)
                    self.assertTrue(game.open(hint.cell))
                else:
                    self.assertIn(hint.cell, game.mines)
                    game.flag(hint.cell)
            self.assertEqual(game.hits, [])
            self.assertEqual(game.lives, LIVES)

    def test_a_hint_names_the_numbers_that_prove_it(self):
        game = Game(30)
        hint = game.hint()
        self.assertTrue(hint.evidence)
        for cell in hint.evidence:
            self.assertIn(cell, game.opened)

    def test_a_hint_costs_a_star_and_asking_again_is_free(self):
        game = Game(30)
        self.assertEqual(game.stars, 3)
        first = game.hint()
        self.assertEqual(game.stars, 2)
        self.assertEqual(game.hint().cell, first.cell)
        self.assertEqual(game.stars, 2)

    def test_hint_ignores_flags_and_skips_mines_already_flagged(self):
        game = Game(30)
        first = game.hint()
        if first.kind == "mine":
            game.flag(first.cell)
            self.assertNotEqual((game.hint().cell, game.hint().kind), (first.cell, "mine"))

    def test_hint_is_none_when_the_level_is_over(self):
        game = make_game(*WALL)
        game.open(4)
        self.assertIsNone(game.hint())
        game = make_game(*WALL)
        for cell in (2, 7, 12):
            game.open(cell)
        self.assertIsNone(game.hint())

    def test_hint_works_after_a_mine_was_hit(self):
        game = Game(30)
        game.open(sorted(game.mines)[0])
        while not game.won:
            hint = game.hint()
            self.assertIsNotNone(hint)
            if hint.kind == "safe":
                game.open(hint.cell)
            else:
                game.flag(hint.cell)


class TestLevels(unittest.TestCase):
    def test_there_are_100_levels(self):
        self.assertEqual(len(LEVEL_LIST), LEVELS)
        self.assertEqual(len(LINES), LEVELS)

    def test_every_level_is_cleared_by_logic_alone_from_its_opening(self):
        for number, level in enumerate(LEVEL_LIST, 1):
            result = solve_board(level.width, level.height, level.mines, level.opening)
            self.assertTrue(result.cleared, number)

    def test_the_opening_is_a_zero_and_safe(self):
        for number, level in enumerate(LEVEL_LIST, 1):
            numbers = count_mines(level.width, level.height, level.mines)
            self.assertNotIn(level.opening, level.mines, number)
            self.assertEqual(numbers[level.opening], 0, number)

    def test_difficulty_never_falls(self):
        difficulties = [level.difficulty for level in LEVEL_LIST]
        self.assertEqual(difficulties, sorted(difficulties))
        self.assertGreater(difficulties[-1], difficulties[0])

    def test_difficulties_are_what_the_solver_measures(self):
        for number, level in enumerate(LEVEL_LIST, 1):
            result = solve_board(level.width, level.height, level.mines, level.opening)
            self.assertEqual((level.difficulty, level.multi), measure(result.steps), number)

    def test_levels_grow_from_small_and_sparse_to_large_and_dense(self):
        first, last = LEVEL_LIST[0], LEVEL_LIST[-1]
        self.assertLess(first.width * first.height, 40)
        self.assertGreater(last.width * last.height, 250)
        self.assertLess(len(first.mines) / (first.width * first.height), len(last.mines) / (last.width * last.height))

    def test_no_level_is_won_at_its_start(self):
        for number in range(1, len(LEVEL_LIST) + 1):
            self.assertFalse(Game(number).won, number)

    def test_later_levels_need_several_numbers_at_once(self):
        self.assertEqual(LEVEL_LIST[0].multi, 0)
        self.assertGreater(LEVEL_LIST[-1].multi, 5)

    def test_level_is_written_as_it_is_read(self):
        level = read_level("5 1 #.o .#.")
        self.assertEqual((level.width, level.height, level.opening), (3, 2, 2))
        self.assertEqual(level.mines, {0, 4})
        self.assertEqual((level.difficulty, level.multi), (5, 1))


class TestKeys(unittest.TestCase):
    def test_keys_are_named_in_lowercase(self):
        self.assertEqual(get_key(SimpleNamespace(keysym="Left", keycode=37)), "left")
        self.assertEqual(get_key(SimpleNamespace(keysym="F", keycode=70)), "f")

    @unittest.skipUnless(sys.platform == "win32", "only Windows numbers the letter keys by their Latin letters")
    def test_letter_keys_work_with_a_greek_layout(self):
        self.assertEqual(get_key(SimpleNamespace(keysym="Greek_phi", keycode=70)), "f")


class TestProgress(unittest.TestCase):
    def test_progress_file_that_cannot_be_read_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            self.assertEqual(load_progress(path), {})
            for text, progress in (("", {}), ("[1]", {}), ('{"level": 7}', {"level": 7})):
                path.write_text(text, encoding="utf-8")
                self.assertEqual(load_progress(path), progress)

    def test_level_goes_on_from_a_saved_board(self):
        game = Game(30)
        game.hint()
        game.open(sorted(game.mines)[0])
        game.flag(sorted(game.mines)[1])
        board = json.loads(json.dumps(game.get_board()))
        other = Game(30)
        self.assertTrue(other.resume(board))
        for name in ("opened", "flags", "hits", "hinted"):
            self.assertEqual(getattr(other, name), getattr(game, name), name)

    def test_board_that_does_not_fit_the_level_is_left_out(self):
        game = make_game(*WALL)
        board = game.get_board()
        wrong = [
            None, {}, [1], {**board, "start": [5, 5, 20, 2]}, {**board, "opened": [0]},
            {**board, "opened": [*board["opened"], 2]}, {**board, "hits": [3]}, {**board, "flags": [0]},
            {**board, "hinted": [[1, "x"]]}, {**board, "flags": [99]}, {**board, "hits": [2, 2]},
        ]
        for other in wrong:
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
        for other in ("t", "h", "right", "x"):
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
        for click in (self.app.on_click, self.app.on_flag):
            self.press("e")
            click(SimpleNamespace(x=1, y=1))
            self.press("e")
            self.assertIn("stars", self.app.progress, click.__name__)
            self.press("x")


class TestClearedLevel(unittest.TestCase):
    def test_the_flags_of_a_cleared_level_are_drawn(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        app = App(root, Path(folder.name) / "progress.json")
        app.open_level(5)
        drawn = set()
        redraw = app.redraw
        app.redraw = lambda indexes, now=None: (drawn.update(indexes), redraw(indexes, now))
        g = app.game
        for cell in range(g.width * g.height):
            if cell not in g.mines and cell not in g.opened:
                app.open_cell(cell)
        self.assertTrue(g.won)
        self.assertLessEqual(set(g.mines), drawn)
        for mine in g.mines:
            self.assertIn(("flag", mine), app.events)


class TestPointer(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.app = App(self.root, Path(self.folder.name) / "progress.json")

    def test_f_flags_nothing_after_the_pointer_left_the_window(self):
        app = self.app
        app.open_level(5)
        g = app.game
        cell = next(cell for cell in range(g.width * g.height) if cell not in g.opened)
        left, top, right, bottom = app.get_box(cell)
        app.on_move(SimpleNamespace(x=(left + right) / 2, y=(top + bottom) / 2))
        self.assertEqual(app.hover, cell)
        # Tk doesn't send a made-up Leave event to a window that isn't on the screen, so the
        # test checks that the event is bound and calls the handler itself.
        self.assertTrue(app.canvas.bind("<Leave>"))
        app.on_leave(SimpleNamespace(x=-1, y=-1))
        app.on_key(SimpleNamespace(keysym="f", keycode=0))
        self.assertIsNone(app.hover)
        self.assertNotIn(cell, g.flags)


if __name__ == "__main__":
    unittest.main()
