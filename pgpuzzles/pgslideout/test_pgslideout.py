"""Tests of the rules, the solver, the levels and the progress file. Run them with
`python -m unittest pgpuzzles.pgslideout.test_pgslideout` in the top folder of the repository."""

import json
import math
import random
import tempfile
import time
import tkinter as tk
import unittest
from collections import deque
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.pgslideout.pgslideout import (
    LEVELS_FILE, App, STAR_LIMITS, Block, Game, find_range, get_cells, is_valid, read_board, read_level, read_levels,
    solve,
)
from pgpuzzles.window import ERASE_TIP
from pgpuzzles.pgslideout.make_levels import MOST_POSITIONS, MOST_TIMES, get_block_set, write_board

LEVELS = read_levels()
LINES = [line for line in LEVELS_FILE.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]


def make_game(*boards, fewest=10):
    """Returns a game with these boards, written as in levels.txt but without the two numbers."""
    return Game(levels=[read_level(f"{fewest} 1 {board}") for board in boards])


def count_fewest_moves(size, blocks, walls):
    """Returns the fewest moves that bring the key block to the exit, or None. It tries every slide of
    every block, one cell at a time, without the bit tricks of solve()."""
    start = tuple(block.start for block in blocks)
    counts = {start: 0}
    queue = deque([start])
    goal = size - blocks[0].length
    while queue:
        position = queue.popleft()
        if position[0] == goal:
            return counts[position]
        for index in range(len(blocks)):
            low, high = find_range(size, blocks, walls, position, index)
            for place in range(low, high + 1):
                after = position[:index] + (place,) + position[index + 1:]
                if after not in counts:
                    counts[after] = counts[position] + 1
                    queue.append(after)
    return None


class TestRules(unittest.TestCase):
    def test_read_board(self):
        size, blocks, walls = read_board("..a.../KK.b../..a.b./....../#...../......")
        self.assertEqual(size, 6)
        self.assertEqual(blocks[0], Block(True, 2, 1, 0))
        self.assertEqual(blocks[1], Block(False, 2, 2, 0))
        self.assertEqual(blocks[2], Block(False, 2, 3, 1))
        self.assertEqual(walls, ((4, 0),))

    def test_read_board_gives_the_key_block_first(self):
        _, blocks, _ = read_board("aaK.../....../....../....../....../......")
        self.assertEqual(blocks[0], Block(True, 1, 0, 2))

    def test_block_slides_as_far_as_the_free_cells_allow(self):
        game = make_game("KK..../....../....../....../....../......")
        self.assertEqual(game.get_range(0), (0, 4))

    def test_block_stops_at_another_block_and_at_a_wall(self):
        game = make_game("KK.a../....../....../....../....../......")
        self.assertEqual(game.get_range(0), (0, 1))
        game = make_game("KK.#../....../....../....../....../......")
        self.assertEqual(game.get_range(0), (0, 1))

    def test_block_slides_only_along_its_length(self):
        game = make_game("....../KK..../a...../a...../....../......")
        # a is in column 0, rows 2 and 3, and K is above it in row 1: a can go down but not up
        self.assertEqual(game.get_range(1), (2, 4))

    def test_slide_moves_the_block_and_counts_one_move(self):
        game = make_game("KK..../....../....../....../....../......")
        self.assertIsNotNone(game.slide(0, 3))
        self.assertEqual(game.positions, (3,))
        self.assertEqual(game.moves, 1)

    def test_slide_is_refused_through_a_block_or_off_the_board(self):
        game = make_game("KK.a../....../....../....../....../......")
        for place in (2, 3, 4, -1, 0):
            self.assertIsNone(game.slide(0, place), place)
        self.assertEqual(game.moves, 0)

    def test_arrow_keys_in_a_row_are_one_move(self):
        game = make_game("KK..../....../....../....../....../......")
        game.slide(0, 1, same=True)
        game.slide(0, 2, same=True)
        game.slide(0, 3, same=True)
        self.assertEqual(game.moves, 1)
        game.slide(0, 2, same=True)
        self.assertEqual(game.moves, 2)

    def test_a_drag_then_an_arrow_the_same_way_are_two_moves(self):
        game = make_game("KK..../....../....../....../....../......")
        game.slide(0, 1)
        game.slide(0, 2, same=True)
        self.assertEqual(game.moves, 2)

    def test_a_click_between_arrows_starts_a_new_move(self):
        game = make_game("KK..../....../....../....../....../......")
        game.slide(0, 1, same=True)
        game.last = None
        game.slide(0, 2, same=True)
        self.assertEqual(game.moves, 2)

    def test_hint_undo_and_restart_end_a_run_of_arrows(self):
        game = make_game("KK..../....../....../....../....../......")
        game.slide(0, 1, same=True)
        game.hint()
        game.slide(0, 2, same=True)
        self.assertEqual(game.moves, 2)
        game.slide(0, 3, same=True)
        game.undo()
        game.slide(0, 3, same=True)
        self.assertEqual(game.moves, 3)
        game.start()
        game.slide(0, 1, same=True)
        self.assertEqual(game.moves, 1)

    def test_undo_takes_back_a_slide_but_the_move_still_counts(self):
        game = make_game("KK.a../....../....../....../....../......")
        game.slide(0, 1)
        game.undo()
        self.assertEqual(game.positions, (0, 3))
        self.assertEqual(game.moves, 1)

    def test_key_block_at_the_exit_wins(self):
        game = make_game("KK..../....../....../....../....../......")
        self.assertFalse(game.won)
        game.slide(0, 4)
        self.assertTrue(game.won)

    def test_stars(self):
        game = make_game("KK..../....../....../....../....../......", fewest=10)
        self.assertEqual(game.limits, [math.ceil(factor * 10) for factor in STAR_LIMITS])
        self.assertEqual(game.stars, 3)
        game.moves = 13
        self.assertEqual(game.stars, 2)
        game.moves = 17
        self.assertEqual(game.stars, 1)
        game.hinted = {(0,), (1,), (2,)}
        self.assertEqual(game.stars, 1, "the last star always stays")

    def test_hint_costs_a_star_but_asking_again_about_the_same_position_does_not(self):
        game = make_game("KK.a../...a../....../....../....../......", fewest=2)
        game.hint()
        game.hint()
        self.assertEqual(len(game.hinted), 1)
        self.assertEqual(game.stars, 2)

    def test_next_level_after_the_last_is_the_first(self):
        game = make_game("KK..../....../....../....../....../......")
        game.slide(0, 4)
        game.next_level()
        self.assertEqual((game.level, game.moves), (1, 0))

    def test_twists_are_new_only_once(self):
        game = make_game(
            "KK..../....../....../....../....../......", "KK..../#...../....../....../....../......",
            "KK..../#...../....../....../....../......",
        )
        game.start(1)
        self.assertEqual(game.get_news(), set())
        game.start(2)
        self.assertEqual(game.get_news(), {"walls"})
        game.start(3)
        self.assertEqual(game.get_news(), set())


class TestSolver(unittest.TestCase):
    def test_key_block_that_is_free_needs_one_move(self):
        size, blocks, walls = read_board("KK..../....../....../....../....../......")
        self.assertEqual(solve(size, blocks, walls)[0], [(0, 4)])

    def test_solver_moves_a_block_out_of_the_way(self):
        size, blocks, walls = read_board("KK.a../...a../....../....../....../......")
        moves, _ = solve(size, blocks, walls)
        self.assertEqual(len(moves), 2)

    def test_board_without_a_way_out_gives_none(self):
        size, blocks, walls = read_board("KK.#../....../....../....../....../......")
        self.assertIsNone(solve(size, blocks, walls)[0])

    def test_solver_follows_the_rules_when_its_moves_are_played(self):
        for line in LINES[::7]:
            level = read_level(line)
            game = Game(levels=[level])
            moves, _ = solve(level.size, level.blocks, level.walls)
            for index, place in moves:
                self.assertIsNotNone(game.slide(index, place), line)
            self.assertTrue(game.won, line)

    def test_solver_gives_the_fewest_moves_on_random_boards(self):
        rng = random.Random(1)
        checked = 0
        for _ in range(200):
            size = 5
            blocks = [Block(True, 2, 2, rng.randrange(3))]
            used = set(get_cells(blocks[0]))
            for _ in range(rng.randrange(3, 8)):
                block = Block(rng.random() < 0.5, rng.choice((2, 3)), rng.randrange(size), 0)
                block = block._replace(start=rng.randrange(size - block.length + 1))
                if used.isdisjoint(get_cells(block)):
                    blocks.append(block)
                    used.update(get_cells(block))
            moves, _ = solve(size, blocks, ())
            expected = count_fewest_moves(size, blocks, ())
            self.assertEqual(None if moves is None else len(moves), expected, write_board(size, blocks, ()))
            checked += moves is not None
        self.assertGreater(checked, 50)

    def test_range_agrees_with_the_solver_moves(self):
        size, blocks, walls = read_board("..a..b/KK.c.b/..acc./.dd.e./....e./......")
        for index in range(len(blocks)):
            low, high = find_range(size, blocks, walls, tuple(b.start for b in blocks), index)
            self.assertLessEqual(low, blocks[index].start)
            self.assertGreaterEqual(high, blocks[index].start)

    def test_positions_must_be_valid(self):
        size, blocks, walls = read_board("KK.a../....../....../....../....../......")
        self.assertTrue(is_valid(size, blocks, walls, (0, 3)))
        self.assertFalse(is_valid(size, blocks, walls, (2, 3)))
        self.assertFalse(is_valid(size, blocks, walls, (0,)))
        self.assertFalse(is_valid(size, blocks, walls, (0, 9)))
        self.assertFalse(is_valid(size, blocks, walls, (0, 1.5)))


class TestLevels(unittest.TestCase):
    def test_there_are_100_levels(self):
        self.assertEqual(len(LEVELS), 100)

    def test_every_level_is_solvable_in_its_fewest_moves(self):
        for number, (line, level) in enumerate(zip(LINES, LEVELS), 1):
            moves, visited = solve(level.size, level.blocks, level.walls)
            self.assertIsNotNone(moves, number)
            self.assertEqual(len(moves), level.fewest, number)
            self.assertEqual(visited, level.visited, number)
            self.assertLessEqual(visited, MOST_POSITIONS, number)

    def test_fewest_moves_agree_with_a_search_without_shortcuts_on_some_levels(self):
        for level in LEVELS[:30:3]:
            self.assertEqual(count_fewest_moves(level.size, level.blocks, level.walls), level.fewest)

    def test_difficulty_never_falls(self):
        keys = [(level.fewest, level.visited) for level in LEVELS]
        self.assertEqual(keys, sorted(keys))
        self.assertGreater(keys[-1][0], keys[0][0])

    def test_a_set_of_blocks_gives_at_most_two_levels(self):
        counts = {}
        for number, line in enumerate(LINES, 1):
            counts.setdefault(get_block_set(line.split()[2]), []).append(number)
        for numbers in counts.values():
            self.assertLessEqual(len(numbers), MOST_TIMES, numbers)

    def test_block_set_leaves_out_where_the_blocks_start(self):
        self.assertEqual(get_block_set("KK..a./....a./......"), get_block_set(".KK.../....a./....a."))
        self.assertNotEqual(get_block_set("KK..a./....a./......"), get_block_set("KK.a../...a../......"))
        self.assertNotEqual(get_block_set("KK..../......"), get_block_set("KK..../.....#"))

    def test_boards_are_valid_and_written_back_the_same(self):
        for line in LINES:
            level = read_level(line)
            self.assertTrue(is_valid(level.size, level.blocks, level.walls, [block.start for block in level.blocks]))
            self.assertEqual(level.blocks[0].horizontal, True)
            self.assertEqual(level.blocks[0].line, (level.size - 1) // 2)
            self.assertEqual(write_board(level.size, level.blocks, level.walls), line.split()[2])

    def test_levels_start_unsolved(self):
        for level in LEVELS:
            self.assertLess(level.blocks[0].start, level.size - level.blocks[0].length)

    def test_twists_come_in_one_at_a_time(self):
        game = Game(levels=LEVELS)
        news = [game.get_twists(number) for number in range(1, 101)]
        first = {twist: next(i for i, twists in enumerate(news) if twist in twists) for twist in ("walls", "large")}
        self.assertLess(first["walls"], first["large"])
        self.assertEqual(game.get_twists(1), set())

    def test_hint_on_the_hardest_levels_comes_back_in_well_under_a_second(self):
        import time

        for number in (100, 99, 98):
            game = Game(number, LEVELS)
            began = time.perf_counter()
            self.assertIsNotNone(game.hint())
            self.assertLess(time.perf_counter() - began, 1.0, number)


class TestProgress(unittest.TestCase):
    def test_board_resumes_where_it_was_left(self):
        game = Game(1, LEVELS)
        index, place = game.hint()
        game.slide(index, place)
        saved = json.loads(json.dumps(game.get_board()))
        other = Game(1, LEVELS)
        self.assertTrue(other.resume(saved))
        self.assertEqual((other.positions, other.moves, other.history), (game.positions, game.moves, game.history))
        self.assertEqual(other.hinted, game.hinted)

    def test_board_of_another_level_does_not_fit(self):
        game = Game(1, LEVELS)
        saved = Game(2, LEVELS).get_board()
        self.assertFalse(game.resume(saved))
        self.assertFalse(game.resume({"positions": "x"}))
        self.assertFalse(game.resume(None))

    def test_positions_that_overlap_do_not_fit(self):
        game = Game(2, LEVELS)
        saved = game.get_board()
        saved["positions"] = [0] * len(saved["positions"])
        self.assertFalse(game.resume(saved))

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
        app.slide(*app.game.hint())
        app.open_level(2)
        app.open_level(1)
        self.assertEqual(app.game.moves, 1)
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["level"], 1)
        self.assertEqual(list(saved["boards"]), ["1"])
        self.assertNotIn("board", saved)
        other = App(tk.Toplevel(self.root), self.path)
        self.assertEqual((other.game.level, other.game.moves), (1, 1))
        other.on_key(SimpleNamespace(keysym="r", keycode=0))
        self.assertEqual(other.game.moves, 0)

    def test_a_file_with_the_old_single_board_is_still_read(self):
        game = Game(3, LEVELS)
        game.slide(*game.hint())
        self.path.write_text(json.dumps({"level": 3, "board": game.get_board()}), encoding="utf-8")
        app = App(self.root, self.path)
        self.assertEqual((app.game.level, app.game.moves), (3, 1))

    def press(self, app, key):
        app.on_key(SimpleNamespace(keysym=key, keycode=0))

    def test_page_keys_keep_the_board_of_a_level(self):
        app = App(self.root, self.path)
        app.slide(*app.game.hint())
        self.press(app, "next")
        self.assertEqual(app.game.level, 2)
        self.press(app, "prior")
        self.assertEqual((app.game.level, app.game.moves), (1, 1))

    def test_a_cleared_level_starts_fresh_when_visited_again(self):
        app = App(self.root, self.path)
        while not app.game.won:
            app.slide(*app.game.hint())
        self.press(app, "next")
        self.assertEqual(app.game.level, 2)
        self.press(app, "prior")
        self.assertEqual((app.game.level, app.game.moves), (1, 0))

    def test_left_and_right_change_level_only_with_no_block_chosen(self):
        app = App(self.root, self.path)
        self.press(app, "right")
        self.assertEqual(app.game.level, 2)
        self.press(app, "left")
        self.assertEqual(app.game.level, 1)
        app.selected = 0
        self.press(app, "right")
        self.assertEqual(app.game.level, 1)
        self.press(app, "left")
        self.assertEqual(app.game.level, 1)

    def test_space_after_a_win_waits_for_the_exit(self):
        app = App(self.root, self.path)
        while not app.game.won:
            app.slide(*app.game.hint())
        self.press(app, "space")
        self.assertEqual(app.game.level, 1)
        app.exit_start -= 10
        self.press(app, "space")
        self.assertEqual(app.game.level, 2)


class TestErase(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "progress.json"
        self.app = App(self.root, self.path)
        self.app.progress["stars"] = {"1": 3}

    def press(self, key):
        self.app.on_key(SimpleNamespace(keysym=key, keycode=0))

    def test_two_e_in_a_row_erase_the_stars(self):
        self.press("e")
        self.assertEqual(self.app.message, ERASE_TIP)
        self.press("e")
        self.assertNotIn("stars", self.app.progress)

    def test_any_other_key_takes_the_question_back(self):
        for other in ("t", "h", "u", "right", "x"):
            self.press("e")
            self.press(other)
            self.assertNotEqual(self.app.message, ERASE_TIP, other)
            self.assertIn("stars", self.app.progress, other)

    def test_shift_before_e_keeps_the_question(self):
        self.press("e")
        self.press("Shift_L")
        self.press("E")
        self.assertNotIn("stars", self.app.progress)

    def test_a_click_takes_the_question_back(self):
        self.press("e")
        self.app.on_press(SimpleNamespace(x=1, y=1))
        self.press("e")
        self.assertIn("stars", self.app.progress)

    def test_a_click_on_the_switch_takes_the_question_back(self):
        x0, y0, x1, y1 = self.app.switch_box
        self.press("e")
        self.app.on_press(SimpleNamespace(x=(x0 + x1) / 2, y=(y0 + y1) / 2))
        self.root.update()
        self.press("e")
        self.assertIn("stars", self.app.progress)

    def test_a_drag_then_an_arrow_the_same_way_are_two_moves_in_the_window(self):
        app = self.app
        app.game = make_game("KK..../....../....../....../....../......")
        app.reset_board()
        y = app.grid_top + 0.5 * app.cell
        x0, x1 = app.grid_left + 0.5 * app.cell, app.grid_left + 1.5 * app.cell
        app.on_press(SimpleNamespace(x=x0, y=y))
        app.on_drag(SimpleNamespace(x=x1, y=y))
        app.on_release(SimpleNamespace(x=x1, y=y))
        self.assertEqual((app.game.positions, app.game.moves), ((1,), 1))
        self.press("right")
        self.assertEqual((app.game.positions, app.game.moves), ((2,), 2))
        self.press("right")
        self.assertEqual((app.game.positions, app.game.moves), ((3,), 2))

    def test_arrow_click_away_click_again_arrow_are_two_moves(self):
        app = self.app
        app.game = make_game("KK..../....../....../....../....../......")
        app.reset_board()
        x, y = app.grid_left + 0.5 * app.cell, app.grid_top + 0.5 * app.cell
        click = lambda x, y: (app.on_press(SimpleNamespace(x=x, y=y)), app.on_release(SimpleNamespace(x=x, y=y)))
        click(x, y)
        self.press("right")
        click(x, y + 3 * app.cell)
        click(x + app.cell, y)
        self.press("right")
        self.assertEqual(app.game.moves, 2)

    def test_a_click_on_the_switch_keeps_a_run_of_arrow_keys(self):
        # As the T key does: the switch is not part of the board.
        app = self.app
        app.game = make_game("KK..../....../....../....../....../......")
        app.reset_board()
        x, y = app.grid_left + 0.5 * app.cell, app.grid_top + 0.5 * app.cell
        app.on_press(SimpleNamespace(x=x, y=y))
        app.on_release(SimpleNamespace(x=x, y=y))
        self.press("right")
        # The pointer is on the switch.
        app.canvas.gettags = lambda item: ("switch",)
        app.on_press(SimpleNamespace(x=0, y=0))
        app.on_release(SimpleNamespace(x=0, y=0))
        del app.canvas.gettags
        self.press("right")
        self.assertEqual((app.game.positions, app.game.moves), ((2,), 1))


class TestExit(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        self.app = App(self.root)

    def test_the_key_block_is_gone_once_it_has_left(self):
        app = self.app
        app.game = make_game("...KK./....../....../....../....../......")
        app.reset_board()
        app.slide(0, 4)
        # The slide and the way out are over.
        app.glides, app.exit_start = {}, time.perf_counter() - 10
        app.animate()
        canvas, right = app.canvas, app.card_box[2]
        outside = [item for item in canvas.find_withtag("blocks") if canvas.bbox(item)[2] > right]
        self.assertEqual(outside, [])


if __name__ == "__main__":
    unittest.main()
