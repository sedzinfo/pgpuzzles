"""Tests of the game rules. Run them with
`python -m unittest pgpuzzles.pgblockfall.test_pgblockfall` in the top folder of the repository."""

import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.pgblockfall.pgblockfall import (
    COLS, LOCK_DELAY, MAX_RESETS, ROWS, App, Game, Piece,
)


class TestGame(unittest.TestCase):
    def test_bag_deals_all_seven_shapes(self):
        game = Game(seed=1)
        game.bag = []
        kinds = {game.draw_kind() for _ in range(7)}
        self.assertEqual(len(kinds), 7)

    def test_four_turns_give_the_same_cells(self):
        for kind in "IOTSZJL":
            piece = Piece(kind)
            cells = piece.cells
            for _ in range(4):
                piece.cells = piece.rotated()
            self.assertEqual(sorted(piece.cells), sorted(cells))

    def test_piece_stops_at_the_wall(self):
        game = Game(seed=1)
        for _ in range(COLS):
            game.move(-1, 0)
        left = min(game.piece.x + cx for cx, _ in game.piece.cells)
        self.assertEqual(left, 0)
        self.assertFalse(game.move(-1, 0))

    def test_full_row_is_cleared_and_scored(self):
        game = Game(seed=1)
        game.board[ROWS - 1] = ["O"] * COLS
        game.board[ROWS - 2][0] = "T"
        self.assertEqual(game.clear_lines(), 1)
        self.assertEqual(game.board[ROWS - 1][0], "T")
        self.assertEqual(game.score, 100)
        self.assertEqual(game.lines, 1)

    def test_cleared_rows_are_given_once_for_the_flash(self):
        game = Game(seed=1)
        game.board[ROWS - 1] = ["O"] * COLS
        game.clear_lines()
        rows, board = game.take_last_clear()
        self.assertEqual(rows, [ROWS - 1])
        self.assertEqual(board[ROWS - 1], ["O"] * COLS)
        self.assertIsNone(game.take_last_clear())

    def test_hard_drop_lands_on_the_floor(self):
        game = Game(seed=1)
        kind = game.piece.kind
        game.hard_drop()
        bottom = [cell for cell in game.board[ROWS - 1] if cell is not None]
        self.assertTrue(bottom)
        self.assertEqual(set(bottom), {kind})
        self.assertGreater(game.score, 0)

    def test_hold_works_once_per_piece(self):
        game = Game(seed=1)
        first = game.piece.kind
        game.hold()
        self.assertEqual(game.hold_kind, first)
        second = game.piece.kind
        game.hold()
        self.assertEqual(game.piece.kind, second)

    def test_game_ends_when_the_stack_reaches_the_top(self):
        game = Game(seed=1)
        for _ in range(200):
            if game.over:
                break
            game.hard_drop()
        self.assertTrue(game.over)


def rest_on_floor(seed=1):
    """Returns a game whose piece has fallen to the floor, resting since the time 0."""
    game = Game(seed=seed)
    while game.move(0, 1):
        pass
    return game


class TestLockDelay(unittest.TestCase):
    def test_a_piece_that_cannot_fall_waits_before_it_locks(self):
        game = rest_on_floor()
        piece = game.piece
        self.assertTrue(game.is_resting())
        self.assertFalse(game.update(LOCK_DELAY - 1))
        self.assertIs(game.piece, piece)
        self.assertTrue(game.update(LOCK_DELAY))
        self.assertIsNot(game.piece, piece)

    def test_a_falling_piece_does_not_wait(self):
        game = Game(seed=1)
        self.assertFalse(game.is_resting())
        self.assertFalse(game.update(10 * LOCK_DELAY))

    def test_the_gravity_step_does_not_lock_a_piece_that_rests(self):
        game = rest_on_floor()
        piece = game.piece
        game.tick()
        self.assertIs(game.piece, piece)

    def test_a_soft_drop_does_not_lock_a_piece_that_rests(self):
        game = rest_on_floor()
        piece = game.piece
        self.assertFalse(game.soft_drop())
        self.assertIs(game.piece, piece)
        self.assertEqual(game.score, 0)

    def test_a_move_while_it_rests_starts_the_wait_again(self):
        game = rest_on_floor()
        game.update(300)
        self.assertTrue(game.move(-1, 0))
        self.assertFalse(game.update(300 + LOCK_DELAY - 1))
        self.assertTrue(game.update(300 + LOCK_DELAY))

    def test_a_turn_while_it_rests_starts_the_wait_again(self):
        game = Game(seed=1)
        game.piece = Piece("T")
        while game.move(0, 1):
            pass
        game.update(300)
        self.assertTrue(game.rotate(True))
        self.assertTrue(game.is_resting())
        self.assertFalse(game.update(300 + LOCK_DELAY - 1))
        self.assertTrue(game.update(300 + LOCK_DELAY))

    def test_a_move_that_fails_does_not_start_the_wait_again(self):
        game = rest_on_floor()
        game.update(300)
        while game.move(-1, 0):
            game.update(300)
        self.assertFalse(game.move(-1, 0))
        self.assertTrue(game.update(LOCK_DELAY + 300))

    def test_the_wait_starts_again_at_most_max_resets_times(self):
        game = rest_on_floor()
        now = 0
        direction = 1
        for _ in range(MAX_RESETS):
            now += LOCK_DELAY - 1
            self.assertFalse(game.update(now))
            self.assertTrue(game.move(direction, 0) or game.move(-direction, 0))
            direction = -direction
        # The last move started the wait again; the next one does not.
        self.assertEqual(game.resets, MAX_RESETS)
        now += LOCK_DELAY - 1
        self.assertFalse(game.update(now))
        started = game.rest_since
        game.move(direction, 0) or game.move(-direction, 0)
        self.assertEqual(game.rest_since, started)
        self.assertTrue(game.update(started + LOCK_DELAY))

    def test_a_new_lowest_row_gives_the_resets_back(self):
        game = Game(seed=1)
        game.piece.cells = [(0, 0)]
        game.piece.size = 1
        game.piece.x = 0
        game.piece.y = ROWS - 3
        game.lowest = game.piece.y
        game.board[ROWS - 1][0] = "I"
        game.board[ROWS - 2][1] = "I"
        game.resets = MAX_RESETS
        self.assertTrue(game.move(0, 1))
        self.assertEqual(game.resets, 0)
        self.assertTrue(game.is_resting())

    def test_a_hard_drop_locks_at_once(self):
        game = Game(seed=1)
        piece = game.piece
        game.hard_drop()
        self.assertIsNot(game.piece, piece)
        self.assertTrue(any(cell is not None for cell in game.board[ROWS - 1]))

    def test_a_piece_moved_off_an_edge_falls_again(self):
        game = Game(seed=1)
        game.piece = Piece("O")
        game.piece.x = 0
        game.piece.y = ROWS - 4
        game.board[ROWS - 2][0] = "I"
        game.lowest = game.piece.y
        game.check_rest(False)
        self.assertTrue(game.is_resting())
        self.assertTrue(game.move(1, 0))
        self.assertFalse(game.is_resting())
        self.assertTrue(game.can_fall())
        self.assertFalse(game.update(10 * LOCK_DELAY))
        while game.can_fall():
            game.tick()
        self.assertEqual((game.piece.x, game.piece.y), (1, ROWS - 2))
        self.assertTrue(game.is_resting())

    def test_moving_off_and_back_on_an_edge_does_not_keep_the_piece_for_ever(self):
        game = Game(seed=1)
        game.piece = Piece("O")
        game.piece.x = 0
        game.piece.y = ROWS - 4
        game.board[ROWS - 2][0] = "I"
        game.lowest = game.piece.y
        game.check_rest(False)
        now = 0
        for _ in range(MAX_RESETS + 5):
            now += 10
            game.update(now)
            game.move(1, 0)
            game.move(-1, 0)
        self.assertTrue(game.update(now + LOCK_DELAY))

    def test_the_wait_starts_again_when_the_game_goes_on_after_a_pause(self):
        game = rest_on_floor()
        game.update(100)
        game.toggle_pause(200)
        self.assertFalse(game.update(10 * LOCK_DELAY))
        game.toggle_pause(10 * LOCK_DELAY)
        self.assertFalse(game.update(10 * LOCK_DELAY + LOCK_DELAY - 1))
        self.assertTrue(game.update(10 * LOCK_DELAY + LOCK_DELAY))

    def test_a_new_piece_has_a_new_wait(self):
        game = rest_on_floor()
        game.update(LOCK_DELAY)
        self.assertFalse(game.is_resting())
        self.assertEqual(game.resets, 0)
        self.assertFalse(game.update(LOCK_DELAY + 1))


class TestWindow(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.addCleanup(self.root.destroy)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "blockfall.json"

    def make_app(self, progress_file="file"):
        app = App(self.root, self.path if progress_file == "file" else progress_file)
        self.addCleanup(self.close, app)
        return app

    def destroy_root(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def close(self, app):
        for timer in (app.after_id, app.lock_id, app.flash_id):
            if timer is not None:
                self.root.after_cancel(timer)

    def press(self, app, key):
        app.on_key(SimpleNamespace(keysym=key, keycode=0))

    def read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_a_game_without_a_file_starts_with_no_best_and_saves_nothing(self):
        app = self.make_app(None)
        app.game.hard_drop()
        app.refresh()
        self.assertGreater(app.best, 0)
        self.assertFalse(self.path.exists())

    def test_the_best_score_is_kept_and_read_again(self):
        app = self.make_app()
        self.assertEqual(app.best, 0)
        app.game.hard_drop()
        app.refresh()
        score = app.game.score
        self.assertGreater(score, 0)
        app.save_best()
        self.assertEqual(self.read()["best"], score)
        again = self.make_app()
        self.assertEqual(again.best, score)

    def test_the_best_is_written_when_the_game_ends_not_at_every_point(self):
        app = App(self.root, self.path)
        self.addCleanup(self.close, app)
        writes = []
        app.remember = lambda **values: writes.append(values)
        for _ in range(5):
            app.game.soft_drop()
            app.refresh()
        self.assertGreater(app.best, 0)
        self.assertEqual(writes, [])
        app.game.over = True
        app.refresh()
        app.refresh()
        self.assertEqual(writes, [{"best": app.best}])

    def test_the_best_is_written_on_restart_and_on_quit(self):
        self.root = tk.Tk()
        self.addCleanup(self.destroy_root)
        app = self.make_app()
        app.game.hard_drop()
        app.refresh()
        self.assertFalse(self.path.exists())
        self.press(app, "r")
        self.assertEqual(self.read()["best"], app.best)
        app.game.score = app.best + 5
        app.refresh()
        best = app.best
        self.assertGreater(best, self.read()["best"])
        self.press(app, "escape")
        self.assertEqual(self.read()["best"], best)

    def test_a_huge_best_in_the_file_is_ignored(self):
        self.path.write_text('{"best": %d}' % 10 ** 30, encoding="utf-8")
        self.assertEqual(self.make_app().best, 0)

    def test_the_best_score_stays_after_a_worse_game(self):
        self.path.write_text('{"best": 5000}', encoding="utf-8")
        app = self.make_app()
        app.game.hard_drop()
        app.refresh()
        self.assertEqual(app.best, 5000)
        self.assertEqual(self.read()["best"], 5000)

    def test_a_better_game_replaces_the_best_score(self):
        self.path.write_text('{"best": 3}', encoding="utf-8")
        app = self.make_app()
        app.game.hard_drop()
        app.refresh()
        self.assertEqual(app.best, app.game.score)
        app.save_best()
        self.assertEqual(self.read()["best"], app.game.score)

    def test_the_best_is_drawn_in_the_score_card_only_when_there_is_one(self):
        def texts(app):
            return [app.canvas.itemcget(item, "text") for item in app.canvas.find_withtag("dynamic")
                    if app.canvas.type(item) == "text"]

        app = self.make_app()
        self.assertFalse([text for text in texts(app) if text.startswith("BEST")])
        self.path.write_text('{"best": 12345}', encoding="utf-8")
        self.assertIn("BEST 12,345", texts(self.make_app()))

    def test_a_damaged_file_starts_a_new_game(self):
        for text in ("", "not json", "[1, 2]", '{"best": "high"}', '{"best": -4}', '{"best": true}',
                     '{"best": 1.5}', '{"guide": "yes"}', '{"theme": 7}', '{"guide": 1}'):
            self.path.write_text(text, encoding="utf-8")
            app = self.make_app()
            self.assertEqual(app.best, 0, text)
            self.assertFalse(app.show_guide, text)
            self.assertIn(app.theme, ("dark", "light"), text)

    def test_the_guide_and_the_theme_are_kept(self):
        app = self.make_app()
        theme = app.theme
        self.press(app, "g")
        self.press(app, "t")
        other = "light" if theme == "dark" else "dark"
        self.assertEqual(self.read()["guide"], True)
        self.assertEqual(self.read()["theme"], other)
        again = self.make_app()
        self.assertTrue(again.show_guide)
        self.assertEqual(again.theme, other)
        self.press(again, "g")
        self.assertEqual(self.read()["guide"], False)
        self.assertFalse(self.make_app().show_guide)

    def test_the_guide_is_off_without_a_file(self):
        self.assertFalse(self.make_app(None).show_guide)

    def test_a_piece_locks_after_the_delay_when_the_timer_runs(self):
        app = self.make_app()
        clock = [10_000]
        app.get_time = lambda: clock[0]
        g = app.game
        g.update(clock[0])
        while g.move(0, 1):
            pass
        piece = g.piece
        self.press(app, "left")
        self.assertIs(g.piece, piece)
        self.assertIsNotNone(app.lock_id)
        clock[0] += LOCK_DELAY - 1
        app.sync()
        self.assertIs(g.piece, piece)
        clock[0] += 1
        app.sync()
        self.assertIsNot(g.piece, piece)

    def test_a_key_after_the_delay_acts_on_the_next_piece(self):
        app = self.make_app()
        clock = [10_000]
        app.get_time = lambda: clock[0]
        g = app.game
        g.update(clock[0])
        while g.move(0, 1):
            pass
        piece = g.piece
        clock[0] += LOCK_DELAY
        self.press(app, "left")
        self.assertIsNot(g.piece, piece)

    def test_restart_makes_a_new_game(self):
        app = self.make_app()
        app.game.hard_drop()
        app.refresh()
        self.press(app, "r")
        self.assertEqual(app.game.score, 0)
        self.assertGreater(app.best, 0)


if __name__ == "__main__":
    unittest.main()
