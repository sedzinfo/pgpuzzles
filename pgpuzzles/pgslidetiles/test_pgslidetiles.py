"""Tests of the rules, the solver, the hints and the levels. Run them with
`python -m unittest pgpuzzles.pgslidetiles.test_pgslidetiles` in the top folder of the
repository."""

import json
import random
import tempfile
import time
import unittest
from collections import deque
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.pgslidetiles.pgslidetiles import (
    LEVELS_FILE, Game, Level, count_line_conflicts, estimate_moves, find_route, follow_way, get_goal,
    get_neighbors, is_solvable, read_level, read_levels, solve, swap_gap,
)
from pgpuzzles.pgslidetiles.make_levels import LEVELS, SMALL_LEVELS, get_aim, make_small_boards, scramble

LEVEL_LIST = read_levels()


def make_game(tiles, fewest=10, way=None):
    """Returns a game of one level. The tiles are written as in levels.txt."""
    start = tuple(int(tile, 16) for tile in tiles)
    return Game(levels=[Level(start, fewest, tuple(way or solve(start)))])


def count_fewest_moves(tiles):
    """Returns the fewest tiles to slide to put the tiles in order. It tries everything, without shortcuts."""
    size = int(len(tiles) ** 0.5)
    counts = {tiles: 0}
    queue = deque([tiles])
    while queue:
        position = queue.popleft()
        if position == get_goal(size):
            return counts[position]
        for cell in get_neighbors(size)[position.index(0)]:
            after = swap_gap(position, position[cell])
            if after not in counts:
                counts[after] = counts[position] + 1
                queue.append(after)
    return None


class TestRules(unittest.TestCase):
    def test_slide_moves_the_tiles_between_the_tile_and_the_gap(self):
        game = make_game("123456780")
        game.start()
        game.tiles = (1, 2, 3, 4, 5, 6, 0, 7, 8)
        slides = game.slide(8)
        self.assertEqual([slide.tile for slide in slides], [7, 8])
        self.assertEqual(game.tiles, (1, 2, 3, 4, 5, 6, 7, 8, 0))

    def test_slide_in_a_column(self):
        game = make_game("123456780")
        game.tiles = (0, 2, 3, 1, 5, 6, 4, 7, 8)
        slides = game.slide(6)
        self.assertEqual([(slide.tile, slide.start, slide.end) for slide in slides], [(1, 3, 0), (4, 6, 3)])
        self.assertEqual(game.tiles, (1, 2, 3, 4, 5, 6, 0, 7, 8))

    def test_each_tile_slid_counts_as_a_move(self):
        game = make_game("123456780")
        game.tiles = (1, 2, 3, 4, 0, 5, 6, 7, 8)
        game.slide(3)
        self.assertEqual(game.moves, 1)
        game.slide(5)
        self.assertEqual(game.moves, 3)

    def test_tiles_off_the_gaps_row_and_column_and_the_gap_itself_do_not_slide(self):
        game = make_game("123456780")
        game.tiles = (1, 2, 3, 4, 0, 5, 6, 7, 8)
        for cell in (0, 2, 6, 8, 4):
            self.assertIsNone(game.slide(cell), cell)
        self.assertEqual((game.tiles, game.moves), ((1, 2, 3, 4, 0, 5, 6, 7, 8), 0))

    def test_push_slides_the_tile_that_moves_in_the_direction(self):
        game = make_game("123456780")
        game.tiles = (1, 2, 3, 4, 0, 5, 6, 7, 8)
        game.push(0, -1)
        self.assertEqual(game.tiles, (1, 2, 3, 4, 5, 0, 6, 7, 8))
        game.tiles = (1, 2, 3, 4, 0, 5, 6, 7, 8)
        game.push(0, 1)
        self.assertEqual(game.tiles, (1, 2, 3, 0, 4, 5, 6, 7, 8))
        game.tiles = (1, 2, 3, 4, 0, 5, 6, 7, 8)
        game.push(1, 0)
        self.assertEqual(game.tiles, (1, 0, 3, 4, 2, 5, 6, 7, 8))

    def test_push_with_no_tile_on_that_side_does_nothing(self):
        game = make_game("123456780")
        # The gap is in the last cell: no tile can move left or up.
        self.assertIsNone(game.push(0, -1))
        self.assertIsNone(game.push(-1, 0))
        self.assertEqual(game.moves, 0)

    def test_undo_takes_back_a_click_but_the_moves_stay(self):
        game = make_game("123456780")
        game.tiles = (1, 2, 3, 4, 0, 5, 6, 7, 8)
        game.slide(3)
        game.undo()
        self.assertEqual(game.tiles, (1, 2, 3, 4, 0, 5, 6, 7, 8))
        self.assertEqual(game.moves, 1)

    def test_level_is_won_when_the_tiles_are_in_order(self):
        game = make_game("123456708")
        self.assertFalse(game.won)
        game.slide(8)
        self.assertTrue(game.won)

    def test_stars_go_out_with_moves_and_hints(self):
        game = make_game("123456780", fewest=10)
        self.assertEqual((game.limits, game.stars), ([12, 16], 3))
        game.moves = 13
        self.assertEqual(game.stars, 2)
        game.moves = 17
        self.assertEqual(game.stars, 1)
        game.hinted = {(1,), (2,)}
        self.assertEqual(game.stars, 1)

    def test_a_hint_costs_a_star_and_the_same_position_twice_costs_one(self):
        game = make_game("123456708")
        game.hint()
        game.hint()
        self.assertEqual(game.stars, 2)

    def test_next_level_starts_when_this_one_is_cleared(self):
        game = Game(levels=[Level((1, 2, 3, 0), 0, ()), Level((1, 2, 0, 3), 1, (3,))])
        game.next_level()
        self.assertEqual(game.level, 2)
        game.next_level()
        self.assertEqual(game.level, 2)
        game.slide(3)
        game.next_level()
        self.assertEqual(game.level, 1)


class TestSolvable(unittest.TestCase):
    def test_parity_rule_on_a_board_of_2x2(self):
        solvable = {p for p in permutations(range(4)) if is_solvable(p)}
        reached = {p for p in permutations(range(4)) if count_fewest_moves(p) is not None}
        self.assertEqual(solvable, reached)
        self.assertEqual(len(solvable), 12)

    def test_parity_rule_on_boards_of_3x3_and_4x4(self):
        rng = random.Random(1)
        for size in (3, 4):
            for _ in range(200):
                tiles = scramble(size, rng.randint(1, 60), rng)
                self.assertTrue(is_solvable(tiles), tiles)
                # Swapping two tiles makes a position that can't be solved.
                swapped = list(tiles)
                a, b = rng.sample([i for i, tile in enumerate(tiles) if tile], 2)
                swapped[a], swapped[b] = swapped[b], swapped[a]
                self.assertFalse(is_solvable(tuple(swapped)), swapped)

    def test_the_goal_and_the_known_unsolvable_position_of_the_15_puzzle(self):
        self.assertTrue(is_solvable(get_goal(4)))
        self.assertFalse(is_solvable((1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 14, 0)))


class TestSolver(unittest.TestCase):
    def test_solver_finds_the_fewest_moves_of_every_position_of_2x2(self):
        for tiles in permutations(range(4)):
            if is_solvable(tiles):
                self.assertEqual(len(solve(tiles)), count_fewest_moves(tiles), tiles)

    def test_solver_agrees_with_breadth_first_search_on_3x3(self):
        fewest, _ = make_small_boards()
        rng = random.Random(2)
        for tiles in rng.sample(sorted(fewest), 150):
            way = solve(tiles)
            self.assertEqual(len(way), fewest[tiles], tiles)
            self.assertEqual(follow_way(tiles, way)[-1], get_goal(3))

    def test_solver_agrees_with_breadth_first_search_on_the_hardest_positions_of_3x3(self):
        fewest, _ = make_small_boards()
        self.assertEqual(max(fewest.values()), 31)
        for tiles in [tiles for tiles, count in fewest.items() if count == 31][:3]:
            self.assertEqual(len(solve(tiles)), 31)

    def test_solver_on_4x4_ends_in_order_and_never_beats_the_estimate(self):
        rng = random.Random(3)
        for _ in range(5):
            tiles = scramble(4, 30, rng)
            way = solve(tiles)
            self.assertEqual(follow_way(tiles, way)[-1], get_goal(4))
            self.assertLessEqual(estimate_moves(tiles), len(way))

    def test_conflicts_in_a_line(self):
        # 2 and 1 belong in this row in the other order: one of them must leave and come back.
        self.assertEqual(count_line_conflicts((2, 1, 3), 0, True), 2)
        self.assertEqual(count_line_conflicts((1, 2, 3), 0, True), 0)
        self.assertEqual(count_line_conflicts((3, 2, 1), 0, True), 4)
        # Tiles that belong in another row don't conflict.
        self.assertEqual(count_line_conflicts((6, 5, 4), 0, True), 0)
        self.assertEqual(count_line_conflicts((4, 1, 7), 0, False), 2)


class TestHint(unittest.TestCase):
    def test_hint_follows_the_level_while_the_player_is_on_it(self):
        game = Game(level=len(LEVEL_LIST), levels=LEVEL_LIST)
        solution = LEVEL_LIST[-1].solution
        for tile in solution[:5]:
            self.assertEqual(game.hint(), tile)
            game.slide(game.tiles.index(tile))

    def test_hint_leads_to_the_end(self):
        rng = random.Random(4)
        for number in (1, 20, 60, 100):
            game = Game(level=number, levels=LEVEL_LIST)
            # Wander off the way first: slide a few tiles at random.
            for _ in range(5):
                game.slide(game.tiles.index(rng.choice(get_tiles_beside_gap(game.tiles))))
            for _ in range(400):
                if game.won:
                    break
                tile = game.hint()
                game.slide(game.tiles.index(tile))
            self.assertTrue(game.won, number)

    def test_hint_on_the_hardest_level_is_fast_from_everywhere(self):
        rng = random.Random(5)
        game = Game(level=len(LEVEL_LIST), levels=LEVEL_LIST)
        slowest = 0
        # From the start, a few moves off the way, far off it, and from positions made at random.
        for length in (0, 1, 2, 4, 8, 16, 30, 60, 120, 200, 400):
            for _ in range(2):
                tiles = game.levels[-1].tiles
                for _ in range(length):
                    tiles = swap_gap(tiles, tiles[rng.choice(get_neighbors(4)[tiles.index(0)])])
                tile, took = time_hint(game, tiles)
                slowest = max(slowest, took)
                self.assertIn(tile, get_tiles_beside_gap(tiles))
        for _ in range(5):
            slowest = max(slowest, time_hint(game, scramble(4, 300, rng))[1])
        self.assertLess(slowest, 0.8)

    def test_hint_on_3x3_is_exact(self):
        fewest, _ = make_small_boards()
        rng = random.Random(6)
        for _ in range(20):
            tiles = scramble(3, 50, rng)
            game = make_game("".join(f"{tile:x}" for tile in tiles))
            game.route = {}
            tile = game.hint()
            self.assertEqual(fewest[swap_gap(tiles, tile)], fewest[tiles] - 1)

    def test_find_route_ends_in_order(self):
        tiles = scramble(4, 100, random.Random(7))
        route = find_route(tiles, {})
        position = tiles
        while position in route:
            position = swap_gap(position, route[position])
        self.assertEqual(position, get_goal(4))


def time_hint(game, tiles):
    """Returns the hint for a position and how long it took. The machine may be busy with other
    work, so the fastest of three tries counts."""
    route, took = game.route, []
    for _ in range(3):
        game.tiles, game.route = tiles, route
        began = time.perf_counter()
        tile = game.hint()
        took.append(time.perf_counter() - began)
    return tile, min(took)


def get_tiles_beside_gap(tiles):
    """Returns the tiles that can slide into the gap."""
    return [tiles[cell] for cell in get_neighbors(int(len(tiles) ** 0.5))[tiles.index(0)]]


class TestLevels(unittest.TestCase):
    def test_there_are_100_levels_of_3x3_and_then_4x4(self):
        self.assertEqual(len(LEVEL_LIST), LEVELS)
        self.assertEqual([len(level.tiles) for level in LEVEL_LIST], [9] * SMALL_LEVELS + [16] * (LEVELS - SMALL_LEVELS))

    def test_levels_can_be_solved(self):
        for number, level in enumerate(LEVEL_LIST, 1):
            self.assertCountEqual(level.tiles, range(len(level.tiles)), number)
            self.assertTrue(is_solvable(level.tiles), number)

    def test_the_way_of_each_level_clears_it_in_the_fewest_moves(self):
        for number, level in enumerate(LEVEL_LIST, 1):
            self.assertEqual(len(level.solution), level.fewest, number)
            self.assertEqual(follow_way(level.tiles, level.solution)[-1], get_goal(int(len(level.tiles) ** 0.5)), number)

    def test_fewest_moves_are_right(self):
        fewest, _ = make_small_boards()
        for number, level in enumerate(LEVEL_LIST[:SMALL_LEVELS], 1):
            self.assertEqual(fewest[level.tiles], level.fewest, number)
        # The 4x4 levels are checked by the search that made them, so this takes a while.
        for number, level in enumerate(LEVEL_LIST[SMALL_LEVELS:], SMALL_LEVELS + 1):
            self.assertEqual(len(solve(level.tiles)), level.fewest, number)

    def test_each_level_is_at_least_as_hard_as_the_one_before(self):
        counts = [level.fewest for level in LEVEL_LIST]
        self.assertEqual(counts, sorted(counts))
        self.assertGreater(counts[-1], counts[0])
        self.assertEqual(counts, [get_aim(number) for number in range(1, LEVELS + 1)])

    def test_no_two_levels_have_the_same_board(self):
        self.assertEqual(len({level.tiles for level in LEVEL_LIST}), LEVELS)

    def test_level_is_written_as_it_is_read(self):
        self.assertEqual(read_level("2 123456078 78"), Level((1, 2, 3, 4, 5, 6, 0, 7, 8), 2, (7, 8)))
        lines = [line for line in LEVELS_FILE.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]
        for line, level in zip(lines, LEVEL_LIST):
            fewest, tiles, solution = line.split()
            self.assertEqual(level.tiles, tuple(int(tile, 16) for tile in tiles))


class TestProgress(unittest.TestCase):
    def test_level_goes_on_from_a_saved_board(self):
        game = Game(level=45, levels=LEVEL_LIST)
        game.slide(game.tiles.index(game.hint()))
        game.slide(game.tiles.index(game.hint()))
        board = json.loads(json.dumps(game.get_board()))
        other = Game(level=45, levels=LEVEL_LIST)
        self.assertTrue(other.resume(board))
        self.assertEqual((other.tiles, other.moves, other.history, other.hinted), (game.tiles, 2, game.history, game.hinted))

    def test_board_that_does_not_fit_the_level_is_left_out(self):
        game = Game(level=45, levels=LEVEL_LIST)
        board = game.get_board()
        other = Game(level=46, levels=LEVEL_LIST)
        self.assertFalse(other.resume(board))
        self.assertFalse(other.resume(None))
        for change in ({"tiles": [1, 2]}, {"tiles": [0] * 16}, {"moves": "x"}, {"history": [[1]]}):
            self.assertFalse(game.resume({**board, **change}), change)
        # A position that can't be solved is refused.
        swapped = list(board["tiles"])
        swapped[0], swapped[1] = swapped[1], swapped[0]
        self.assertFalse(game.resume({**board, "tiles": swapped}))



class TestEraseQuestion(unittest.TestCase):
    def make_app(self):
        """Returns an App on a window that is never shown, and the places where it saves."""
        import tkinter
        from pgpuzzles.pgslidetiles.pgslidetiles import TIPS, App
        try:
            root = tkinter.Tk()
        except tkinter.TclError:
            self.skipTest("no display")
        root.withdraw()
        self.addCleanup(root.destroy)
        return App(root, None), TIPS

    def test_anything_but_a_second_e_cancels_the_question(self):
        app, tips = self.make_app()
        press = lambda key: app.on_key(SimpleNamespace(keysym=key, keycode=0))
        for other in (lambda: press("t"), lambda: press("h"), lambda: press("left"), lambda: app.on_click(SimpleNamespace(x=0, y=0))):
            app.progress["stars"] = {"1": 3}
            press("e")
            self.assertEqual(app.message, tips["erase"])
            other()
            self.assertNotEqual(app.message, tips["erase"])
            # The next E starts a new question: it doesn't erase.
            press("e")
            self.assertEqual(app.message, tips["erase"])
            self.assertEqual(app.progress["stars"], {"1": 3})
            press("x")
        press("e")
        press("e")
        self.assertNotIn("stars", app.progress)

    def test_shift_before_e_keeps_the_question(self):
        app, tips = self.make_app()
        press = lambda key: app.on_key(SimpleNamespace(keysym=key, keycode=0))
        app.progress["stars"] = {"1": 3}
        press("e")
        press("Shift_L")
        self.assertEqual(app.message, tips["erase"])
        press("E")
        self.assertNotIn("stars", app.progress)


class TestSavedBoards(unittest.TestCase):
    def make_app(self, saved):
        """Returns an App that reads a progress file with what saved says, and the file."""
        import tkinter
        from pgpuzzles.pgslidetiles.pgslidetiles import App
        try:
            root = tkinter.Tk()
        except tkinter.TclError:
            self.skipTest("no display")
        root.withdraw()
        self.addCleanup(root.destroy)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "progress.json"
        path.write_text(json.dumps(saved), encoding="utf-8")
        return App(root, path), path

    def test_a_level_keeps_its_board_when_the_player_leaves_it_and_comes_back(self):
        app, path = self.make_app({"level": 45})
        start = app.game.tiles
        app.on_key(SimpleNamespace(keysym="h", keycode=0))
        app.show_slides(app.game.slide(app.game.tiles.index(app.game.hint())))
        moved = app.game.tiles
        self.assertNotEqual(moved, start)
        app.on_key(SimpleNamespace(keysym="Next", keycode=0))
        self.assertEqual((app.game.level, app.game.tiles), (46, app.game.levels[45].tiles))
        app.on_key(SimpleNamespace(keysym="Prior", keycode=0))
        self.assertEqual((app.game.level, app.game.tiles, app.game.moves), (45, moved, 1))
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["boards"]["45"]["tiles"], list(moved))
        # R starts the level again at once and drops its board.
        app.on_key(SimpleNamespace(keysym="r", keycode=0))
        self.assertEqual((app.game.tiles, app.game.moves), (start, 0))
        self.assertNotIn("45", json.loads(path.read_text(encoding="utf-8"))["boards"])

    def test_an_old_file_with_one_board_is_read_as_the_board_of_its_level(self):
        game = Game(level=3, levels=LEVEL_LIST)
        game.slide(game.tiles.index(game.hint()))
        app, _ = self.make_app({"level": 3, "board": game.get_board()})
        self.assertEqual((app.game.level, app.game.tiles, app.game.moves), (3, game.tiles, 1))
        self.assertNotIn("board", app.progress)


if __name__ == "__main__":
    unittest.main()
