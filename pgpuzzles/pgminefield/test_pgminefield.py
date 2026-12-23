"""Tests of the rules, the solver and the levels. Run them with
`python -m unittest pgpuzzles.pgminefield.test_pgminefield` in the top folder of the repository."""

import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pgpuzzles.pgminefield import pgminefield
from pgpuzzles.pgminefield.pgminefield import (
    LEVELS_FILE, LIVES, TIPS, App, Game, Solver, count_mines, get_neighbors, open_area, read_level,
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


# A board where the number in the middle (cell 4) has two mines (cells 2 and 6) and three safe cells
# (5, 7 and 8) closed. Only the cells 0, 1, 3 and 4 are open at the start.
CHORD = ("o.#", "...", "#..")


class TestChord(unittest.TestCase):
    def test_a_number_with_its_flags_opens_the_cells_around_it(self):
        game = make_game(*CHORD)
        self.assertEqual(game.opened, {0, 1, 3, 4})
        game.flag(2)
        game.flag(6)
        results = game.chord(4)
        self.assertEqual({result.cell for result in results}, {5, 7, 8})
        self.assertEqual(game.opened, {0, 1, 3, 4, 5, 7, 8})
        self.assertEqual(game.hits, [])
        self.assertTrue(game.won)

    def test_a_cell_that_a_cascade_opened_is_not_opened_again(self):
        game = make_game(*CHORD)
        game.flag(2)
        game.flag(6)
        cells = [result.cell for result in game.chord(4)]
        self.assertEqual(len(cells), len(set(cells)))
        self.assertEqual(sum(len(result.opened) for result in game.chord(4)), 0)

    def test_a_wrong_flag_means_a_mine_is_hit(self):
        game = make_game(*CHORD)
        game.flag(2)
        game.flag(5)
        results = game.chord(4)
        self.assertEqual(game.hits, [6])
        self.assertEqual(game.lives, LIVES - 1)
        self.assertEqual([result.hit for result in results if result.cell == 6], [True])
        # The 0 in the corner opens the cell with the wrong flag in its cascade, as a click would.
        self.assertEqual(game.opened, {0, 1, 3, 4, 5, 7, 8})

    def test_a_mine_that_was_hit_counts_as_marked(self):
        game = make_game(*CHORD)
        game.open(2)
        self.assertEqual(game.chord(4), [])
        game.flag(6)
        self.assertEqual({result.cell for result in game.chord(4)}, {5, 7, 8})

    def test_chord_that_would_open_nothing_does_nothing(self):
        game = make_game(*CHORD)
        self.assertEqual(game.chord(4), [])
        game.flag(2)
        self.assertEqual(game.chord(4), [])
        game.flag(6)
        game.flag(5)
        self.assertEqual(game.chord(4), [])
        self.assertEqual((game.opened, game.hits), ({0, 1, 3, 4}, []))
        # A closed cell, a flagged one and a 0 have nothing to open.
        self.assertEqual((game.chord(7), game.chord(2), game.chord(0)), ([], [], []))

    def test_chord_does_nothing_after_the_lives_are_gone(self):
        game = make_game(*CHORD)
        game.flags = {2, 6}
        game.hits = [2, 6, 2]
        self.assertTrue(game.lost)
        self.assertEqual(game.chord(4), [])


class TestProgress(unittest.TestCase):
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
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "progress.json"

    def saved(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def lose(self, app):
        for mine in sorted(app.game.mines)[:LIVES]:
            app.open_cell(mine)
        self.assertTrue(app.game.lost)
        self.finish(app)

    def finish(self, app):
        """Ends the animation at once, so that the card is drawn."""
        app.events.clear()
        app.animate()

    def overlay_texts(self, app):
        canvas = app.canvas
        return [canvas.itemcget(i, "text") for i in canvas.find_withtag("overlay") if canvas.type(i) == "text"]

    def test_the_card_shows_when_the_lives_are_gone(self):
        app = App(self.root, self.path)
        self.assertEqual(self.overlay_texts(app), [])
        self.lose(app)
        self.assertEqual(self.overlay_texts(app), ["Out of lives", "Level 1", "Click or press R to try again"])

    def test_a_lost_level_keeps_its_board_and_card_when_the_player_comes_back(self):
        app = App(self.root, self.path)
        self.lose(app)
        app.open_level(2)
        self.assertFalse(app.game.lost)
        self.assertEqual(self.overlay_texts(app), [])
        app.open_level(1)
        self.assertTrue(app.game.lost)
        self.assertIn("Out of lives", self.overlay_texts(app))
        self.assertIn("1", self.saved()["boards"])

    def test_r_drops_the_board_of_a_lost_level(self):
        app = App(self.root, self.path)
        self.lose(app)
        app.on_key(SimpleNamespace(keysym="r", keycode=0))
        self.assertFalse(app.game.lost)
        self.assertEqual(self.overlay_texts(app), [])
        self.assertEqual(self.saved()["boards"], {})

    def test_a_cleared_level_drops_its_board(self):
        app = App(self.root, self.path)
        app.open_level(5)
        g = app.game
        app.show_hint()
        self.assertIn("5", self.saved()["boards"])
        for cell in range(g.width * g.height):
            if cell not in g.mines and cell not in g.opened:
                app.open_cell(cell)
        self.assertTrue(g.won)
        self.assertNotIn("5", self.saved()["boards"])

    def test_the_old_single_board_is_read_once_as_the_board_of_its_level(self):
        game = Game(2)
        game.hint()
        board = json.loads(json.dumps(game.get_board()))
        self.path.write_text(json.dumps({"level": 2, "board": board}), encoding="utf-8")
        app = App(self.root, self.path)
        self.assertEqual(app.game.level, 2)
        self.assertEqual(app.game.get_board(), board)
        app.save_board()
        saved = self.saved()
        self.assertNotIn("board", saved)
        self.assertEqual(saved["boards"], {"2": board})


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


class TestChordClicks(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.app = App(self.root, Path(self.folder.name) / "progress.json")
        self.app.game = make_game(*CHORD)
        self.app.reset_board()
        self.app.draw_static()
        self.app.draw()
        # A window that is not on the screen yet gets no events from event_generate.
        self.root.update()

    def at(self, cell):
        left, top, right, bottom = self.app.get_box(cell)
        return SimpleNamespace(x=(left + right) / 2, y=(top + bottom) / 2)

    def test_a_click_on_an_open_number_with_its_flags_opens_around_it(self):
        app = self.app
        app.on_flag(self.at(2))
        app.on_click(self.at(4))
        self.assertEqual(app.game.opened, {0, 1, 3, 4})
        app.on_flag(self.at(6))
        app.on_click(self.at(4))
        self.assertTrue(app.game.won)
        for cell in (5, 7, 8):
            self.assertIn(("pop", cell), app.events)
        self.assertEqual(app.progress["stars"], {"1": 3})

    def test_a_wrong_flag_costs_a_life_and_a_star(self):
        app = self.app
        app.on_flag(self.at(2))
        app.on_flag(self.at(5))
        app.on_click(self.at(4))
        self.assertEqual(app.game.hits, [6])
        self.assertIn(("boom", 6), app.events)
        self.assertEqual(app.message, TIPS["hit"])
        self.assertEqual(app.game.stars, 2)

    def test_a_chord_that_opens_nothing_changes_nothing(self):
        app = self.app
        app.message = "kept"
        app.on_click(self.at(4))
        app.on_click(self.at(0))
        self.assertEqual((app.game.opened, app.game.flags, app.events), ({0, 1, 3, 4}, set(), {}))
        self.assertEqual(app.message, "kept")

    def test_the_middle_button_chords_off_a_mac_and_flags_on_a_mac(self):
        app = self.app
        app.bind_mouse(False)
        app.on_flag(self.at(2))
        app.on_flag(self.at(6))
        app.canvas.event_generate("<Button-2>", x=self.at(4).x, y=self.at(4).y)
        self.assertTrue(app.game.won)
        app.open_level()
        app.game = make_game(*CHORD)
        app.reset_board()
        app.bind_mouse(True)
        app.canvas.event_generate("<Button-2>", x=self.at(5).x, y=self.at(5).y)
        self.assertEqual(app.game.flags, {5})
        app.canvas.event_generate("<Button-3>", x=self.at(5).x, y=self.at(5).y)
        self.assertEqual(app.game.flags, set())

    def test_the_window_binds_button_2_to_flag_only_on_a_mac(self):
        calls = []
        for platform in ("darwin", "win32", "linux"):
            fake = SimpleNamespace(platform=platform)
            with mock.patch.object(pgminefield, "sys", fake), mock.patch.object(App, "bind_mouse", lambda _, mac: calls.append(mac)):
                App(tk.Toplevel(self.root))
        self.assertEqual(calls, [True, False, False])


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
