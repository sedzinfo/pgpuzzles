"""Tests of the game rules. Run them with
`python -m unittest pgpuzzles.pgblockfall.test_pgblockfall` in the top folder of the repository."""

import sys
import unittest
from types import SimpleNamespace

from pgpuzzles.pgblockfall.pgblockfall import COLS, ROWS, Game, Piece, get_key, mix_color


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

    def test_mix_color_goes_from_one_color_to_the_other(self):
        self.assertEqual(mix_color("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(mix_color("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(mix_color("#000000", "#ffffff", 1), "#ffffff")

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


class TestKeys(unittest.TestCase):
    def test_keys_are_named_in_lowercase(self):
        self.assertEqual(get_key(SimpleNamespace(keysym="Left", keycode=37)), "left")
        self.assertEqual(get_key(SimpleNamespace(keysym="Shift_L", keycode=16)), "shift_l")
        self.assertEqual(get_key(SimpleNamespace(keysym="P", keycode=80)), "p")

    @unittest.skipUnless(sys.platform == "win32", "only Windows numbers the letter keys by their Latin letters")
    def test_letter_keys_work_with_a_greek_layout(self):
        for keysym, keycode, key in (("Greek_tau", 84, "t"), ("Greek_pi", 80, "p"), ("Greek_psi", 67, "c")):
            self.assertEqual(get_key(SimpleNamespace(keysym=keysym, keycode=keycode)), key)


if __name__ == "__main__":
    unittest.main()
