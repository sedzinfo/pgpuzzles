"""Tests of the rules, the line solver and the levels. Run them with
`python -m unittest pgpuzzles.pgnonogram.test_pgnonogram` in the top folder of the repository."""

import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pgpuzzles.helpers import load_progress
from pgpuzzles.pgnonogram.make_levels import PICTURES, compute_difficulty, make_level, write_level
from pgpuzzles.pgnonogram.pgnonogram import (
    TIPS, App, BOARD_HEIGHT, BOARD_WIDTH, CELL_SMALLEST, FILLED, LEVELS_FILE, MARGIN, MARKED, STRIP, UNKNOWN, Game, Hint, Level,
    count_decided, fit_board, get_clues, get_columns, read_level, read_levels, solve_grid, solve_line,
)

LEVELS = read_levels()
LINES = [line for line in LEVELS_FILE.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]


def make_game(*pictures):
    """Returns a game with these pictures as its levels, each a string of rows."""
    return Game(levels=[Level(f"Picture {i}", tuple(picture.split()), 0) for i, picture in enumerate(pictures, 1)])


def solve_picture(picture):
    """Returns what the line solver makes of a tuple of rows."""
    return solve_grid([get_clues(row) for row in picture], [get_clues(column) for column in get_columns(picture)])


def count_solutions(row_clues, column_clues, most=2):
    """Counts the pictures that fit the numbers, up to most, by trying row after row.

    This doesn't use the line solver, so that it can check it. A row goes on only if every column
    can still fit its numbers: the runs it has finished are the first ones, and the run it is in
    isn't longer than the next one.
    """
    width = len(column_clues)

    def get_rows(clues, size):
        """Yields every row of this size that fits its numbers."""
        if not clues or clues == [0]:
            yield UNKNOWN * size
            return
        first, rest = clues[0], clues[1:]
        room = sum(rest) + len(rest)
        for start in range(size - first - room + 1):
            head = UNKNOWN * start + FILLED * first
            if rest:
                for tail in get_rows(rest, size - len(head) - 1):
                    yield head + UNKNOWN + tail
            else:
                yield head + UNKNOWN * (size - len(head))

    def fits(rows, last):
        for column in range(width):
            line = "".join(row[column] for row in rows)
            runs = [len(run) for run in line.split(UNKNOWN) if run]
            clues = [clue for clue in column_clues[column] if clue]
            open_run = line.endswith(FILLED)
            done = runs[:-1] if open_run else runs
            if done != clues[:len(done)]:
                return False
            if open_run and (len(done) >= len(clues) or runs[-1] > clues[len(done)]):
                return False
            if last and runs != clues:
                return False
        return True

    found = 0

    def search(rows):
        nonlocal found
        if found >= most:
            return
        if len(rows) == len(row_clues):
            found += fits(rows, True)
            return
        for row in get_rows(row_clues[len(rows)], width):
            if fits(rows + [row], False):
                search(rows + [row])

    search([])
    return found


class TestLines(unittest.TestCase):
    def test_clues_are_the_runs_of_filled_cells(self):
        self.assertEqual(get_clues("##.#..###"), [2, 1, 3])
        self.assertEqual(get_clues("....."), [0])

    def test_a_long_run_fills_the_middle_of_its_line(self):
        self.assertEqual(solve_line([4], "....."), ".###.")
        self.assertEqual(solve_line([3, 1], "....."), "###x#")

    def test_a_line_with_all_its_numbers_is_decided(self):
        self.assertEqual(solve_line([2, 1], "...."), "##x#")
        self.assertEqual(solve_line([5], "....."), "#####")
        self.assertEqual(solve_line([0], "..."), "xxx")

    def test_known_cells_decide_the_rest(self):
        self.assertEqual(solve_line([2], "#...."), "##xxx")
        self.assertEqual(solve_line([2], "...#."), "xx.#.")
        self.assertEqual(solve_line([1, 1], "x#..x"), "x#x#x")
        self.assertEqual(solve_line([3], "x...."), "x.##.")

    def test_an_empty_cell_between_runs_is_found(self):
        self.assertEqual(solve_line([1, 1], "#.#.."), "#x#xx")
        self.assertEqual(solve_line([2, 2], "##.##"), "##x##")

    def test_a_line_that_cannot_fit_is_none(self):
        self.assertIsNone(solve_line([3], "x.x.."))
        self.assertIsNone(solve_line([1], "#.#"))
        self.assertIsNone(solve_line([2, 2], "...."))

    def test_the_line_solver_agrees_with_trying_every_line(self):
        # Every line of 7 cells, every numbers that fit, and some known cells.
        import itertools

        for answer in itertools.product((FILLED, MARKED), repeat=7):
            answer = "".join(answer)
            clues = get_clues(answer)
            for known in range(0, 128, 5):
                line = "".join(a if known >> i & 1 else UNKNOWN for i, a in enumerate(answer))
                new = solve_line(clues, line)
                self.assertIsNotNone(new, (answer, line))
                for cell, right, old in zip(new, answer, line):
                    # What the solver decides is right, and what was known stays.
                    self.assertIn(cell, (UNKNOWN, right))
                    if old != UNKNOWN:
                        self.assertEqual(cell, old)
                # Whatever it leaves open can be both ways: another line fits there.
                other = [a for a in itertools.product((FILLED, MARKED), repeat=7)
                         if get_clues("".join(a)) == clues and all(o == UNKNOWN or o == c for o, c in zip(line, a))]
                for index, cell in enumerate(new):
                    values = {a[index] for a in other}
                    self.assertEqual(cell == UNKNOWN, len(values) == 2, (clues, line, new))


class TestSolver(unittest.TestCase):
    def test_a_picture_is_solved_by_going_over_the_lines_again(self):
        solution = solve_picture(("..#..", ".###.", "#####", "..#..", ".#.#."))
        self.assertTrue(solution.solved)
        self.assertEqual(solution.passes, 2)
        self.assertEqual([row.replace(MARKED, UNKNOWN) for row in solution.grid][2], FILLED * 5)

    def test_a_picture_with_two_solutions_is_not_solved(self):
        solution = solve_picture(("#.", ".#"))
        self.assertFalse(solution.solved)
        self.assertEqual(solution.grid, (UNKNOWN * 2,) * 2)
        self.assertEqual(count_solutions([[1], [1]], [[1], [1]]), 2)

    def test_numbers_that_do_not_fit_are_a_contradiction(self):
        self.assertIsNone(solve_grid([[2], [0]], [[1], [0]]).solved)

    def test_the_solver_starts_from_the_cells_that_are_known(self):
        self.assertTrue(solve_grid([[1], [1]], [[1], [1]], ("#.", "..")).solved)

    def test_solutions_are_counted_without_the_line_solver(self):
        self.assertEqual(count_solutions([[2], [1]], [[2], [1], [0]]), 1)


class TestRules(unittest.TestCase):
    def test_a_second_button_during_a_stroke_is_ignored(self):
        game = make_game("##### ##### ##### ##### #####")
        game.begin(0, 0, FILLED)
        self.assertIsNone(game.begin(2, 2, MARKED))
        game.drag(0, 2)
        self.assertTrue(game.end())
        self.assertEqual(game.grid[0], "###..")
        self.assertEqual(len(game.history), 1)
        game.undo()
        self.assertEqual(game.grid, ("." * 5,) * 5)

    def test_a_click_fills_a_cell_and_another_takes_it_back(self):
        game = make_game("#. .#")
        self.assertTrue(game.paint((0, 0), (0, 0), FILLED))
        self.assertEqual(game.grid, ("#.", ".."))
        self.assertTrue(game.paint((0, 0), (0, 0), FILLED))
        self.assertEqual(game.grid, ("..", ".."))

    def test_a_click_can_mark_a_cell_and_unmark_it(self):
        game = make_game("#. .#")
        game.paint((0, 1), (0, 1), MARKED)
        self.assertEqual(game.grid, (".x", ".."))
        game.paint((0, 1), (0, 1), MARKED)
        self.assertEqual(game.grid, ("..", ".."))

    def test_a_click_on_a_marked_cell_fills_it(self):
        game = make_game("#. .#")
        game.paint((0, 0), (0, 0), MARKED)
        game.paint((0, 0), (0, 0), FILLED)
        self.assertEqual(game.grid[0], "#.")

    def test_a_drag_does_the_cells_of_a_line_and_not_the_ones_beside_it(self):
        game = make_game("##### ##### ##### ##### #####")
        game.begin(1, 1, FILLED)
        game.drag(1, 3)
        # A little off the row still goes along the row.
        game.drag(2, 3)
        self.assertEqual(game.grid[1], ".###.")
        game.drag(4, 1)
        self.assertEqual(game.grid[1], ".#...")
        self.assertEqual([row[1] for row in game.grid], [".", "#", "#", "#", "#"])
        game.end()

    def test_a_drag_leaves_marked_cells_alone(self):
        game = make_game("##### ##### ##### ##### #####")
        game.paint((0, 2), (0, 2), MARKED)
        game.paint((0, 0), (0, 4), FILLED)
        self.assertEqual(game.grid[0], "##x##")

    def test_a_drag_that_erases_erases_only_cells_of_its_kind(self):
        game = make_game("##### ##### ##### ##### #####")
        game.paint((0, 0), (0, 4), FILLED)
        game.paint((0, 2), (0, 2), MARKED)
        game.paint((0, 0), (0, 4), FILLED)
        self.assertEqual(game.grid[0], "..x..")

    def test_a_stroke_can_be_taken_back_as_a_whole(self):
        game = make_game("##### ##### ##### ##### #####")
        game.paint((0, 0), (0, 3), FILLED)
        game.paint((2, 2), (4, 2), MARKED)
        game.undo()
        self.assertEqual(game.grid[2], "." * 5)
        game.undo()
        self.assertEqual(game.grid, ("." * 5,) * 5)
        game.undo()
        self.assertEqual(game.grid, ("." * 5,) * 5)

    def test_a_stroke_that_goes_back_covers_only_the_cells_it_ends_on(self):
        game = make_game("## ..")
        game.begin(0, 0, FILLED)
        game.drag(0, 0)
        game.drag(0, 1)
        game.drag(0, 0)
        self.assertEqual(game.grid, ("#.", ".."))
        self.assertTrue(game.end())
        self.assertEqual(len(game.history), 1)

    def test_the_level_is_cleared_when_every_line_fits_its_numbers(self):
        game = make_game("#.# .#. #.#")
        for row, column in ((0, 0), (0, 2), (1, 1), (2, 0)):
            self.assertFalse(game.won)
            game.paint((row, column), (row, column), FILLED)
        self.assertFalse(game.won)
        game.paint((2, 2), (2, 2), FILLED)
        self.assertTrue(game.won)

    def test_marks_do_not_matter_for_winning(self):
        game = make_game("#. .#")
        game.paint((0, 1), (0, 1), MARKED)
        game.paint((0, 0), (0, 0), FILLED)
        game.paint((1, 1), (1, 1), FILLED)
        self.assertTrue(game.won)
        self.assertFalse(game.paint((0, 0), (0, 0), FILLED))
        self.assertEqual(game.grid, ("#x", ".#"))

    def test_a_line_is_done_when_its_filled_cells_fit_its_numbers(self):
        game = make_game("##. ..#")
        self.assertFalse(game.is_done("row", 0))
        game.paint((0, 0), (0, 1), FILLED)
        self.assertTrue(game.is_done("row", 0))
        self.assertFalse(game.is_done("column", 2))
        self.assertTrue(game.is_done("column", 0))
        self.assertFalse(game.is_done("row", 1))

    def test_next_level_starts_when_this_one_is_cleared(self):
        game = make_game("#", "#")
        game.next_level()
        self.assertEqual(game.level, 1)
        game.paint((0, 0), (0, 0), FILLED)
        game.next_level()
        self.assertEqual(game.level, 2)
        game.paint((0, 0), (0, 0), FILLED)
        game.next_level()
        self.assertEqual(game.level, 1)


class TestHints(unittest.TestCase):
    def test_hint_sets_a_cell_that_a_line_decides(self):
        game = make_game("#### ....")
        hint = game.hint()
        self.assertEqual(hint, Hint(0, 0, FILLED, ("row", 0)))
        self.assertEqual(game.grid, ("#...", "...."))
        self.assertEqual(game.hints, 1)

    def test_hint_picks_the_line_that_decides_the_most(self):
        # Row 0 decides one cell, column 2 decides five, and the empty column 4 decides five too.
        game = make_game(".###. #.#.. #.#.. #.#.. #.#..")
        self.assertEqual(game.hint(), Hint(0, 2, FILLED, ("column", 2)))

    def test_hint_prefers_rows_to_columns_and_lower_lines_to_higher_ones(self):
        game = make_game("#.... #.... #.... #.... #####")
        self.assertEqual(game.hint(), Hint(4, 0, FILLED, ("row", 4)))
        game = make_game("##### ..... #...# ..... .....")
        self.assertEqual(game.hint(), Hint(0, 0, FILLED, ("row", 0)))

    def test_hint_line_decides_at_least_as_much_as_any_other_in_every_level(self):
        for level in LEVELS:
            game = Game(levels=[level])
            counts = {}
            for kind, count, clues in (("row", game.rows, game.row_clues), ("column", game.columns, game.column_clues)):
                for index in range(count):
                    line = game.get_line(kind, index)
                    counts[kind, index] = count_decided(line, solve_line(clues[index], line))
            hint = game.hint()
            self.assertEqual(counts[hint.line], max(counts.values()), level.name)
            self.assertEqual(hint.line, next(line for line, count in counts.items() if count == max(counts.values())))

    def test_every_hint_is_right_and_leads_to_the_end(self):
        game = make_game("..#.. .###. ##### ..#.. .#.#.")
        for _ in range(25):
            if game.won:
                break
            hint = game.hint()
            self.assertEqual(hint.value == FILLED, game.picture[hint.row][hint.column] == FILLED)
            self.assertIsNone(game.get_wrong())
        self.assertTrue(game.won)
        self.assertIsNone(game.hint())

    def test_hint_sets_a_wrong_cell_right_first(self):
        game = make_game("#. .#")
        game.paint((0, 1), (0, 1), FILLED)
        hint = game.hint()
        self.assertEqual((hint.row, hint.column, hint.value, hint.line), (0, 1, MARKED, None))
        game.paint((0, 0), (0, 0), MARKED)
        hint = game.hint()
        self.assertEqual((hint.row, hint.column, hint.value), (0, 0, FILLED))

    def test_hint_can_be_taken_back_but_the_star_is_gone(self):
        game = make_game("#### ....")
        game.hint()
        self.assertEqual(game.stars, 2)
        game.undo()
        self.assertEqual(game.grid, ("....", "...."))
        self.assertEqual(game.stars, 2)

    def test_stars_go_out_with_hints_but_one_stays(self):
        game = make_game("#### ####")
        self.assertEqual(game.stars, 3)
        game.hint()
        game.hint()
        self.assertEqual(game.stars, 1)
        game.hint()
        self.assertEqual(game.stars, 1)

    def test_a_new_try_starts_with_all_the_stars(self):
        game = make_game("#### ####")
        game.hint()
        game.start()
        self.assertEqual((game.stars, game.hints), (3, 0))


class TestFile(unittest.TestCase):
    def test_level_is_written_as_it_is_read(self):
        level = read_level("12 Small_fish ..... .##.#")
        self.assertEqual(level, Level("Small fish", (".....", ".##.#"), 12.0))
        self.assertEqual(write_level(12, "Small fish", [".....", ".##.#"]), "12 Small_fish ..... .##.#")


class TestLevels(unittest.TestCase):
    def test_there_are_at_least_forty_levels_and_one_for_each_picture(self):
        self.assertGreaterEqual(len(LEVELS), 40)
        self.assertEqual(len(LEVELS), len(PICTURES))
        self.assertEqual(sorted(level.name for level in LEVELS), sorted(name for name, _ in PICTURES))

    def test_names_differ_and_pictures_are_of_one_size_and_only_cells(self):
        self.assertEqual(len({level.name for level in LEVELS}), len(LEVELS))
        for level in LEVELS:
            self.assertEqual(len({len(row) for row in level.picture}), 1, level.name)
            self.assertLessEqual(set("".join(level.picture)), {FILLED, UNKNOWN}, level.name)

    def test_sizes_go_from_5_by_5_up_to_15_by_15(self):
        sizes = [(len(level.picture[0]), len(level.picture)) for level in LEVELS]
        self.assertIn((5, 5), sizes)
        self.assertIn((15, 15), sizes)
        self.assertLessEqual(max(max(size) for size in sizes), 15)
        self.assertGreaterEqual(min(min(size) for size in sizes), 5)

    def test_every_level_is_solved_by_logic_alone(self):
        for level in LEVELS:
            solution = solve_picture(level.picture)
            self.assertTrue(solution.solved, level.name)
            found = tuple(row.replace(MARKED, UNKNOWN) for row in solution.grid)
            self.assertEqual(found, level.picture, level.name)

    def test_every_level_has_exactly_one_solution(self):
        # Counted by trying rows, which doesn't use the line solver.
        for level in LEVELS:
            rows = [get_clues(row) for row in level.picture]
            columns = [get_clues(column) for column in get_columns(level.picture)]
            self.assertEqual(count_solutions(rows, columns), 1, level.name)

    def test_the_numbers_match_the_picture(self):
        for level in LEVELS:
            game = Game(levels=[level])
            for row, clues in zip(level.picture, game.row_clues):
                self.assertEqual(sum(clues), row.count(FILLED), level.name)
                self.assertEqual(clues, get_clues(row))
            for column, clues in zip(get_columns(level.picture), game.column_clues):
                self.assertEqual(clues, get_clues(column))
            self.assertEqual(sum(map(sum, game.row_clues)), sum(map(sum, game.column_clues)), level.name)

    def test_each_level_is_at_least_as_hard_as_the_one_before(self):
        difficulties = [level.difficulty for level in LEVELS]
        self.assertEqual(difficulties, sorted(difficulties))

    def test_difficulties_are_those_the_solver_measures(self):
        for level in LEVELS:
            self.assertEqual(level.difficulty, compute_difficulty(solve_picture(level.picture)), level.name)

    def test_the_file_is_the_one_make_levels_writes(self):
        made = sorted((make_level(name, art) for name, art in PICTURES), key=lambda l: (l[0], len(l[2]) * len(l[2][0]), l[1]))
        self.assertEqual(LINES, [write_level(*level) for level in made])

    def test_hints_clear_every_level(self):
        for level in LEVELS:
            game = Game(levels=[level])
            for _ in range(len(level.picture) * len(level.picture[0])):
                hint = game.hint()
                if hint is None:
                    break
                self.assertEqual(hint.value == FILLED, level.picture[hint.row][hint.column] == FILLED, level.name)
            self.assertTrue(game.won, level.name)

    def test_the_numbers_fit_the_board_with_readable_cells(self):
        for level in LEVELS:
            game = Game(levels=[level])
            fit = fit_board(game.row_clues, game.column_clues)
            self.assertLessEqual(fit.numbers_width + game.columns * fit.cell, BOARD_WIDTH - 2 * MARGIN, level.name)
            self.assertLessEqual(
                fit.numbers_height + game.rows * fit.cell, BOARD_HEIGHT - STRIP - 2 * MARGIN, level.name
            )
            self.assertGreaterEqual(fit.cell, CELL_SMALLEST, level.name)
            self.assertGreaterEqual(fit.font, 11, level.name)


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

    def clear_level(self):
        while self.app.game.hint() is not None:
            pass
        self.app.win()

    def test_two_e_in_a_row_erase_also_on_a_cleared_level(self):
        for cleared in (False, True):
            self.app.progress["stars"] = {"1": 3}
            if cleared:
                self.clear_level()
            self.press("e")
            self.assertTrue(self.app.erasing)
            self.assertEqual(self.app.message, TIPS["erase"])
            self.assertIn("stars", self.app.progress)
            self.press("e")
            self.assertNotIn("stars", self.app.progress, cleared)
            self.assertFalse(self.app.erasing)
            self.assertEqual(self.app.game.level, 1)

    def test_the_question_shows_on_a_cleared_level(self):
        # draw_numbers shows the name of the picture only when nobody is asked.
        source = Path(__file__).with_name("pgnonogram.py").read_text(encoding="utf-8")
        self.assertIn("if g.won and not self.erasing:", source)

    def test_any_other_key_answers_no(self):
        for key in ("t", "m", "h", "u", "left", "r", "x", "space"):
            self.press("e")
            self.press(key)
            self.assertFalse(self.app.erasing, key)
            self.press("e")
            self.assertIn("stars", self.app.progress, key)
            self.assertTrue(self.app.erasing, key)
            self.press("x")

    def test_shift_before_e_keeps_the_question(self):
        self.press("e")
        self.press("Shift_L")
        self.press("E")
        self.assertNotIn("stars", self.app.progress)

    def test_a_click_answers_no(self):
        for tags in ((), ("switch",), ("tool", "fill")):
            self.press("e")
            with mock.patch.object(self.app.canvas, "gettags", return_value=tags):
                self.app.on_press(SimpleNamespace(x=0, y=0, num=1))
            self.assertFalse(self.app.erasing, tags)
            self.press("e")
            self.assertIn("stars", self.app.progress, tags)
            self.press("x")


class TestWindow(unittest.TestCase):
    def test_a_move_stays_when_the_player_leaves_the_level_and_comes_back(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            app = App(root, Path(folder) / "progress.json")
            self.assertTrue(app.game.paint((0, 0), (0, 0), FILLED))
            app.save_board()
            grid = app.game.grid
            app.on_key(SimpleNamespace(keysym="Right", keycode=0))
            self.assertEqual(app.game.level, 2)
            app.on_key(SimpleNamespace(keysym="Left", keycode=0))
            self.assertEqual((app.game.level, app.game.grid), (1, grid))
            app.on_key(SimpleNamespace(keysym="r", keycode=0))
            self.assertNotEqual(app.game.grid, grid)
            self.assertNotIn("1", app.get_boards())

    def test_a_stroke_undo_and_hint_save_the_board(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            app = App(root, Path(folder) / "progress.json")
            game = app.game
            level = str(game.level)
            self.assertTrue(game.begin(0, 0, FILLED))
            app.stroke_button = 1
            app.on_release(SimpleNamespace(num=1))
            self.assertEqual(app.get_boards()[level], game.get_board())
            app.on_key(SimpleNamespace(keysym="u", keycode=0))
            self.assertEqual(app.get_boards()[level], game.get_board())
            app.on_key(SimpleNamespace(keysym="h", keycode=0))
            self.assertEqual(game.hints, 1)
            self.assertEqual(app.get_boards()[level], game.get_board())

    def test_keys_wait_while_a_stroke_runs(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            app = App(root, Path(folder) / "progress.json")
            game = app.game
            game.begin(0, 0, FILLED)
            game.drag(0, 2)
            grid = game.grid
            for key in ("h", "u", "backspace", "Right"):
                app.on_key(SimpleNamespace(keysym=key, keycode=0))
            self.assertEqual((game.level, game.grid, game.hints, game.history), (1, grid, 0, []))
            self.assertIsNotNone(game.stroke)

    def test_an_old_file_with_one_board_is_the_board_of_its_level(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        game = Game()
        game.start(3)
        game.paint((0, 0), (0, 0), FILLED)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            path.write_text(json.dumps({"level": 3, "board": game.get_board()}), encoding="utf-8")
            app = App(root, path)
            self.assertEqual((app.game.level, app.game.grid), (3, game.grid))
            self.assertNotIn("board", app.progress)


class TestProgress(unittest.TestCase):
    def test_the_game_starts_and_wins_with_a_damaged_file(self):
        board = make_game("#. .#").get_board()
        for damaged in ({"level": "1"}, {"stars": "x"}, {"stars": [3]}, {"level": 1, "board": [1]},
                        {"level": 1, "board": {"grid": 5}}, {"level": 1, "board": {**board, "grid": [1, 2]}}):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "progress.json"
                path.write_text(json.dumps(damaged), encoding="utf-8")
                progress = load_progress(path)
                game = make_game("#. .#")
                level = progress.get("level")
                if level in range(1, len(game.levels) + 1):
                    game.start(level)
                    game.resume(progress.get("board"))
                best = dict(progress.get("stars", {}))
                best["1"] = max(game.stars, best.get("1", 0))
                self.assertEqual(best["1"], 3)

    def test_level_goes_on_from_a_saved_board(self):
        game = make_game("#.# .#. #.#")
        game.paint((0, 0), (0, 0), FILLED)
        game.paint((1, 0), (1, 2), MARKED)
        game.hint()
        game.undo()
        board = json.loads(json.dumps(game.get_board()))
        other = make_game("#.# .#. #.#")
        self.assertTrue(other.resume(board))
        for name in ("grid", "history", "hints"):
            self.assertEqual(getattr(other, name), getattr(game, name), name)

    def test_board_that_does_not_fit_the_level_is_left_out(self):
        game = make_game("#. .#")
        board = game.get_board()
        wrong = [
            None, {}, [1], {**board, "picture": ["#.", "##"]}, {**board, "grid": ["..", "...."]},
            {**board, "grid": ["..", ".q"]}, {**board, "grid": [".."]}, {**board, "history": [[1, 2]]},
            {**board, "hints": -1}, {**board, "hints": "many"},
        ]
        for other in wrong:
            self.assertFalse(game.resume(other), other)
        self.assertEqual(game.grid, ("..", ".."))
        self.assertTrue(game.resume(board))


if __name__ == "__main__":
    unittest.main()
