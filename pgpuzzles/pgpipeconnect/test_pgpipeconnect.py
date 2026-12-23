"""Tests of the rules and the levels. Run them with
`python -m unittest pgpuzzles.pgpipeconnect.test_pgpipeconnect` in the top folder of the
repository."""

import random
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.helpers import load_progress
from pgpuzzles.pgpipeconnect.make_levels import LAST_LEVELS, SHORTEST, compute_difficulty, get_ends, make_pipes
from pgpuzzles.pgpipeconnect.pgpipeconnect import (
    LEVELS_FILE, PIPES, TIPS, App, Game, Level, cut_pipe, find_neighbors, get_part, read_level, read_levels,
    write_level,
)

LEVELS = read_levels()
LINES = [line for line in LEVELS_FILE.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]

# Four pipes, one in each row: red from 0 to 3, blue from 4 to 7, green from 8 to 11, yellow from
# 12 to 15.
ROWS = read_level("0 RrrR BbbB GggG YyyY")

# The two blue dots, 3 and 6, lie beside each other, but their pipe has to go around to fill the board.
AROUND = Level(3, {"r": (0, 1, 2), "b": (3, 4, 5, 8, 7, 6)})


def draw_pipe(game, *cells):
    """Draws a pipe as the mouse does: press on the first cell, drag to the others and release."""
    game.press(cells[0])
    for cell in cells[1:]:
        game.drag(cell)
    game.release()


def count_solutions(size, ends):
    """Returns in how many ways pipes can connect the ends and fill the board.

    ends gives the color of each cell that is an end. The count goes through the cells one by one.
    All it keeps of the cells before is which pipes cross the border to the cells after, and how
    many ways lead there. A crossing is a color, if the pipe comes from an end, or else a number
    that the other crossing of the same pipe has too. 0 is no crossing. The first crossing goes to
    the right and the others go down, one for each column.
    """
    ways = {(0,) * (size + 1): 1}
    for cell in range(size * size):
        row, column = divmod(cell, size)
        color = ends.get(cell)
        place = column + 1
        outs = []
        if column < size - 1:
            outs.append(0)
        if row < size - 1:
            outs.append(place)
        after = {}
        for state, count in ways.items():
            left, up = state[0], state[place]
            base = list(state)
            base[0] = base[place] = 0
            results = []
            if color is not None:
                if left and up:
                    continue
                crossing = left or up
                if not crossing:
                    for out in outs:
                        result = base.copy()
                        result[out] = color
                        results.append(result)
                elif crossing == color:
                    results.append(base)
                elif isinstance(crossing, int):
                    base[base.index(crossing)] = color
                    results.append(base)
            elif left and up:
                if left == up:
                    # Two ends of one color meet, but a pipe without ends must not close to a ring.
                    if isinstance(left, str):
                        results.append(base)
                elif isinstance(left, int):
                    base[base.index(left)] = up
                    results.append(base)
                elif isinstance(up, int):
                    base[base.index(up)] = left
                    results.append(base)
            elif left or up:
                for out in outs:
                    result = base.copy()
                    result[out] = left or up
                    results.append(result)
            elif len(outs) == 2:
                base[0] = base[place] = size + 1
                results.append(base)
            for result in results:
                # Number the crossings in order, so that equal borders are equal tuples.
                numbers = {}
                key = tuple([
                    numbers.setdefault(value, len(numbers) + 1) if value and isinstance(value, int) else value
                    for value in result
                ])
                after[key] = after.get(key, 0) + count
        ways = after
    return sum(ways.values())


class TestRules(unittest.TestCase):
    def test_pipe_connects_two_dots(self):
        game = Game(levels=[ROWS])
        draw_pipe(game, 0, 1, 2)
        self.assertFalse(game.is_connected("r"))
        draw_pipe(game, 2, 3)
        self.assertTrue(game.is_connected("r"))
        self.assertEqual(game.pipes["r"], (0, 1, 2, 3))
        self.assertEqual((game.connected, game.filled), (1, 4))

    def test_drag_fills_in_the_cells_it_skips(self):
        game = Game(levels=[ROWS])
        draw_pipe(game, 0, 3)
        self.assertEqual(game.pipes["r"], (0, 1, 2, 3))

    def test_drag_goes_around_a_dot_of_another_color(self):
        game = Game(levels=[ROWS])
        draw_pipe(game, 0, 5)
        self.assertEqual(game.pipes["r"], (0, 1, 5))

    def test_pipe_cannot_enter_a_dot_of_another_color(self):
        game = Game(levels=[ROWS])
        draw_pipe(game, 0, 4)
        self.assertEqual(game.pipes["r"], ())
        self.assertEqual((game.moves, game.history), (0, []))

    def test_pipe_ends_at_the_second_dot(self):
        game = Game(levels=[Level(3, {"r": (0, 1), "b": (6, 7, 8)})])
        draw_pipe(game, 0, 1, 2)
        self.assertEqual(game.pipes["r"], (0, 1))

    def test_drawing_starts_only_at_a_dot_or_a_pipe(self):
        game = Game(levels=[ROWS])
        self.assertFalse(game.press(1))
        draw_pipe(game, 0, 1)
        self.assertTrue(game.press(1))

    def test_turning_back_shortens_the_pipe(self):
        game = Game(levels=[ROWS])
        draw_pipe(game, 0, 1, 2, 6, 5, 1)
        self.assertEqual(game.pipes["r"], (0, 1))

    def test_pipe_in_the_way_is_cut(self):
        game = Game(levels=[ROWS])
        draw_pipe(game, 4, 7)
        draw_pipe(game, 0, 2, 6)
        self.assertEqual(game.pipes["b"], (4, 5))
        draw_pipe(game, 0, 1, 5)
        self.assertEqual(game.pipes["b"], ())

    def test_cut_pipe_comes_back_when_the_other_one_turns_back(self):
        game = Game(levels=[ROWS])
        draw_pipe(game, 4, 7)
        game.press(0)
        game.drag(5)
        self.assertEqual(game.pipes["b"], ())
        game.drag(1)
        self.assertEqual(game.pipes["b"], (4, 5, 6, 7))

    def test_longer_part_of_a_finished_pipe_stays(self):
        for cell, pipe in ((1, (3, 2, 1)), (2, (0, 1, 2))):
            game = Game(levels=[ROWS])
            draw_pipe(game, 0, 3)
            game.press(cell)
            self.assertEqual(game.pipes["r"], pipe)

    def test_click_on_a_dot_removes_its_pipe(self):
        game = Game(levels=[ROWS])
        draw_pipe(game, 0, 3)
        draw_pipe(game, 3)
        self.assertEqual(game.pipes["r"], ())

    def test_only_another_color_counts_as_a_move(self):
        game = Game(levels=[ROWS])
        for cells, moves in (((0, 2), 1), ((2, 3), 1), ((0, 1), 1), ((4, 7), 2), ((0, 3), 3), ((8,), 3)):
            draw_pipe(game, *cells)
            self.assertEqual(game.moves, moves, cells)

    def test_undo_takes_back_a_move_but_still_counts_it(self):
        game = Game(levels=[ROWS])
        draw_pipe(game, 4, 7)
        draw_pipe(game, 0, 1, 5)
        game.undo()
        self.assertEqual(game.pipes, {"r": (), "b": (4, 5, 6, 7), "g": (), "y": ()})
        self.assertEqual(game.moves, 2)
        game.undo()
        game.undo()
        self.assertEqual(game.filled, 0)

    def test_level_is_cleared_only_when_the_board_is_full(self):
        game = Game(levels=[AROUND])
        draw_pipe(game, 0, 2)
        draw_pipe(game, 3, 6)
        self.assertEqual(game.connected, 2)
        self.assertFalse(game.won)
        draw_pipe(game, 3, 5, 8, 6)
        self.assertTrue(game.won)

    def test_stars_go_out_with_moves_and_hints_but_one_stays(self):
        game = Game(levels=[ROWS])
        for moves, stars in ((0, 3), (6, 3), (7, 2), (10, 2), (11, 1)):
            game.moves = moves
            self.assertEqual(game.stars, stars, moves)
        game.hint()
        self.assertEqual(game.stars, 1)
        game.moves = 0
        self.assertEqual(game.stars, 2)

    def test_hints_lead_to_the_end(self):
        for level in (1, 50, 100):
            game = Game(level)
            for _ in game.pipes:
                self.assertFalse(game.won)
                self.assertTrue(game.is_connected(game.hint()))
            self.assertTrue(game.won)
            self.assertEqual(game.stars, 1)
            self.assertIsNone(game.hint())

    def test_hint_starts_with_a_pipe_that_is_wrong(self):
        game = Game(levels=[AROUND])
        draw_pipe(game, 0, 1)
        draw_pipe(game, 3, 6)
        self.assertEqual(game.hint(), "b")
        self.assertEqual(game.hint(), "r")

    def test_hint_for_the_same_color_is_free(self):
        game = Game(levels=[ROWS])
        color = game.hint()
        game.undo()
        self.assertEqual(game.hint(), color)
        self.assertEqual(game.hinted, {color})

    def test_next_level_starts_when_this_one_is_cleared(self):
        game = Game(levels=[AROUND, ROWS])
        game.next_level()
        self.assertEqual(game.level, 1)
        while not game.won:
            game.hint()
        game.next_level()
        self.assertEqual((game.level, game.filled, game.hinted), (2, 0, set()))
        while not game.won:
            game.hint()
        game.next_level()
        self.assertEqual(game.level, 1)

    def test_cut_pipe_keeps_the_part_before_the_cut(self):
        self.assertEqual(cut_pipe((0, 1, 2, 3), {7}), (0, 1, 2, 3))
        self.assertEqual(cut_pipe((0, 1, 2, 3), {3, 2}), (0, 1))
        self.assertEqual(cut_pipe((0, 1, 2, 3), {1}), ())


class TestLevels(unittest.TestCase):
    def check_pipes(self, size, pipes, message):
        """Checks that pipes fill a board, and that none is too short or touches itself."""
        neighbors = find_neighbors(size)
        self.assertEqual(sorted(cell for pipe in pipes for cell in pipe), list(range(size * size)), message)
        for pipe in pipes:
            self.assertGreaterEqual(len(pipe), SHORTEST, message)
            for index, cell in enumerate(pipe):
                beside = {*pipe[max(index - 1, 0):index], *pipe[index + 1:index + 2]}
                self.assertEqual(beside, set(neighbors[cell]) & set(pipe), message)

    def test_pipes_fill_the_board_and_never_touch_themselves(self):
        for number, level in enumerate(LEVELS, 1):
            self.check_pipes(level.size, level.pipes.values(), number)
            self.assertEqual(level.pipes.keys(), set(list(PIPES)[:len(level.pipes)]), number)

    def test_every_level_has_one_solution(self):
        for number, level in enumerate(LEVELS, 1):
            self.assertEqual(count_solutions(level.size, get_ends(level.pipes.values())), 1, number)

    def test_difficulties_are_right_and_never_fall(self):
        difficulties = [compute_difficulty(level.size, get_ends(level.pipes.values())) for level in LEVELS]
        self.assertEqual(difficulties, [int(line.split()[0]) for line in LINES])
        self.assertEqual(difficulties, sorted(difficulties))

    def test_boards_grow(self):
        sizes = [level.size for level in LEVELS]
        self.assertEqual(sizes, sorted(sizes))
        self.assertEqual({size: number for number, size in enumerate(sizes, 1)}, LAST_LEVELS)

    def test_no_level_comes_twice(self):
        self.assertEqual(len({line.split(maxsplit=1)[1].lower() for line in LINES}), len(LINES))

    def test_level_is_written_as_it_is_read(self):
        for line, level in zip(LINES, LEVELS):
            self.assertEqual(write_level(level, line.split()[0]), line)

    def test_random_pipes_fill_the_board_and_never_touch_themselves(self):
        for size, count in ((5, 3), (6, 6), (8, 5), (8, 8)):
            pipes = make_pipes(size, count, random.Random(1))
            self.assertEqual(len(pipes), count)
            self.check_pipes(size, pipes, (size, count))


class TestDifficulty(unittest.TestCase):
    def test_difficulty_is_zero_if_everything_follows_from_the_rules(self):
        self.assertEqual(compute_difficulty(3, {0: "r", 2: "r", 3: "b", 5: "b", 6: "g", 8: "g"}), 0)

    def test_only_boards_with_one_solution_have_a_difficulty(self):
        found = {True: 0, False: 0}
        for seed in range(150):
            rng = random.Random(seed)
            size = rng.choice((5, 6))
            ends = get_ends(make_pipes(size, rng.randint(size - 2, size), rng))
            unique = count_solutions(size, ends) == 1
            if compute_difficulty(size, ends) is not None:
                self.assertTrue(unique, seed)
            found[unique] += 1
        self.assertGreater(min(found.values()), 0)


class TestDrawing(unittest.TestCase):
    def test_get_part(self):
        points = [(0, 0), (10, 0), (10, 10)]
        self.assertEqual(get_part(points, 0), [(0, 0), (0, 0)])
        self.assertEqual(get_part(points, 0.75), [(0, 0), (10, 0), (10, 5)])
        self.assertEqual(get_part(points, 1), points)


class TestProgress(unittest.TestCase):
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

    def test_a_level_is_left_and_comes_back_from_its_start(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            app = App(tk.Toplevel(root), path)
            pipe = next(iter(app.game.solution.values()))
            for cell, handle in zip((pipe[0], *pipe), (app.on_press, *[app.on_drag] * len(pipe))):
                x, y = app.get_place(cell)
                handle(SimpleNamespace(x=x, y=y))
            app.on_release(SimpleNamespace(x=x, y=y))
            self.assertTrue(app.game.moves)
            app.on_key(SimpleNamespace(keysym="Right", keycode=0))
            app.on_key(SimpleNamespace(keysym="Left", keycode=0))
            self.assertEqual((app.game.level, app.game.moves), (1, 0))
            self.assertEqual(load_progress(path), {"level": 1})

    def test_e_asks_and_a_second_e_erases_the_stars_and_opens_level_1(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            path.write_text('{"level": 2, "stars": {"1": 3}, "theme": "light"}', encoding="utf-8")
            app = App(tk.Toplevel(root), path)
            app.on_key(SimpleNamespace(keysym="e", keycode=0))
            self.assertEqual((app.game.level, app.message), (2, TIPS["erase"]))
            self.assertEqual(load_progress(path)["stars"], {"1": 3})
            app.on_key(SimpleNamespace(keysym="e", keycode=0))
            self.assertEqual((app.game.level, app.message), (1, TIPS["start"]))
            self.assertEqual(load_progress(path), {"level": 1, "theme": "light"})

    def test_a_click_takes_back_the_question_to_erase(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            path.write_text('{"level": 2, "stars": {"1": 3}}', encoding="utf-8")
            app = App(tk.Toplevel(root), path)
            empty = next(cell for cell in range(app.game.size ** 2) if app.game.get_color(cell) is None)
            # A click on an empty cell, then one beside the board.
            for x, y in (app.get_place(empty), (1, 1)):
                app.on_key(SimpleNamespace(keysym="e", keycode=0))
                self.assertEqual(app.message, TIPS["erase"])
                app.on_press(SimpleNamespace(x=x, y=y))
                self.assertNotEqual(app.message, TIPS["erase"])
                # The next E asks again: it does not erase.
                app.on_key(SimpleNamespace(keysym="e", keycode=0))
                app.on_key(SimpleNamespace(keysym="x", keycode=0))
                self.assertEqual(load_progress(path)["stars"], {"1": 3})


if __name__ == "__main__":
    unittest.main()
