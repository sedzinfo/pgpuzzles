"""Tests of the beam rules, the solver and the levels. Run them with
`python -m unittest pgpuzzles.pglaser.test_pglaser` in the top folder of the repository."""

import itertools
import json
import math
import random
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.pglaser.make_levels import NEW_TWISTS, build, choose_twists, get_size
from pgpuzzles.pglaser.pglaser import (
    ARROWS, CROSS_REACH, CROSS_WIDTH, LEVELS_FILE, TURN_TIME, App, get_lit_color, STAR_LIMITS, Game, SearchLimit, get_solution, is_cleared, is_turning, normalize_token,
    read_level, read_levels, solve, trace_beams, turn_token, write_level,
)

LEVELS = read_levels()
LINES = [line for line in LEVELS_FILE.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]


def make_game(*rows, fewest=1):
    """Returns a game with one level, written as the rows of levels.txt."""
    return Game(levels=[read_level(" ".join([str(fewest), "0", *rows]))])


def trace_rows(*rows, unset=frozenset()):
    """Returns the trace of a board written as rows, and the number of its columns."""
    level = read_level(" ".join(["1", "0", *rows]))
    return trace_beams(level.cells, level.width, unset)


def brute_force(cells, width):
    """Returns every setting of the mirrors that turn which clears the board, trying them all."""
    turning = [index for index, token in enumerate(cells) if is_turning(token)]
    clearing = []
    for turns in itertools.product((False, True), repeat=len(turning)):
        board = list(cells)
        for index, turned in zip(turning, turns):
            if turned:
                board[index] = turn_token(board[index])
        if is_cleared(tuple(board), trace_beams(tuple(board), width)):
            clearing.append(tuple(board))
    return clearing


class TestBeams(unittest.TestCase):
    def test_beam_goes_straight_and_stops_at_the_edge(self):
        trace = trace_rows(">..o")
        self.assertEqual(trace.reached, {1, 2, 3})
        self.assertEqual(trace.lit, {3: {"w"}})
        trace = trace_rows(">..")
        self.assertEqual(trace.reached, {1, 2})
        self.assertIn((5, 1, 6, 1, "w"), trace.segments)

    def test_mirrors_reflect_a_beam_in_every_direction(self):
        # The new direction of a beam that goes up, right, down or left into a mirror.
        expected = {
            "/": {"^": ">", ">": "^", "v": "<", "<": "v"},
            "\\": {"^": "<", ">": "v", "v": ">", "<": "^"},
        }
        steps = {"^": (0, -1), ">": (1, 0), "v": (0, 1), "<": (-1, 0)}
        for shape, new in expected.items():
            for arrow, out in new.items():
                rows = [["."] * 3 for _ in range(3)]
                (dx, dy), (ex, ey) = steps[arrow], steps[out]
                rows[1 - dy][1 - dx] = arrow
                rows[1][1] = shape
                rows[1 + ey][1 + ex] = "o"
                trace = trace_rows(*map("".join, rows))
                self.assertEqual(set(trace.lit), {(1 + ey) * 3 + 1 + ex}, (shape, arrow))

    def test_walls_and_other_lasers_stop_a_beam(self):
        self.assertEqual(trace_rows(">#o").lit, {})
        self.assertEqual(trace_rows(">.<").reached, {1})
        self.assertEqual(trace_rows(">xo").dark, {1})
        self.assertEqual(trace_rows(">xo").lit, {})

    def test_target_stops_the_beam(self):
        self.assertEqual(set(trace_rows(">oo").lit), {1})

    def test_splitter_goes_on_and_reflects(self):
        self.assertEqual(set(trace_rows(".o.", ">s/o", "...").lit), {1, 5})
        self.assertEqual(set(trace_rows("...", ">s\\o", ".o.").lit), {5, 7})
        # The other mirrors also take both beams: the beam that goes on is the same, the other turns.
        self.assertEqual(set(trace_rows(".o.", ">s/.", "...").lit), {1})

    def test_fixed_mirror_reflects_but_does_not_turn(self):
        game = make_game(".o.", ">!/.")
        self.assertTrue(game.won)
        self.assertIsNone(game.click(4))
        self.assertEqual(game.clicks, 0)

    def test_colors(self):
        self.assertTrue(make_game(">ro").won, "a target without a color takes any beam")
        self.assertTrue(make_game(">ror").won)
        self.assertFalse(make_game(">rog").won)
        self.assertFalse(make_game(">or").won, "an amber beam is not red")
        self.assertTrue(make_game(">o").won)
        self.assertTrue(make_game(">ror", ">gog").won)
        self.assertFalse(make_game(">ror", ">gor").won)
        self.assertFalse(make_game(">rog", ">gor").won)

    def test_beam_in_a_dark_cell_clears_nothing(self):
        game = make_game(".o.", ">/.", ".x.")
        self.assertTrue(game.won)
        game = make_game(".o.", ">\\.", ".x.")
        self.assertFalse(game.won)
        self.assertEqual(game.trace.dark, {7})
        self.assertEqual(game.trace.lit, {})

    def test_beams_that_go_around_in_a_loop_end(self):
        # A ring of four mirrors with a splitter on its top side. The beam comes round to the
        # splitter in the same direction as before, again and again.
        game = make_game(".v.", "/s\\\\", "...", "\\./")
        self.assertEqual(game.cells[4], "s\\")
        self.assertLessEqual({3, 5, 6, 8, 9, 10, 11}, game.trace.reached)
        self.assertEqual(game.trace.lit, {})

    def test_loop_does_not_hide_a_target(self):
        game = make_game(".v.", "/s\\\\", ".o.", "\\./")
        self.assertTrue(game.won)


class TestSolver(unittest.TestCase):
    def test_solver_finds_the_only_setting(self):
        game = make_game(".o.", ">\\.")
        solution = solve(game.cells, game.width)
        self.assertEqual(solution.count, 1)
        self.assertEqual(solution.settings, {4: "/"})

    def test_mirror_that_no_beam_reaches_gives_two_ways(self):
        game = make_game(">o.", "./.")
        self.assertEqual(solve(game.cells, game.width).count, 2)

    def test_solver_agrees_with_trying_every_setting(self):
        rng = random.Random(5)
        checked = 0
        for attempt in range(300):
            twists = choose_twists(rng.choice((1, 10, 20, 30, 50, 70)), rng)
            width, height = get_size(rng.choice((1, 30, 60)))
            cells = build(rng, width, height, rng.randint(1, 8), twists)
            if cells is None:
                continue
            cells = tuple(token if not is_turning(token) or rng.random() < 0.5 else turn_token(token) for token in cells)
            turning = sum(map(is_turning, cells))
            if turning > 10:
                continue
            solution = solve(cells, width)
            self.assertEqual(solution.count, len(brute_force(cells, width)), cells)
            checked += 1
        self.assertGreater(checked, 50)

    def test_solver_gives_up_on_a_search_that_is_too_long(self):
        game = make_game(".o.", ">\\.")
        with self.assertRaises(SearchLimit):
            solve(game.cells, game.width, most=2)


class TestRules(unittest.TestCase):
    def test_click_turns_a_mirror_and_counts(self):
        game = make_game(".o.", ">\\.", fewest=1)
        self.assertFalse(game.won)
        result = game.click(4)
        self.assertEqual((result.before, result.after, result.cleared), ("\\", "/", True))
        self.assertEqual(game.clicks, 1)
        self.assertIsNone(game.click(4), "nothing turns after the level is cleared")

    def test_undo_takes_a_click_back_but_it_still_counts(self):
        game = make_game(".o.", ">/.", ".o.")
        game.click(4)
        game.undo()
        self.assertEqual((game.cells[4], game.clicks), ("/", 1))

    def test_click_on_a_piece_that_does_not_turn_does_nothing(self):
        game = make_game(".o.", ">/.", ".#.")
        for index in (0, 1, 3, 7):
            self.assertIsNone(game.click(index))
        self.assertEqual(game.clicks, 0)

    def test_hint_names_a_mirror_that_is_turned_wrong_and_costs_a_star(self):
        game = make_game(".o.", ">\\.", fewest=1)
        self.assertEqual(game.stars, 3)
        self.assertEqual(game.hint(), 4)
        self.assertEqual(game.stars, 2)
        game.hint()
        self.assertEqual(game.stars, 2, "asking again about the same position is free")
        game.click(4)
        self.assertIsNone(game.hint())

    def test_stars_by_clicks(self):
        game = make_game(".o.", ">\\.", fewest=10)
        self.assertEqual(STAR_LIMITS, (1.2, 1.6))
        self.assertEqual(game.limits, [12, 16])
        game.clicks = 12
        self.assertEqual(game.stars, 3)
        game.clicks = 13
        self.assertEqual(game.stars, 2)
        game.clicks = 17
        self.assertEqual(game.stars, 1)
        game.hinted = {1, 2, 3}
        self.assertEqual(game.stars, 1, "the last star always stays")

    def test_next_level_after_the_last_is_the_first(self):
        game = Game(levels=[read_level("1 0 .o. >\\."), read_level("1 0 .o. >\\.")])
        game.start(2)
        game.next_level()
        self.assertEqual(game.level, 2)
        game.click(4)
        game.next_level()
        self.assertEqual(game.level, 1)

    def test_rows_are_read_and_written_back(self):
        for text in ("3 17 >r.!/ s\\ox .#o", "2 5 >. .o"):
            self.assertEqual(write_level(read_level(text)), text)
        for wrong in ("1 0 >.. .o", "1 0 >q o", "1 0 s. o"):
            with self.assertRaises(ValueError):
                read_level(wrong)


def make_app(test):
    """Returns a window with the game, or skips the test if there is no screen to open it on."""
    try:
        root = tk.Tk()
    except tk.TclError:
        test.skipTest("no screen")
    root.withdraw()
    test.addCleanup(root.destroy)
    return App(root, None)


def get_first_click(game):
    """Returns a mirror of the level whose turn does not clear it: a cleared board is not resumed."""
    return next(
        index for index, token in enumerate(game.cells)
        if is_turning(token) and not Game(game.level, game.levels).click(index).cleared
    )


def press(app, keysym):
    app.on_key(SimpleNamespace(keysym=keysym, keycode=0))


class TestWindow(unittest.TestCase):
    def test_keypad_enter_goes_to_the_next_level(self):
        app = make_app(self)
        for index, shape in get_solution(app.game.cells, app.game.width).items():
            if app.game.cells[index][-1] != shape:
                app.game.click(index)
        self.assertTrue(app.game.won)
        press(app, "KP_Enter")
        self.assertEqual(app.game.level, 2)

    def test_l_flips_the_letters_and_saves_them(self):
        app = make_app(self)
        before = app.letters
        press(app, "l")
        self.assertEqual((app.letters, app.progress["letters"]), (not before, not before))
        press(app, "l")
        self.assertEqual(app.letters, before)

    def test_space_return_and_keypad_enter_open_the_next_level_but_not_during_a_turn(self):
        for key in ("space", "Return", "KP_Enter"):
            app = make_app(self)
            for index, shape in get_solution(app.game.cells, app.game.width).items():
                if app.game.cells[index][-1] != shape:
                    app.game.click(index)
            app.turns = {0: (time.perf_counter(), "/", 0)}
            press(app, key)
            self.assertEqual(app.game.level, 1)
            app.turns = {}
            press(app, key)
            self.assertEqual(app.game.level, 2)

    def test_anything_but_a_second_e_takes_back_the_question_about_erasing(self):
        app = make_app(self)
        app.progress["stars"] = {"1": 2}
        for answer in (lambda: press(app, "t"), lambda: press(app, "l"), lambda: app.on_click(SimpleNamespace(x=0, y=0))):
            press(app, "e")
            self.assertIn("Press E again", app.message)
            answer()
            press(app, "e")
            self.assertIn("Press E again", app.message, "the second E after another action only asks again")
            self.assertEqual(app.progress["stars"], {"1": 2})
            app.cancel_erase()
        press(app, "e")
        press(app, "e")
        self.assertNotIn("stars", app.progress)

    def test_shift_before_e_keeps_the_question(self):
        app = make_app(self)
        app.progress["stars"] = {"1": 2}
        press(app, "e")
        press(app, "Shift_L")
        self.assertIn("Press E again", app.message)
        press(app, "E")
        self.assertNotIn("stars", app.progress)

    def test_letter_of_a_laser_leaves_its_dot_free(self):
        app = make_app(self)
        app.letters = True
        c = app.canvas
        for width, height in sorted({(level.width, level.height) for level in LEVELS}):
            app.game = make_game(*["." * width] * height)
            app.place_board()
            x, y = app.get_center(0)
            r = app.cell * 0.09
            for arrow in ARROWS:
                c.delete("board")
                app.draw_laser(x, y, arrow + "r")
                text = [item for item in c.find_withtag("board") if c.type(item) == "text"][0]
                x0, y0, x1, y1 = c.bbox(text)
                apart = x1 <= x - r or x0 >= x + r or y1 <= y - r or y0 >= y + r
                self.assertTrue(apart, (width, height, arrow))

    def test_a_beam_that_leaves_the_grid_ends_flat_on_its_edge(self):
        app = make_app(self)
        app.game = make_game(">...", "....")
        app.place_board()
        app.draw_board()
        c = app.canvas
        right = app.grid_left + app.game.width * app.cell
        beams = [item for item in c.find_withtag("board") if c.type(item) == "line"]
        ends = [item for item in beams if abs(c.coords(item)[2] - right) < 0.5]
        self.assertTrue(ends)
        for item in ends:
            self.assertEqual(c.itemcget(item, "capstyle"), "butt")


class TestTurn(unittest.TestCase):
    """The beams stay as they were while a mirror turns, and go to their new places when the turn ends."""

    def make_turning_app(self):
        app = make_app(self)
        app.game = make_game(".o.", ">\\.", "./.", fewest=2)
        app.reset_board()
        app.draw_static()
        app.draw()
        return app

    def get_drawn_trace(self, app, now):
        """Returns the trace that draw_board() gives to draw_beams() for a moment."""
        drawn = []
        app.draw_beams = drawn.append
        app.draw_board(now)
        del app.draw_beams
        return drawn[0]

    def test_beams_and_targets_wait_for_the_end_of_the_turn(self):
        app = self.make_turning_app()
        g = app.game
        old = g.trace
        self.assertFalse(old.lit)
        app.choose(4)
        self.assertTrue(g.trace.lit)
        start = app.turns[4][0]
        self.assertEqual(self.get_drawn_trace(app, start + TURN_TIME / 2), old)
        self.assertEqual(self.get_drawn_trace(app, start + TURN_TIME * 1.01), g.trace)
        self.assertEqual(self.get_drawn_trace(app, start + 10), g.trace)

    def test_a_target_lights_when_the_turn_ends(self):
        app = self.make_turning_app()
        c = app.canvas
        x, y = app.get_center(1)
        app.choose(4)
        start = app.turns[4][0]

        def get_filled():
            return [item for item in c.find_withtag("board") if c.type(item) == "oval" and c.itemcget(item, "fill")
                    not in ("", app.colors["board"]) and abs(sum(c.coords(item)[::2]) / 2 - x) < 1
                    and abs(sum(c.coords(item)[1::2]) / 2 - y) < 1]

        app.draw_board(start + TURN_TIME / 2)
        self.assertFalse(get_filled())
        app.draw_board(start + TURN_TIME * 1.01)
        self.assertTrue(get_filled())

    def test_a_second_click_during_a_turn_works_and_the_beams_follow_both_turns(self):
        app = self.make_turning_app()
        g = app.game
        old = g.trace
        app.choose(7)
        app.choose(4)
        self.assertEqual((g.clicks, g.cells[4], g.cells[7]), (2, "/", "\\"))
        self.assertEqual(sorted(app.turns), [4, 7])
        start = max(turn[0] for turn in app.turns.values())
        self.assertEqual(self.get_drawn_trace(app, start + TURN_TIME / 2), old)
        self.assertEqual(self.get_drawn_trace(app, start + TURN_TIME * 1.01), g.trace)
        app.animate()
        self.assertTrue(g.won)

    def test_a_second_click_on_a_turning_mirror_goes_on_from_where_it_is(self):
        app = self.make_turning_app()
        g = app.game
        old = g.trace
        app.choose(7)
        first = app.turns[7][0]
        now = first + TURN_TIME / 2
        angle = app.get_angle(7, g.cells[7], now)
        app.choose(7)
        start = app.turns[7][0]
        self.assertAlmostEqual(app.get_angle(7, g.cells[7], start), app.get_angle(7, g.cells[7], start))
        self.assertEqual(g.cells[7], "/")
        self.assertEqual(self.get_drawn_trace(app, start + TURN_TIME / 2), old)
        self.assertEqual(self.get_drawn_trace(app, start + TURN_TIME * 1.01), g.trace)
        self.assertAlmostEqual(app.get_angle(7, g.cells[7], start + TURN_TIME * 1.01), -math.pi / 4)
        self.assertGreater(angle, -math.pi / 4)

    def test_a_second_click_does_not_make_the_mirror_snap_back(self):
        app = self.make_turning_app()
        g = app.game
        app.choose(7)
        start = app.turns[7][0]
        app.turns[7] = (start - TURN_TIME / 2, app.turns[7][1], app.turns[7][2])
        mid = app.get_angle(7, g.cells[7], time.perf_counter())
        app.choose(7)
        now = app.turns[7][0]
        self.assertAlmostEqual(app.get_angle(7, g.cells[7], now), mid, delta=0.1)

    def test_the_dark_cell_message_follows_the_beams_that_are_shown(self):
        app = make_app(self)
        app.game = make_game(">/o", ".x.", fewest=1)
        app.reset_board()
        app.draw_static()
        app.draw()
        app.choose(1)
        self.assertTrue(app.game.trace.dark)
        texts = lambda: [app.canvas.itemcget(i, "text") for i in app.canvas.find_withtag("numbers") if app.canvas.type(i) == "text"]
        self.assertNotIn("A beam reaches a dark cell.", texts())
        app.turns = {i: (start - TURN_TIME, before, angle) for i, (start, before, angle) in app.turns.items()}
        app.animate()
        self.assertIn("A beam reaches a dark cell.", texts())

    def test_beams_with_no_turn_are_the_beams_of_the_board(self):
        app = self.make_turning_app()
        self.assertEqual(self.get_drawn_trace(app, 0), app.game.trace)

    def test_undo_during_a_turn_draws_the_board_as_it_is(self):
        app = self.make_turning_app()
        app.choose(7)
        press(app, "u")
        self.assertFalse(app.turns)
        self.assertEqual(self.get_drawn_trace(app, 0), app.game.trace)


class TestTargets(unittest.TestCase):
    def draw_wrong_target(self, app, width, height):
        """Draws a board whose red target is reached by a green beam, and returns the target's middle."""
        rows = [">g" + "." * (width - 3) + "or."] + ["." * width] * (height - 1)
        app.game = make_game(*rows)
        app.place_board()
        app.canvas.delete("board")
        app.draw_board()
        return app.get_center(width - 2)

    def test_cross_on_a_target_of_the_wrong_color_is_big_and_clear_of_the_letter(self):
        app = make_app(self)
        c = app.canvas
        app.letters = True
        sizes = sorted({(level.width, level.height) for level in LEVELS})
        for u in (app.u, 0.6):
            app.u = u
            app.make_layout()
            app.make_fonts()
            for theme in ("dark", "light"):
                app.theme = theme
                app.colors = app.THEMES[theme]
                for letters in (True, False):
                    app.letters = letters
                    for width, height in sizes:
                        label = (u, theme, letters, width, height)
                        x, y = self.draw_wrong_target(app, width, height)
                        size = app.cell
                        crosses = c.find_withtag("cross")
                        self.assertEqual(len(crosses), 2, label)
                        boxes = [c.bbox(item) for item in crosses]
                        left, top = min(box[0] for box in boxes), min(box[1] for box in boxes)
                        right, bottom = max(box[2] for box in boxes), max(box[3] for box in boxes)
                        for item in crosses:
                            # The ends of the lines are a third of a cell apart, and with the thickness it
                            # still reads as a third, not as a half.
                            x0, y0, x1, y1 = c.coords(item)
                            thick = float(c.itemcget(item, "width"))
                            self.assertAlmostEqual(abs(x1 - x0) / size, 1 / 3, delta=0.04, msg=label)
                            self.assertLessEqual((abs(x1 - x0) + thick) / size, 0.45, label)
                            self.assertEqual(c.itemcget(item, "fill"), app.colors["beams"]["g"], label)
                            self.assertGreaterEqual(float(c.itemcget(item, "width")), 0.09 * size - 1e-6, label)
                        # It lies inside the rings of the target, and inside the cell.
                        self.assertGreater(left, x - 0.33 * size, label)
                        self.assertLess(right, x + 0.33 * size, label)
                        self.assertGreater(top, y - 0.33 * size, label)
                        self.assertLess(bottom, y + 0.33 * size, label)
                        # It covers no text: not the letter of the target, nor the one of the laser.
                        texts = [item for item in c.find_withtag("board") if c.type(item) == "text"]
                        self.assertEqual(len(texts), 2 if letters else 0, label)
                        for text in texts:
                            t0, t1, t2, t3 = c.bbox(text)
                            apart = t2 <= left or t0 >= right or t3 <= top or t1 >= bottom
                            self.assertTrue(apart, label)
                        # Nothing but the target and the beam is under it. Tk's boxes already have a pixel
                        # of slack, and find_overlapping counts boxes that only touch, as the letter's does
                        # with Windows fonts: so only an overlap of more than that pixel counts.
                        others = [
                            item for item in c.find_overlapping(left + 1, top + 1, right - 1, bottom - 1)
                            if "board" in c.gettags(item) and c.type(item) in ("text", "polygon")
                        ]
                        self.assertFalse(others, label)

    def test_cross_is_drawn_only_for_a_beam_of_the_wrong_color(self):
        app = make_app(self)
        c = app.canvas
        for row in (">g.or", ">g.og", ">r.or", ">..o."):
            app.game = make_game(row, "." * len(read_level("1 0 " + row).cells))
            app.place_board()
            c.delete("board")
            app.draw_board()
            self.assertEqual(len(c.find_withtag("cross")), 2 if row == ">g.or" else 0, row)

    def test_cross_constants_are_a_third_of_a_cell_and_thick(self):
        self.assertAlmostEqual(2 * CROSS_REACH, 1 / 3, delta=0.04)
        self.assertGreaterEqual(CROSS_WIDTH, 0.09)

    def test_target_is_lit_only_by_a_beam_that_it_takes(self):
        self.assertIsNone(get_lit_color("or", {"g"}))
        self.assertIsNone(get_lit_color("o", set()))
        self.assertEqual(get_lit_color("or", {"g", "r"}), "r")
        self.assertEqual(get_lit_color("o", {"g"}), "g")


class TestProgress(unittest.TestCase):
    def test_a_damaged_board_does_not_fit(self):
        game = Game(1)
        good = json.loads(json.dumps(game.get_board()))
        for change in ({"cells": [""] + list(good["cells"][1:])}, {"clicks": float("inf")}, {"clicks": -50}, {"clicks": True}):
            self.assertFalse(Game(1).resume({**good, **change}), change)
        self.assertTrue(Game(1).resume(good))

    def test_window_starts_with_a_damaged_progress_file(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no screen")
        root.withdraw()
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            path.write_text('{"level": "7", "stars": {"1": "x"}, "theme": 5, "board": 3}', encoding="utf-8")
            self.assertEqual(App(root, path).game.level, 1)

    def test_old_file_with_one_board_is_the_board_of_its_level(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no screen")
        root.withdraw()
        self.addCleanup(root.destroy)
        game = Game()
        game.start(10)
        game.click(get_first_click(game))
        board = json.loads(json.dumps(game.get_board()))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            path.write_text(json.dumps({"level": 10, "board": board}), encoding="utf-8")
            app = App(root, path)
        self.assertEqual((app.game.level, app.game.clicks, app.game.cells), (10, 1, game.cells))

    def test_a_level_keeps_its_board_when_the_player_leaves_it_and_comes_back(self):
        app = make_app(self)
        g = app.game
        app.open_level(10)
        app.choose(get_first_click(g))
        app.animate()
        board = g.get_board()
        app.open_level(2)
        self.assertEqual((g.level, g.clicks), (2, 0))
        app.open_level(10)
        self.assertEqual(g.get_board(), board)
        press(app, "r")
        self.assertEqual((g.clicks, g.cells), (0, g.first))

    def test_level_goes_on_from_a_saved_board(self):
        game = make_game(".o.", ">\\.", "./.", fewest=2)
        game.click(4)
        game.hint()
        game.click(7)
        game.undo()
        board = json.loads(json.dumps(game.get_board()))
        other = make_game(".o.", ">\\.", "./.", fewest=2)
        self.assertTrue(other.resume(board))
        for name in ("cells", "history", "clicks", "hinted"):
            self.assertEqual(getattr(other, name), getattr(game, name), name)

    def test_board_that_does_not_fit_the_level_is_left_out(self):
        game = make_game(".o.", ">\\.")
        board = game.get_board()
        wrong = [
            None, {}, [1], {**board, "start": [">", "."]}, {**board, "cells": board["cells"][:-1]},
            {**board, "cells": [".", "o", ".", ">", "#", "."]}, {**board, "history": [[1, 2]]},
            {**board, "clicks": "many"},
        ]
        for other in wrong:
            self.assertFalse(game.resume(other), other)
        self.assertTrue(game.resume(board))


class TestLevels(unittest.TestCase):
    def test_there_are_100_levels_with_the_first_twist_in_its_place(self):
        self.assertEqual(len(LEVELS), 100)
        self.assertEqual(len(LINES), 100)
        game = Game(levels=LEVELS)
        for level, twist in NEW_TWISTS.items():
            game.start(level)
            self.assertIn(twist, game.get_news(), level)
            self.assertEqual(len(game.get_news()), 1, level)
        for level in range(1, min(NEW_TWISTS)):
            self.assertEqual(game.get_twists(level), set())

    def test_twists_come_one_at_a_time(self):
        game = Game(levels=LEVELS)
        seen = set()
        for level in range(1, 101):
            news = game.get_news() if game.start(level) is None else set()
            self.assertLessEqual(len(news), 1, level)
            seen |= news
            self.assertEqual(game.get_twists(level) - seen, set(), level)
            if level in NEW_TWISTS:
                self.assertEqual(news, {NEW_TWISTS[level]})

    def test_every_level_has_exactly_one_solution(self):
        for number, level in enumerate(LEVELS, 1):
            turning = [index for index, token in enumerate(level.cells) if is_turning(token)]
            self.assertTrue(turning, number)
            self.assertFalse(is_cleared(level.cells, trace_beams(level.cells, level.width)), number)
            solution = solve(level.cells, level.width)
            self.assertEqual(solution.count, 1, number)
            if len(turning) <= 13:
                self.assertEqual(len(brute_force(level.cells, level.width)), 1, number)

    def test_fewest_clicks_are_the_mirrors_turned_wrong(self):
        for number, level in enumerate(LEVELS, 1):
            solution = get_solution(level.cells, level.width)
            wrong = sum(level.cells[index][-1] != shape for index, shape in solution.items())
            self.assertEqual(level.fewest, wrong, number)
            # Turning exactly those mirrors clears the level, and no fewer turns do.
            game = Game(levels=LEVELS)
            game.start(number)
            for index, shape in solution.items():
                if game.cells[index][-1] != shape:
                    game.click(index)
            self.assertTrue(game.won, number)
            self.assertEqual(game.clicks, level.fewest, number)

    def test_difficulty_is_what_the_solver_tries_and_never_falls(self):
        before = 0
        for number, level in enumerate(LEVELS, 1):
            self.assertEqual(level.difficulty, solve(level.cells, level.width).nodes, number)
            self.assertGreaterEqual(level.difficulty, before, number)
            before = level.difficulty
        self.assertGreater(LEVELS[-1].difficulty, 10 * LEVELS[0].difficulty)

    def test_hint_names_a_mirror_that_a_beam_reaches_if_one_is_wrong(self):
        for number in range(1, 101):
            game = Game(levels=LEVELS)
            game.start(number)
            solution = get_solution(game.cells, game.width)
            wrong = {index for index, shape in solution.items() if game.cells[index][-1] != shape}
            hint = game.hint()
            self.assertIn(hint, wrong, number)
            if wrong & game.trace.reached:
                self.assertIn(hint, game.trace.reached, number)

    def test_hint_leads_to_a_cleared_level(self):
        for number in range(1, 101):
            game = Game(levels=LEVELS)
            game.start(number)
            for _ in range(game.fewest):
                game.click(game.hint())
            self.assertTrue(game.won, number)
            self.assertLessEqual(game.clicks, game.fewest)

    def test_levels_fit_the_window(self):
        for number, level in enumerate(LEVELS, 1):
            self.assertLessEqual(level.width, 9, number)
            self.assertLessEqual(level.height, 7, number)
            self.assertGreaterEqual(level.width, 4, number)

    def test_no_board_comes_twice(self):
        boards = [level.cells for level in LEVELS]
        self.assertEqual(len(set(boards)), len(boards))
        # Nor the same board with its mirrors turned another way, which is the same puzzle.
        pieces = [tuple(map(normalize_token, cells)) + (level.width,) for cells, level in zip(boards, LEVELS)]
        self.assertEqual(len(set(pieces)), len(pieces))

    def test_levels_can_be_written_back(self):
        for line in LINES:
            self.assertEqual(write_level(read_level(line)), line)


if __name__ == "__main__":
    unittest.main()
