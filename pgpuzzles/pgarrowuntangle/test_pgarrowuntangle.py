"""Tests of the game rules. Run them with
`python -m unittest pgpuzzles.pgarrowuntangle.test_pgarrowuntangle` in the top folder of the
repository."""

import functools
import random
import statistics
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.pgarrowuntangle.pgarrowuntangle import (
    HARDEST_LEVEL, LIVES, STEP, TOLERANCE, App, Arrow, Game, compute_difficulty, compute_effort, count_turns,
    generate_arrows, get_level_settings, get_path_points,
)
from pgpuzzles.helpers import load_progress

SEEDS = range(5)


def make_game(size, arrows):
    """Returns a game with a board of the given size and arrows, given as lists of cells."""
    game = Game()
    game.size = size
    game.arrows = {index: Arrow(cells) for index, cells in enumerate(arrows)}
    game.total = len(game.arrows)
    game.occupied = {cell: index for index, arrow in game.arrows.items() for cell in arrow.cells}
    game.lives = LIVES
    return game


@functools.lru_cache(maxsize=None)
def get_level(level, seed=0):
    """Returns the board size and the arrows of a level, which is made only once for all tests."""
    game = Game(level=level, seed=seed)
    return game.size, list(game.arrows.values())


def measure_levels(levels):
    """Plays levels and returns what a player meets in them, on average.

    free: the arrows that can leave before a move; distance: the empty cells between a blocked
    head and what blocks it; beside: the arrows right beside a clear way out; turns: of an arrow.
    """
    free, distance, beside, turns = [], [], [], []
    for level in levels:
        for seed in SEEDS:
            size, arrows = get_level(level, seed)
            turns += [count_turns(arrow.cells) for arrow in arrows]
            game = make_game(size, [arrow.cells for arrow in arrows])
            while not game.won:
                indexes = game.free_arrows()
                free.append(len(indexes))
                distance += [game.blocker(index)[0] for index in game.arrows if index not in indexes]
                for index in indexes:
                    arrow = game.arrows[index]
                    effort, _ = compute_effort(arrow, game.occupied, size)
                    beside.append(effort - 1 - count_turns(arrow.cells) - len(game.ray(index)))
                game.tap(indexes[0])
    return SimpleNamespace(
        free=statistics.mean(free), distance=statistics.mean(distance),
        beside=statistics.mean(beside), turns=statistics.mean(turns),
    )


class TestGame(unittest.TestCase):
    def test_arrow_points_the_way_of_its_last_step(self):
        self.assertEqual(Arrow([(0, 0), (1, 0), (1, 1)]).direction, (0, 1))

    def test_free_arrow_leaves_the_board(self):
        game = make_game(4, [[(0, 0), (1, 0)]])
        result = game.tap(0)
        self.assertTrue(result.free)
        self.assertEqual(result.ray, [(2, 0), (3, 0)])
        self.assertTrue(game.won)
        self.assertEqual(game.occupied, {})

    def test_blocked_arrow_stays_and_costs_a_life(self):
        game = make_game(4, [[(0, 0), (1, 0)], [(3, 1), (3, 0)]])
        result = game.tap(0)
        self.assertFalse(result.free)
        self.assertEqual(result.distance, 1)
        self.assertEqual(result.blocker, 1)
        self.assertIn(0, game.arrows)
        self.assertEqual(game.lives, LIVES - 1)

    def test_arrow_is_free_once_the_one_in_its_way_has_gone(self):
        game = make_game(4, [[(0, 0), (1, 0)], [(3, 1), (3, 0)]])
        self.assertEqual(game.free_arrows(), [1])
        game.tap(1)
        self.assertEqual(game.free_arrows(), [0])

    def test_game_ends_when_the_lives_run_out(self):
        game = make_game(4, [[(0, 0), (1, 0)], [(3, 1), (3, 0)]])
        for _ in range(LIVES):
            game.tap(0)
        self.assertTrue(game.over)
        self.assertIsNone(game.tap(1))

    def test_every_level_can_be_solved(self):
        for level in range(1, HARDEST_LEVEL + 3):
            for seed in SEEDS:
                size, arrows = get_level(level, seed)
                game = make_game(size, [arrow.cells for arrow in arrows])
                self.assertGreater(game.total, 0)
                while not game.won:
                    free = game.free_arrows()
                    self.assertTrue(free, f"level {level}, seed {seed} is stuck")
                    game.tap(free[0])
                self.assertEqual(game.lives, LIVES)

    def test_arrows_fill_the_board_without_overlapping(self):
        size, _ = get_level_settings(8)
        for tightness in (0, 0.5, 1):
            arrows = generate_arrows(size, tightness, random.Random(1))
            cells = [cell for arrow in arrows for cell in arrow.cells]
            self.assertEqual(len(cells), len(set(cells)))
            self.assertGreater(len(cells), 0.6 * size * size)
            self.assertTrue(all(0 <= x < size and 0 <= y < size for x, y in cells))
            for arrow in arrows:
                self.assertGreaterEqual(len(arrow.cells), 3)
                self.assertLessEqual(len(arrow.cells), size)
                for (x0, y0), (x1, y1) in zip(arrow.cells, arrow.cells[1:]):
                    self.assertEqual(abs(x1 - x0) + abs(y1 - y0), 1)

    def test_same_level_gives_the_same_arrows(self):
        first = [arrow.cells for arrow in Game(level=4).arrows.values()]
        game = Game(level=4)
        game.tap(game.free_arrows()[0])
        game.start()
        self.assertEqual([arrow.cells for arrow in game.arrows.values()], first)

    def test_next_level_only_after_clearing(self):
        game = Game(level=1)
        game.next_level()
        self.assertEqual(game.level, 1)
        while not game.won:
            game.tap(game.hint())
        game.next_level()
        self.assertEqual(game.level, 2)
        self.assertEqual(game.size, get_level_settings(2)[0])


class TestDifficulty(unittest.TestCase):
    def test_effort_counts_the_way_the_arrows_beside_it_and_the_turns(self):
        arrow = Arrow([(0, 0), (1, 0)])
        own = set(arrow.cells)
        # 1 for the head and 2 for the cells up to the edge.
        self.assertEqual(compute_effort(arrow, own, 4), (3, True))
        # An arrow right beside these two cells adds 2.
        self.assertEqual(compute_effort(arrow, own | {(2, 1), (3, 1)}, 4), (5, True))
        # An arrow on the second cell stops it there.
        self.assertEqual(compute_effort(arrow, own | {(3, 0)}, 4), (2, False))
        # A turn adds 1.
        bent = Arrow([(0, 1), (0, 0), (1, 0)])
        self.assertEqual(compute_effort(bent, set(bent.cells), 4), (4, True))

    def test_difficulty_is_the_effort_before_a_move(self):
        # The first arrow is blocked by the second (1), which can leave (4). Then the first can (4).
        arrows = [Arrow([(0, 0), (1, 0)]), Arrow([(2, 0), (2, 1)])]
        self.assertEqual(compute_difficulty(arrows, 5), (1 + 4 + 4) / 2)

    def test_each_level_is_harder_than_the_one_before(self):
        for seed in SEEDS:
            before = 0
            for level in range(1, HARDEST_LEVEL + 1):
                size, arrows = get_level(level, seed)
                difficulty = compute_difficulty(arrows, size)
                self.assertGreater(difficulty, before, f"level {level}, seed {seed}")
                before = difficulty

    def test_later_levels_stay_as_hard_as_the_hardest(self):
        for level in range(HARDEST_LEVEL, HARDEST_LEVEL + 3):
            size, arrows = get_level(level)
            difficulty = compute_difficulty(arrows, size)
            self.assertAlmostEqual(difficulty, STEP * HARDEST_LEVEL, delta=TOLERANCE)

    def test_hard_levels_are_harder_in_every_way(self):
        # All of these have the largest board, so that only the arrows differ.
        easy, hard = measure_levels(range(10, 13)), measure_levels(range(18, 21))
        self.assertLess(hard.free, easy.free)
        self.assertGreater(hard.distance, easy.distance)
        self.assertGreater(hard.beside, easy.beside)
        self.assertGreater(hard.turns, easy.turns)

    def test_heads_on_a_tight_board_have_room_in_front(self):
        arrows = generate_arrows(14, 1, random.Random(1))
        game = make_game(14, [arrow.cells for arrow in arrows])
        for index in game.arrows:
            self.assertGreaterEqual(len(game.ray(index)), 2)
            self.assertNotIn(game.ray(index)[0], game.occupied)


class TestHelpers(unittest.TestCase):
    def test_path_points_keep_the_corners(self):
        path = [(0, 0), (1, 0), (1, 1), (1, 2)]
        self.assertEqual(get_path_points(path, 0.5, 2.5), [(0.5, 0), (1, 0), (1, 1), (1, 1.5)])


class TestWindow(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "progress.json"
        self.path.write_text('{"theme": "light"}', encoding="utf-8")
        self.app = App(self.root, self.path)
        self.root.update()

    def clear_level(self):
        """Taps the arrows of the level in an order in which they all leave, and lets the animations end."""
        game = self.app.game
        while not game.won:
            self.app.tap(game.hint())
            self.app.animations.clear()
        self.app.draw()

    def click_switch(self):
        x0, y0, x1, y1 = self.app.switch_box
        x, y = round((x0 + x1) / 2), round((y0 + y1) / 2)
        canvas = self.app.canvas
        canvas.event_generate("<Motion>", x=x, y=y)
        canvas.event_generate("<ButtonPress-1>", x=x, y=y)
        canvas.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.root.update()

    def test_click_on_the_switch_only_changes_the_theme(self):
        self.app.game.lives = 0
        self.click_switch()
        self.assertEqual(self.app.theme, "dark")
        self.assertEqual(self.app.game.lives, 0)
        self.click_switch()
        self.assertEqual(self.app.theme, "light")
        self.assertEqual(self.app.game.lives, 0)

    def test_level_and_theme_are_kept_and_read_again(self):
        self.assertEqual(self.app.game.level, 1)
        self.clear_level()
        self.app.next_level()
        self.click_switch()
        self.assertEqual(load_progress(self.path), {"level": 2, "theme": "dark"})
        other = App(tk.Toplevel(self.root), self.path)
        self.assertEqual((other.game.level, other.theme), (2, "dark"))

    def test_restart_and_a_lost_level_keep_the_level_reached(self):
        self.clear_level()
        self.app.next_level()
        self.app.restart()
        self.assertEqual(load_progress(self.path)["level"], 2)

    def test_start_at_the_saved_level_gives_the_level_as_the_game_makes_it(self):
        game = Game()
        for _ in range(2):
            while not game.won:
                game.tap(game.hint())
            game.next_level()
        self.path.write_text('{"level": 3}', encoding="utf-8")
        app = App(tk.Toplevel(self.root), self.path)
        self.assertEqual(app.game.level, 3)
        self.assertEqual(app.game.size, game.size)
        self.assertEqual(app.game.lives, LIVES)
        self.assertEqual(
            {index: arrow.cells for index, arrow in app.game.arrows.items()},
            {index: arrow.cells for index, arrow in game.arrows.items()},
        )

    def test_a_damaged_file_starts_at_level_1(self):
        for text in ("", "[1]", "{", '{"level": 0}', '{"level": -4}', '{"level": 2.5}', '{"level": "3"}',
                     '{"level": true}', '{"level": null, "theme": 5}'):
            self.path.write_text(text, encoding="utf-8")
            app = App(tk.Toplevel(self.root), self.path)
            self.assertEqual(app.game.level, 1, text)
            self.assertIn(app.theme, ("dark", "light"), text)

    def test_nothing_is_saved_without_a_file(self):
        app = App(tk.Toplevel(self.root))
        app.toggle_theme()
        self.assertEqual(app.progress, {"theme": app.theme})


if __name__ == "__main__":
    unittest.main()
