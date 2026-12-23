"""Tests of the rules, the solver and the levels. Run them with
`python -m unittest pgpuzzles.pgbridges.test_pgbridges` in the top folder of the repository."""

import json
import random
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.pgbridges.pgbridges import (
    ALL, DIRECTIONS, HIGH, LEVELS_FILE, LOW, MOST_COLUMNS, MOST_ROWS, STAR_LIMITS, Game, count_bridges,
    App, TIPS, find_hint, find_solutions, is_connected, is_valid, make_net, propagate, rate_level,
    read_level, read_levels, reduce_by_logic,
)
from pgpuzzles.pgbridges.make_levels import (
    FEWEST_MOVES, FIRST_SIZE, HEADER, LAST_SIZE, LEVELS, get_aim, get_moves, get_size, grow_bridges, make_candidate, make_board,
    repair_board,
)

LEVELS_LIST = read_levels()
LINES = [line for line in LEVELS_FILE.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]

# A ring of four islands: a bridge between each two neighbors. Also possible by numbers alone are two
# double bridges, but then the islands would fall into two groups.
RING = "2.2/.../2.2"
# Two solutions: a double bridge across the top and a single one across the bottom, or the other way.
TWO = "3.3/.../3.3"
# A bridge across and a bridge down would meet in the middle.
CROSS = ".1./1.1/.1."


def make_game(*keys, fewest=10):
    """Returns a game with these levels, written as the boards of levels.txt but without the two numbers."""
    return Game(levels=[read_level(f"{fewest} 0 {key}") for key in keys])


def get_net(key):
    return make_net(read_level(f"1 0 {key}").islands)


def get_link(game, a, b):
    """Returns the link between the islands at two cells."""
    cells = [(x, y) for x, y, _ in game.islands]
    return game.net.ends.index((cells.index(a), cells.index(b)))


class TestRules(unittest.TestCase):
    def test_a_drag_builds_one_bridge_then_two_then_removes_them(self):
        game = make_game(RING)
        self.assertEqual([game.build(0), game.build(0), game.build(0)], [1, 2, 0])

    def test_every_change_is_a_move(self):
        game = make_game(RING)
        game.build(0)
        game.build(0)
        game.erase(0)
        game.build(0)
        self.assertEqual(game.moves, 4)

    def test_erase_takes_one_bridge_off_a_double_bridge(self):
        game = make_game(RING)
        game.build(0)
        game.build(0)
        self.assertTrue(game.erase(0))
        self.assertEqual(game.counts[0], 1)
        self.assertTrue(game.erase(0))
        self.assertEqual((game.counts[0], game.moves), (0, 4))

    def test_erase_needs_a_bridge(self):
        game = make_game(RING)
        self.assertFalse(game.erase(0))
        self.assertEqual(game.moves, 0)

    def test_an_island_gets_no_more_bridges_than_its_number(self):
        game = make_game("1.2.1")
        game.build(0)
        self.assertEqual(game.get_block(0), "full")
        self.assertIsNone(game.build(0))
        self.assertEqual(game.counts[0], 1)
        self.assertTrue(game.is_done(0))
        game.build(1)
        self.assertTrue(game.won)

    def test_a_double_bridge_can_still_be_removed_from_a_full_island(self):
        game = make_game("2.2")
        game.build(0)
        game.build(0)
        self.assertIsNone(game.get_block(0))
        self.assertEqual(game.build(0), 0)

    def test_bridges_cannot_cross(self):
        game = make_game(CROSS)
        across = get_link(game, (0, 1), (2, 1))
        down = get_link(game, (1, 0), (1, 2))
        self.assertEqual(game.build(across), 1)
        self.assertEqual(game.get_block(down), "crossed")
        self.assertIsNone(game.build(down))
        game.erase(across)
        self.assertEqual(game.build(down), 1)

    def test_islands_see_only_the_first_island_in_a_direction(self):
        net = get_net("1.1.1")
        self.assertEqual(len(net.ends), 2)
        self.assertEqual(sorted(net.around[1]), [(-1, 0), (1, 0)])

    def test_won_needs_every_number_and_one_group(self):
        game = make_game(RING)
        game.counts = (2, 0, 0, 2)
        self.assertEqual([count_bridges(game.net, game.counts, i) for i in range(4)], [2, 2, 2, 2])
        self.assertFalse(is_connected(game.net, game.counts))
        self.assertFalse(game.won)
        self.assertTrue(game.apart)
        game.counts = (1, 1, 1, 1)
        self.assertTrue(game.won)
        self.assertFalse(game.apart)

    def test_undo_takes_a_move_back_but_it_still_counts(self):
        game = make_game(RING)
        game.build(0)
        game.undo()
        self.assertEqual(game.counts, (0, 0, 0, 0))
        self.assertEqual(game.moves, 1)

    def test_undo_does_nothing_after_the_win(self):
        game = make_game(RING)
        for link in range(4):
            game.build(link)
        self.assertTrue(game.won)
        game.undo()
        self.assertTrue(game.won)

    def test_start_again_clears_everything(self):
        game = make_game(RING)
        game.build(0)
        game.hint()
        game.start()
        self.assertEqual((game.counts, game.moves, game.hinted, game.history), ((0,) * 4, 0, set(), []))

    def test_next_level_only_after_the_win_and_then_around(self):
        game = make_game(RING, TWO)
        game.next_level()
        self.assertEqual(game.level, 1)
        game.counts = (1, 1, 1, 1)
        game.next_level()
        self.assertEqual(game.level, 2)
        game.counts = (2, 1, 1, 2)
        game.next_level()
        self.assertEqual(game.level, 1)


class TestStars(unittest.TestCase):
    def test_limits_follow_the_fewest_moves(self):
        game = make_game(RING, fewest=10)
        self.assertEqual(game.limits, [12, 16])

    def test_stars_go_out_with_moves_and_hints_but_the_last_stays(self):
        game = make_game(RING, fewest=10)
        self.assertEqual(game.stars, 3)
        game.moves = 13
        self.assertEqual(game.stars, 2)
        game.moves = 17
        self.assertEqual(game.stars, 1)
        game.hinted = {(0, 0, 0, 0), (1, 0, 0, 0), (2, 0, 0, 0)}
        self.assertEqual(game.stars, 1)

    def test_a_hint_costs_a_star_but_asking_again_is_free(self):
        game = make_game(RING)
        game.hint()
        game.hint()
        self.assertEqual(game.stars, 2)
        game.build(0)
        game.hint()
        self.assertEqual(game.stars, 1)

    def test_a_missing_hint_costs_nothing(self):
        game = make_game(RING)
        game.counts = (1, 1, 1, 1)
        self.assertIsNone(game.hint())
        self.assertEqual(game.stars, 3)


class TestSaving(unittest.TestCase):
    def test_a_board_comes_back_where_it_was_left(self):
        game = make_game(RING)
        game.build(0)
        game.build(1)
        game.hint()
        board = json.loads(json.dumps(game.get_board()))
        other = make_game(RING)
        self.assertTrue(other.resume(board))
        self.assertEqual((other.counts, other.history, other.moves, other.hinted), (game.counts, game.history, game.moves, game.hinted))

    def test_a_board_of_another_level_or_nonsense_does_not_fit(self):
        game = make_game(RING, TWO)
        board = game.get_board()
        game.start(2)
        self.assertFalse(game.resume(board))
        game.start(1)
        for bad in (None, {}, {**board, "counts": [3, 0, 0, 0]}, {**board, "counts": [1, 1, 1]}, {**board, "moves": "x"},
                    {**board, "history": [[2, 2, 2, 2]]}, {**board, "counts": "abcd"}):
            self.assertFalse(game.resume(bad), bad)

    def test_is_valid_rejects_too_many_bridges_and_crossings(self):
        net = get_net(CROSS)
        self.assertTrue(is_valid(net, (0, 0)))
        crossing = [link for link in range(2) if net.crossing[link]]
        self.assertEqual(crossing, [0, 1])
        self.assertFalse(is_valid(net, (1, 1)))
        self.assertFalse(is_valid(get_net("1.1"), (2,)))


class TestDamagedFiles(unittest.TestCase):
    def test_a_damaged_board_does_not_fit_and_does_not_crash(self):
        game = make_game(RING)
        board = game.get_board()
        for moves in (float("inf"), float("nan"), 1.5, -1, "3", None, [1]):
            self.assertFalse(game.resume({**board, "moves": moves}), moves)
        for bad in ("text", 5, [1, 2], {**board, "counts": None}, {**board, "history": 3}, {**board, "history": [None]},
                    {**board, "hinted": [[1.5, 0, 0, 0]]}, {**board, "counts": [float("inf")] * 4}):
            self.assertFalse(game.resume(bad), bad)
        self.assertEqual(game.moves, 0)
        self.assertTrue(game.resume({**board, "moves": 4}))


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
        self.app = App(self.root, self.path)

    def press(self, key):
        self.app.on_key(SimpleNamespace(keysym=key, keycode=0))


class TestEraseQuestion(TestWindow):
    """The E key asks first. Any other key or click takes the question back."""

    def setUp(self):
        super().setUp()
        self.app.progress["stars"] = {"1": 3}

    def test_two_e_erase(self):
        self.press("e")
        self.assertEqual(self.app.message, TIPS["erase"])
        self.press("e")
        self.assertNotIn("stars", self.app.progress)

    def test_shift_before_e_keeps_the_question(self):
        self.press("e")
        self.press("Shift_L")
        self.assertEqual(self.app.message, TIPS["erase"])
        self.press("E")
        self.assertNotIn("stars", self.app.progress)

    def test_another_key_takes_the_question_back(self):
        for name in ("t", "h", "u", "left", "r", "x"):
            self.press("e")
            self.press(name)
            self.assertNotEqual(self.app.message, TIPS["erase"], name)
            self.press("e")
            self.assertIn("stars", self.app.progress, name)
            self.press("x")

    def test_a_click_takes_the_question_back(self):
        self.press("e")
        self.app.on_press(SimpleNamespace(x=0, y=0))
        self.press("e")
        self.assertIn("stars", self.app.progress)


class TestApp(TestWindow):
    def drag(self, link):
        """Drags from the first island of a link toward the second one."""
        a, b = self.app.game.net.ends[link]
        x, y = self.app.places[a]
        self.app.on_press(SimpleNamespace(x=x, y=y))
        end = SimpleNamespace(x=x + (self.app.places[b][0] - x) * 0.9, y=y + (self.app.places[b][1] - y) * 0.9)
        self.app.on_drag(end)
        self.app.on_release(end)

    def test_a_move_stays_when_the_player_leaves_the_level_and_comes_back(self):
        self.drag(0)
        counts = self.app.game.counts
        self.assertEqual(sum(counts), 1)
        self.press("right")
        self.assertEqual(self.app.game.level, 2)
        self.press("left")
        self.assertEqual((self.app.game.level, self.app.game.counts), (1, counts))
        self.assertEqual(self.app.game.moves, 1)

    def click_bridge(self, link):
        a, b = self.app.game.net.ends[link]
        (x0, y0), (x1, y1) = self.app.places[a], self.app.places[b]
        click = SimpleNamespace(x=(x0 + x1) / 2, y=(y0 + y1) / 2)
        self.app.on_press(click)
        self.app.on_release(click)

    def open_link_for_a_pair(self, wanted):
        """Opens the first level with a link that the solution gives this many bridges and whose
        islands both have room for two, and returns the link."""
        for number, level in enumerate(LEVELS_LIST, 1):
            game = Game(number, LEVELS_LIST)
            for link, (a, b) in enumerate(game.net.ends):
                if game.get_solution()[link] == wanted and min(game.net.need[a], game.net.need[b]) >= 2:
                    self.app.open_level(number)
                    return link

    def test_the_hint_for_a_pair_with_one_bridge_too_many_takes_off_one(self):
        link = self.open_link_for_a_pair(1)
        g = self.app.game
        g.build(link)
        g.build(link)
        self.press("h")
        self.assertEqual(self.app.hint, (link, -1))
        self.assertEqual(self.app.message, TIPS["remove_one"])
        self.click_bridge(link)
        self.assertEqual(g.counts[link], 1)
        self.press("h")
        self.assertNotEqual(self.app.hint, (link, -1))

    def test_the_hint_for_a_pair_that_is_not_in_the_solution_takes_two_clicks(self):
        link = self.open_link_for_a_pair(0)
        g = self.app.game
        g.build(link)
        self.press("h")
        self.assertEqual(self.app.message, TIPS["remove"])
        g.build(link)
        self.press("h")
        self.assertEqual(self.app.message, TIPS["remove_both"])
        self.click_bridge(link)
        self.assertEqual(g.counts[link], 1)
        self.click_bridge(link)
        self.assertEqual(g.counts[link], 0)

    def test_a_click_on_a_single_bridge_removes_it(self):
        g = self.app.game
        link = next(link for link, count in enumerate(g.get_solution()) if count)
        g.build(link)
        self.click_bridge(link)
        self.assertEqual(g.counts[link], 0)

    def test_no_bridge_is_drawn_under_the_pointer_after_a_click_removes_it(self):
        g = self.app.game
        link = next(link for link, count in enumerate(g.get_solution()) if count)
        g.build(link)
        self.click_bridge(link)
        self.app.hover = None
        self.app.draw_board()
        empty = len(self.app.canvas.find_withtag("board"))
        self.app.hover = (None, link)
        self.app.draw_board()
        self.assertEqual(len(self.app.canvas.find_withtag("board")), empty)

    def test_an_old_file_with_a_board_is_read_as_the_board_of_its_level(self):
        game = Game(3)
        game.build(0)
        path = Path(self.folder.name) / "old.json"
        path.write_text(json.dumps({"level": 3, "board": game.get_board()}), encoding="utf-8")
        app = App(tk.Toplevel(self.root), path)
        self.assertEqual((app.game.level, app.game.counts), (3, game.counts))


class TestSolver(unittest.TestCase):
    def test_the_ring_has_one_solution_because_of_the_one_group_rule(self):
        self.assertEqual(find_solutions(get_net(RING)), [(1, 1, 1, 1)])

    def test_two_solutions_are_found(self):
        self.assertEqual(len(find_solutions(get_net(TWO))), 2)

    def test_no_solution(self):
        # Three islands that need more bridges than the one neighbor can give.
        self.assertEqual(find_solutions(get_net("1.1.1")), [])
        # Two islands that need one bridge each, and two more that do: two groups.
        self.assertEqual(find_solutions(get_net("1.1/.../1.1")), [])

    def test_a_crossing_is_not_a_solution(self):
        self.assertEqual(find_solutions(get_net(CROSS)), [])

    def test_counting_alone_decides_a_four_in_a_corner(self):
        net = get_net("4.2/.../2..")
        dom = [ALL] * len(net.ends)
        self.assertTrue(propagate(net, dom))
        self.assertEqual(dom, [4, 4])

    def test_propagate_finds_a_contradiction(self):
        net = get_net("1.5")
        self.assertFalse(propagate(net, [ALL] * len(net.ends)))

    def test_a_crossing_link_with_a_bridge_for_sure_has_none(self):
        net = get_net(CROSS)
        dom = [4, ALL]
        self.assertFalse(propagate(net, dom))
        dom = [2, ALL]
        propagate(net, dom, [0])
        self.assertEqual(dom[1], 1)

    def test_the_rating_is_zero_when_the_rules_are_enough(self):
        rating = rate_level(get_net("4.2/.../2.."))
        self.assertEqual((rating.solution, rating.deep, rating.guesses), ((2, 2), 0, 0))

    def test_the_rating_finds_the_solution_that_the_search_finds(self):
        for line in LINES[::7]:
            level = read_level(line)
            net = make_net(level.islands)
            self.assertEqual(rate_level(net).solution, find_solutions(net)[0], line)

    def test_a_rating_that_needs_deep_steps(self):
        # The first level with a difficulty above 0.
        line = next(line for line in LINES if float(line.split()[1]) > 0)
        net = make_net(read_level(line).islands)
        rating = rate_level(net)
        self.assertGreater(rating.deep + rating.guesses, 0)

    def test_reduce_by_logic_without_the_deep_steps_is_weaker(self):
        line = next(line for line in LINES if float(line.split()[1]) >= 3)
        net = make_net(read_level(line).islands)
        shallow, deep = [ALL] * len(net.ends), [ALL] * len(net.ends)
        stats = SimpleNamespace(deep=0, guesses=0)
        self.assertTrue(reduce_by_logic(net, shallow, stats, deep=False))
        self.assertTrue(reduce_by_logic(net, deep, stats))
        self.assertEqual(stats.deep > 0, True)
        self.assertTrue(all(HIGH[d] <= HIGH[s] and LOW[d] >= LOW[s] for d, s in zip(deep, shallow)))


class TestHints(unittest.TestCase):
    def test_a_wrong_bridge_is_to_be_removed_first(self):
        game = make_game(RING)
        game.counts = (2, 0, 0, 0)
        self.assertEqual(game.hint(), (0, -1))

    def test_the_hint_adds_a_bridge_of_the_solution(self):
        game = make_game(RING)
        link, change = game.hint()
        self.assertEqual(change, 1)
        self.assertEqual(game.get_solution()[link], 1)

    def test_hints_alone_clear_every_few_levels(self):
        for number in list(range(0, len(LEVELS_LIST), 9)) + [len(LEVELS_LIST) - 1]:
            game = Game(number + 1, LEVELS_LIST)
            for _ in range(game.fewest + 1):
                hint = game.hint()
                if hint is None:
                    break
                link, change = hint
                self.assertEqual(change, 1, number + 1)
                game.build(link)
            self.assertTrue(game.won, number + 1)
            self.assertEqual(game.moves, game.fewest, number + 1)

    def test_hints_repair_a_board_with_mistakes(self):
        game = Game(40, LEVELS_LIST)
        solution = game.get_solution()
        wrong = [link for link, count in enumerate(solution) if not count and not any(
            game.counts[other] for other in game.net.crossing[link])][:3]
        for link in wrong:
            game.build(link)
        for _ in range(200):
            hint = game.hint()
            if hint is None:
                break
            link, change = hint
            if change > 0:
                self.assertIsNone(game.get_block(link))
                game.build(link)
            else:
                game.erase(link)
        self.assertTrue(game.won)

    def test_find_hint_is_none_at_the_solution(self):
        net = get_net(RING)
        self.assertIsNone(find_hint(net, (1, 1, 1, 1), (1, 1, 1, 1), [ALL] * 4))


class TestLevels(unittest.TestCase):
    def test_there_are_100_levels(self):
        self.assertEqual(len(LEVELS_LIST), LEVELS)
        self.assertEqual(len(LINES), LEVELS)

    def test_every_level_has_exactly_one_solution(self):
        for number, level in enumerate(LEVELS_LIST, 1):
            self.assertEqual(len(find_solutions(make_net(level.islands))), 1, number)

    def test_the_numbers_match_the_solution_and_the_fewest_moves_too(self):
        for number, level in enumerate(LEVELS_LIST, 1):
            net = make_net(level.islands)
            (solution,) = find_solutions(net)
            self.assertEqual([count_bridges(net, solution, i) for i in range(len(net.need))], list(net.need), number)
            self.assertEqual(sum(solution), level.fewest, number)
            self.assertTrue(is_connected(net, solution), number)

    def test_the_difficulty_is_the_solvers_and_never_falls(self):
        before = 0
        for number, (line, level) in enumerate(zip(LINES, LEVELS_LIST), 1):
            _, difficulty, _ = line.split()
            rating = rate_level(make_net(level.islands))
            self.assertEqual(float(difficulty), rating.deep + 5 * rating.guesses, number)
            self.assertGreaterEqual(float(difficulty), before, number)
            before = float(difficulty)
        self.assertGreater(before, 10)

    def test_the_boards_grow_and_fit_in_the_window(self):
        widths = [level.width for level in LEVELS_LIST]
        heights = [level.height for level in LEVELS_LIST]
        self.assertEqual((widths[0], heights[0]), FIRST_SIZE)
        self.assertLessEqual(max(widths), MOST_COLUMNS)
        self.assertLessEqual(max(heights), MOST_ROWS)
        self.assertGreaterEqual(widths[-1] * heights[-1], 0.8 * LAST_SIZE[0] * LAST_SIZE[1])
        islands = [len(level.islands) for level in LEVELS_LIST]
        self.assertGreater(sum(islands[-10:]), 2 * sum(islands[:10]))

    def test_the_islands_are_well_made(self):
        keys = set()
        for number, level in enumerate(LEVELS_LIST, 1):
            cells = {(x, y) for x, y, _ in level.islands}
            self.assertEqual(len(cells), len(level.islands), number)
            self.assertTrue(all(1 <= n <= 8 for _, _, n in level.islands), number)
            for x, y in cells:
                self.assertTrue(0 <= x < level.width and 0 <= y < level.height, number)
                self.assertFalse(any((x + dx, y + dy) in cells for dx, dy in DIRECTIONS), (number, x, y))
            self.assertEqual(level.key.count("/") + 1, level.height, number)
            keys.add(level.key)
        self.assertEqual(len(keys), len(LEVELS_LIST))

    def test_the_first_level_is_small_and_every_level_has_a_few_bridges_to_build(self):
        self.assertLessEqual(LEVELS_LIST[0].fewest, 12)
        self.assertTrue(all(level.fewest >= 3 for level in LEVELS_LIST))

    def test_the_stars_can_be_won_with_the_fewest_moves(self):
        game = Game(1, LEVELS_LIST)
        self.assertEqual(game.limits[0] >= game.fewest, True)
        self.assertEqual(len(STAR_LIMITS), 2)


class TestMakeLevels(unittest.TestCase):
    def test_the_size_and_the_aim_grow_with_the_level(self):
        sizes = [get_size(level) for level in range(1, LEVELS + 1)]
        self.assertEqual(sizes[0], FIRST_SIZE)
        self.assertEqual(sizes[-1], LAST_SIZE)
        self.assertTrue(all(a <= b for a, b in zip(sizes, sizes[1:])))
        self.assertEqual(get_aim(1), 0)
        self.assertEqual(get_moves(1), FEWEST_MOVES[0])
        self.assertTrue(all(get_aim(level) <= get_aim(level + 1) for level in range(1, LEVELS)))

    def test_a_grown_board_is_connected_and_has_no_islands_side_by_side(self):
        for seed in range(30):
            rng = random.Random(seed)
            cells, counts = make_board(rng, 10, 9, 14, 0.3, 0.2)
            net = make_net(tuple((x, y, 1) for x, y in cells))
            self.assertTrue(is_connected(net, counts), seed)
            self.assertFalse(any((x + dx, y + dy) in cells for x, y in cells for dx, dy in DIRECTIONS), seed)
            self.assertTrue(is_valid(make_net(tuple((x, y, 8) for x, y in cells)), counts), seed)

    def test_a_repaired_board_has_one_solution(self):
        found = 0
        for seed in range(40):
            rng = random.Random(seed)
            cells, counts = make_board(rng, 9, 9, 12, 0.1, 0.1)
            repaired = repair_board(rng, cells, counts)
            if repaired:
                found += 1
                islands, counts = repaired
                self.assertEqual(find_solutions(make_net(islands), 2), [tuple(counts)])
        self.assertGreater(found, 10)

    def test_the_same_job_makes_the_same_board(self):
        self.assertEqual(make_candidate((50, 3)), make_candidate((50, 3)))
        boards = [make_candidate((50, number)) for number in range(10)]
        self.assertTrue(any(boards))

    def test_the_header_explains_the_format_and_the_file_starts_with_it(self):
        self.assertTrue(LEVELS_FILE.read_text(encoding="utf-8").startswith(HEADER))

    def test_bridges_grow_in_straight_lines(self):
        for (a, b), count in grow_bridges(random.Random(1), 12, 10, 20, 0.3).items():
            self.assertTrue(a[0] == b[0] or a[1] == b[1])
            self.assertIn(count, (1, 2))


if __name__ == "__main__":
    unittest.main()
