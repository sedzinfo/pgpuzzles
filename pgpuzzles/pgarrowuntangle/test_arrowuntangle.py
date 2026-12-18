"""Tests of the game rules. Run them with `python -m unittest` in this folder."""

import random
import unittest

from arrowuntangle import LIVES, Arrow, Game, generate_arrows, get_level_settings, get_path_points, mix_color


def make_game(size, arrows):
    """Returns a game with a board of the given size and arrows, given as lists of cells."""
    game = Game()
    game.size = size
    game.arrows = {index: Arrow(cells) for index, cells in enumerate(arrows)}
    game.total = len(game.arrows)
    game.occupied = {cell: index for index, arrow in game.arrows.items() for cell in arrow.cells}
    game.lives = LIVES
    return game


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
        for level in range(1, 16):
            for seed in range(5):
                game = Game(level=level, seed=seed)
                self.assertGreater(game.total, 0)
                while not game.won:
                    free = game.free_arrows()
                    self.assertTrue(free, f"level {level}, seed {seed} is stuck")
                    game.tap(free[0])
                self.assertEqual(game.lives, LIVES)

    def test_arrows_fill_the_board_without_overlapping(self):
        size, max_length = get_level_settings(8)
        arrows = generate_arrows(size, max_length, random.Random(1))
        cells = [cell for arrow in arrows for cell in arrow.cells]
        self.assertEqual(len(cells), len(set(cells)))
        self.assertGreater(len(cells), 0.8 * size * size)
        for arrow in arrows:
            self.assertGreaterEqual(len(arrow.cells), 2)
            self.assertLessEqual(len(arrow.cells), max_length)
            for (x0, y0), (x1, y1) in zip(arrow.cells, arrow.cells[1:]):
                self.assertEqual(abs(x1 - x0) + abs(y1 - y0), 1)

    def test_same_level_gives_the_same_arrows(self):
        first = [arrow.cells for arrow in Game(level=4).arrows.values()]
        game = Game(level=4)
        game.tap(next(iter(game.arrows)))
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


class TestHelpers(unittest.TestCase):
    def test_path_points_keep_the_corners(self):
        path = [(0, 0), (1, 0), (1, 1), (1, 2)]
        self.assertEqual(get_path_points(path, 0.5, 2.5), [(0.5, 0), (1, 0), (1, 1), (1, 1.5)])

    def test_mix_color(self):
        self.assertEqual(mix_color("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(mix_color("#000000", "#ffffff", 1), "#ffffff")


if __name__ == "__main__":
    unittest.main()
