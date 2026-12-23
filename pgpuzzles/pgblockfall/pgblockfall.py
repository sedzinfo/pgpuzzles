"""Blockfall: a falling-block puzzle game written with Python and tkinter.

Run it with `python -m pgpuzzles.pgblockfall` in the top folder of the repository. It needs only the
Python standard library, pgpuzzles/helpers.py and pgpuzzles/window.py. With `--smoke-test` it plays by itself for a few
seconds and closes, as the build workflow runs it.
"""

import random
import time
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.helpers import create_round_rect, get_key, mix_color
from pgpuzzles.window import BASE_THEMES, GAP, PAD, Window, catch_errors, run_game

COLS, ROWS = 12, 22

# Each shape: the size of its square box and the cells it fills in that box.
SHAPES = {
    "I": (4, [(0, 1), (1, 1), (2, 1), (3, 1)]),
    "O": (2, [(0, 0), (1, 0), (0, 1), (1, 1)]),
    "T": (3, [(1, 0), (0, 1), (1, 1), (2, 1)]),
    "S": (3, [(1, 0), (2, 0), (0, 1), (1, 1)]),
    "Z": (3, [(0, 0), (1, 0), (1, 1), (2, 1)]),
    "J": (3, [(0, 0), (0, 1), (1, 1), (2, 1)]),
    "L": (3, [(2, 0), (0, 1), (1, 1), (2, 1)]),
}

LINE_POINTS = {1: 100, 2: 300, 3: 500, 4: 800}
KICKS = [(0, 0), (-1, 0), (1, 0), (-2, 0), (2, 0), (0, -1)]

# A piece that can't fall locks after LOCK_DELAY milliseconds. A move or a turn that works while it
# rests starts the wait again, at most MAX_RESETS times for each piece (and again after each new row
# that it falls to), so the player can slide it at the last moment but can't keep it for ever.
LOCK_DELAY = 500
MAX_RESETS = 15

# A best score above this in the file is ignored: it would not fit in the score card.
MAX_BEST = 10 ** 9

# What the game keeps between games: the best score, the theme and the landing guide.
PROGRESS_FILE = Path.home() / ".blockfall.json"

# The layout in pixels at 100% size. The window scales it to suit the screen.
CELL = 30
FRAME = 4
DESIGN_HEIGHT = 2 * (PAD + FRAME) + ROWS * CELL

# Cleared rows flash and fade out in FLASH_STEPS steps of FLASH_MS milliseconds.
FLASH_STEPS = 6
FLASH_MS = 30

THEMES = {
    "dark": {
        **BASE_THEMES["dark"],
        "well": "#0b0d12",
        "grid": "#191c25",
        "flash": "#fae2a0",
        "pieces": {
            "I": "#ff7a6b",
            "O": "#2ec4b6",
            "T": "#ffbf47",
            "S": "#a685f7",
            "Z": "#4ea8f5",
            "J": "#7bd36a",
            "L": "#f06aa8",
        },
    },
    "light": {
        **BASE_THEMES["light"],
        "well": "#ffffff",
        "grid": "#edf0f5",
        "flash": "#f4a37c",
        "pieces": {
            "I": "#ef5a4c",
            "O": "#14a394",
            "T": "#eea21c",
            "S": "#8760e6",
            "Z": "#2f8be0",
            "J": "#4fb341",
            "L": "#df4a8f",
        },
    },
}

# The rows of the Controls card. window.py adds the rows of T and Esc after them.
CONTROLS = [
    (["←", "→"], "Move"),
    (["↑", "X"], "Turn right"),
    (["Z"], "Turn left"),
    (["↓"], "Soft drop"),
    (["Space"], "Hard drop"),
    (["C"], "Hold"),
    (["P"], "Pause"),
    (["G"], "Landing guide"),
    (["R"], "Restart"),
]
ARROWS = ("←", "→", "↑", "↓")


class Piece:
    """A falling piece: its kind, its cells in its box and the position of the box."""

    def __init__(self, kind):
        self.kind = kind
        self.size, cells = SHAPES[kind]
        self.cells = list(cells)
        self.x = (COLS - self.size) // 2
        self.y = -1 if kind == "I" else 0

    def rotated(self, clockwise=True):
        """Returns the cells turned a quarter turn inside the box."""
        n = self.size
        if clockwise:
            return [(n - 1 - y, x) for x, y in self.cells]
        return [(y, n - 1 - x) for x, y in self.cells]


class Game:
    """The rules of the game, with no drawing, so they can be tested on their own."""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.now = 0
        self.reset()

    def reset(self):
        self.board = [[None] * COLS for _ in range(ROWS)]
        self.bag = []
        self.queue = [self.draw_kind() for _ in range(3)]
        self.score = 0
        self.lines = 0
        self.level = 1
        self.hold_kind = None
        self.can_hold = True
        self.over = False
        self.paused = False
        self.last_clear = None
        self.piece = None
        self.spawn()

    def draw_kind(self):
        """Deals shapes from a shuffled bag of all seven, so no shape is missing for long."""
        if not self.bag:
            self.bag = list(SHAPES)
            self.rng.shuffle(self.bag)
        return self.bag.pop()

    def spawn(self, kind=None):
        if kind is None:
            kind = self.queue.pop(0)
            self.queue.append(self.draw_kind())
        self.piece = Piece(kind)
        self.rest_since = None
        self.resets = 0
        self.lowest = self.piece.y
        if not self.fits(self.piece.cells, self.piece.x, self.piece.y):
            self.over = True
        else:
            self.check_rest(False)

    def fits(self, cells, px, py):
        for cx, cy in cells:
            x, y = px + cx, py + cy
            if x < 0 or x >= COLS or y >= ROWS:
                return False
            if y >= 0 and self.board[y][x] is not None:
                return False
        return True

    def can_fall(self):
        """Returns whether the piece has room to go one row down."""
        p = self.piece
        return self.fits(p.cells, p.x, p.y + 1)

    def check_rest(self, fell):
        """Starts or restarts the wait before the piece locks, after the piece moved or turned.

        The wait starts when the piece can't fall. While it waits, each move or turn that works starts
        it again, until MAX_RESETS is used up. A piece that falls a row stops the wait, and a new
        lowest row gives the resets back.
        """
        p = self.piece
        if fell:
            self.rest_since = None
            if p.y > self.lowest:
                self.lowest = p.y
                self.resets = 0
        elif self.rest_since is not None and self.resets < MAX_RESETS:
            self.resets += 1
            self.rest_since = self.now
        if self.rest_since is None and not self.can_fall():
            self.rest_since = self.now

    def is_resting(self):
        """Returns whether the piece sits on something and waits to lock."""
        return self.rest_since is not None and not self.can_fall()

    def update(self, now):
        """Tells the game the time in milliseconds. Returns True if the piece locked in the meantime."""
        self.now = now
        if not self.over and not self.paused and self.is_resting() and now - self.rest_since >= LOCK_DELAY:
            self.lock()
            return True
        return False

    def toggle_pause(self, now):
        """Pauses or goes on. The wait before the piece locks starts again when the game goes on."""
        self.now = now
        self.paused = not self.paused
        if not self.paused and self.rest_since is not None:
            self.rest_since = now

    def move(self, dx, dy):
        p = self.piece
        if self.fits(p.cells, p.x + dx, p.y + dy):
            p.x += dx
            p.y += dy
            self.check_rest(dy > 0)
            return True
        return False

    def rotate(self, clockwise=True):
        p = self.piece
        cells = p.rotated(clockwise)
        for dx, dy in KICKS:
            if self.fits(cells, p.x + dx, p.y + dy):
                p.cells = cells
                p.x += dx
                p.y += dy
                self.check_rest(False)
                return True
        return False

    def soft_drop(self):
        if self.move(0, 1):
            self.score += 1
            return True
        return False

    def hard_drop(self):
        rows = 0
        while self.move(0, 1):
            rows += 1
        self.score += 2 * rows
        self.lock()

    def tick(self):
        """Moves the piece down one row, if it can. A piece that can't goes on to lock in update()."""
        self.move(0, 1)

    def ghost_y(self):
        """Returns the row where the piece would land."""
        p = self.piece
        y = p.y
        while self.fits(p.cells, p.x, y + 1):
            y += 1
        return y

    def hold(self):
        if not self.can_hold:
            return
        kind = self.piece.kind
        if self.hold_kind is None:
            self.spawn()
        else:
            self.spawn(self.hold_kind)
        self.hold_kind = kind
        self.can_hold = False

    def lock(self):
        p = self.piece
        for cx, cy in p.cells:
            x, y = p.x + cx, p.y + cy
            if y < 0:
                self.over = True
                return
            self.board[y][x] = p.kind
        self.clear_lines()
        self.can_hold = True
        self.spawn()

    def clear_lines(self):
        full = [y for y, row in enumerate(self.board) if None not in row]
        if full:
            self.last_clear = (full, [row[:] for row in self.board])
            kept = [row for row in self.board if None in row]
            self.board = [[None] * COLS for _ in full] + kept
            self.score += LINE_POINTS[len(full)] * self.level
            self.lines += len(full)
            self.level = self.lines // 10 + 1
        return len(full)

    def take_last_clear(self):
        """Returns the rows cleared last and the board just before, once, so they can flash."""
        last_clear, self.last_clear = self.last_clear, None
        return last_clear

    def speed(self):
        """Returns the milliseconds between two steps down at the current level."""
        return max(80, 800 - (self.level - 1) * 70)


class App(Window):
    """The window: draws the game and passes the keys to it."""

    THEMES = THEMES
    TITLE = "Blockfall"
    SCREEN_SHARE = 0.65
    SIDE = 180
    FONTS = {"arrow": (15, "bold")}

    def __init__(self, root, progress_file=None):
        super().__init__(root, progress_file)
        self.game = Game()
        best = self.progress.get("best")
        self.best = best if type(best) is int and 0 < best <= MAX_BEST else 0
        self.saved_best = self.best
        self.after_id = None
        self.lock_id = None
        self.flash = None
        self.flash_id = None
        self.shades = {}
        self.show_guide = self.progress.get("guide") is True
        self.open_window(2 * (PAD + self.SIDE + GAP + FRAME) + COLS * CELL, DESIGN_HEIGHT)
        self.canvas.tag_bind("switch", "<Button-1>", lambda event: self.toggle_theme())
        self.root.bind("<Destroy>", lambda event: self.save_best() if event.widget is self.root else None, add="+")
        self.canvas.tag_bind("switch", "<Enter>", lambda event: self.canvas.configure(cursor="hand2"))
        self.canvas.tag_bind("switch", "<Leave>", lambda event: self.canvas.configure(cursor=""))
        root.bind("<Key>", self.on_key)
        self.apply_theme()
        self.schedule()

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        s = self.scale
        pad, gap, side = s(PAD), s(GAP), s(self.SIDE)
        self.cell = s(CELL)
        self.frame = max(2, s(FRAME))
        self.board_x = pad + side + gap + self.frame
        self.board_y = pad + self.frame
        self.board_w = COLS * self.cell
        self.board_h = ROWS * self.cell
        bottom = self.board_y + self.board_h + self.frame
        left = pad
        right = self.board_x + self.board_w + self.frame + gap
        self.width = right + side + pad
        self.height = bottom + pad
        self.title_xy = (left, pad)
        self.hold_box = (left, pad + s(56), left + side, pad + s(200))
        self.keys_box = (left, pad + s(216), left + side, bottom)
        self.next_box = (right, pad, right + side, pad + s(300))
        self.stats_box = (right, pad + s(316), right + side, pad + s(598))
        self.switch_box = (right, bottom - s(54), right + side, bottom)

    def apply_theme(self):
        """Forgets the shades of the old theme, then takes the new one."""
        self.shades = {}
        super().apply_theme()

    def get_key_font(self, key):
        """Returns the font of a keycap: the arrows have their own."""
        return self.fonts["arrow"] if key in ARROWS else self.fonts["key"]

    def get_time(self):
        """Returns the time in milliseconds, as the game wants it."""
        return round(time.monotonic() * 1000)

    def schedule(self):
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
        self.after_id = self.root.after(self.game.speed(), self.step)

    def step(self):
        self.after_id = None
        g = self.game
        if not g.over and not g.paused:
            self.sync()
            g.tick()
            self.refresh()
            self.schedule_lock()
        if not g.over:
            self.schedule()

    def sync(self):
        """Tells the game the time. If the piece locked, redraws and starts the fall of the next one."""
        if self.game.update(self.get_time()):
            self.refresh()
            self.schedule()

    def schedule_lock(self):
        """Sets a timer for the end of the wait before the piece locks, if the piece waits."""
        if self.lock_id is not None:
            self.root.after_cancel(self.lock_id)
            self.lock_id = None
        g = self.game
        if g.over or g.paused or not g.is_resting():
            return
        wait = g.rest_since + LOCK_DELAY - self.get_time()
        self.lock_id = self.root.after(max(1, wait), self.end_wait)

    def end_wait(self):
        """Runs when the wait before the piece locks is over."""
        self.lock_id = None
        self.sync()
        self.schedule_lock()

    def keep_best(self):
        """Keeps the score as the best one if it beats the best so far. The file is written
        when the game ends, not at every point."""
        if self.game.score > self.best:
            self.best = self.game.score
        if self.game.over:
            self.save_best()

    def save_best(self):
        """Writes the best score to the file if it has changed."""
        if self.best != self.saved_best:
            self.saved_best = self.best
            self.remember(best=self.best)

    def on_key(self, event):
        g = self.game
        key = get_key(event)
        if self.handle_key(key):
            return
        if key == "g":
            self.show_guide = not self.show_guide
            self.remember(guide=self.show_guide)
            self.draw()
            return
        if key == "r":
            self.save_best()
            self.stop_flash()
            g.reset()
            self.draw()
            self.schedule()
            self.schedule_lock()
            return
        if g.over:
            return
        if key == "p":
            g.toggle_pause(self.get_time())
            self.draw()
            self.schedule_lock()
            return
        if g.paused:
            return
        actions = {
            "left": lambda: g.move(-1, 0),
            "right": lambda: g.move(1, 0),
            "down": g.soft_drop,
            "up": lambda: g.rotate(True),
            "x": lambda: g.rotate(True),
            "z": lambda: g.rotate(False),
            "control_l": lambda: g.rotate(False),
            "control_r": lambda: g.rotate(False),
            "space": g.hard_drop,
            "c": g.hold,
            "shift_l": g.hold,
            "shift_r": g.hold,
        }
        action = actions.get(key)
        if action is None:
            return
        self.sync()
        if g.over:
            return
        level = g.level
        action()
        self.refresh()
        self.schedule_lock()
        if key in ("space", "c", "shift_l", "shift_r") or g.level != level:
            self.schedule()

    def refresh(self):
        """Starts the flash of the rows just cleared, if any, and redraws."""
        last_clear = self.game.take_last_clear()
        if last_clear is not None:
            rows, board = last_clear
            self.stop_flash()
            self.flash = {"rows": rows, "board": board, "step": 0}
            self.flash_id = self.root.after(FLASH_MS, self.advance_flash)
        self.keep_best()
        self.draw()

    def advance_flash(self):
        self.flash["step"] += 1
        if self.flash["step"] > FLASH_STEPS:
            self.flash = None
            self.flash_id = None
        else:
            self.flash_id = self.root.after(FLASH_MS, self.advance_flash)
        self.draw()

    def stop_flash(self):
        if self.flash_id is not None:
            self.root.after_cancel(self.flash_id)
        self.flash = None
        self.flash_id = None

    def draw_static(self):
        """Draws what changes only with the theme: the well, the cards and their labels."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        c.delete("all")

        # The well stands out from the page: a shadow, a frame, and a grid inside.
        x0, y0 = self.board_x - self.frame, self.board_y - self.frame
        x1 = self.board_x + self.board_w + self.frame
        y1 = self.board_y + self.board_h + self.frame
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(10), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(10), fill=k["frame"], outline="")
        c.create_rectangle(
            self.board_x, self.board_y, self.board_x + self.board_w, self.board_y + self.board_h,
            fill=k["well"], outline="",
        )
        for col in range(1, COLS):
            x = self.board_x + col * self.cell
            c.create_line(x, self.board_y, x, self.board_y + self.board_h, fill=k["grid"])
        for row in range(1, ROWS):
            y = self.board_y + row * self.cell
            c.create_line(self.board_x, y, self.board_x + self.board_w, y, fill=k["grid"])

        # Outside the board everything is gray, so that only the board draws the eye.
        x, y = self.title_xy
        c.create_text(x, y, text="BLOCKFALL", fill=k["text"], font=f["title"], anchor="nw")

        for box, label in (
            (self.hold_box, "HOLD"),
            (self.next_box, "NEXT"),
            (self.stats_box, "SCORE"),
            (self.keys_box, "CONTROLS"),
        ):
            self.draw_card(box)
            c.create_text(
                box[0] + s(16), box[1] + s(16), text=label, fill=k["muted"], font=f["label"], anchor="nw"
            )

        # The fixed parts of the score card.
        x0, y0, x1, y1 = self.stats_box
        inner0, inner1, middle = x0 + s(16), x1 - s(16), (x0 + x1) // 2
        for y in (y0 + s(108), y0 + s(200)):
            c.create_line(inner0, y, inner1, y, fill=k["line"], width=max(1, s(1)))
        for x, label in ((inner0, "LEVEL"), (middle + s(8), "LINES")):
            c.create_text(x, y0 + s(128), text=label, fill=k["muted"], font=f["label"], anchor="nw")
        c.create_text(inner0, y0 + s(220), text="NEXT LEVEL", fill=k["muted"], font=f["label"], anchor="nw")
        create_round_rect(c, inner0, y0 + s(246), inner1, y0 + s(254), s(4), fill=k["track"], outline="")

        # The keys, drawn as keycaps, and the theme switch.
        self.draw_controls(CONTROLS, 58, 35, 78)
        self.draw_theme_switch()

    def draw(self):
        """Draws what changes as the game goes on: the blocks, the previews and the numbers."""
        c, g, k = self.canvas, self.game, self.colors
        c.delete("dynamic")
        dim = g.over or g.paused
        board = self.flash["board"] if self.flash else g.board
        for y, row in enumerate(board):
            for x, kind in enumerate(row):
                if kind is not None:
                    self.draw_block(
                        self.board_x + x * self.cell, self.board_y + y * self.cell, self.cell,
                        self.get_piece_color(kind, dim),
                    )
        if self.flash:
            color = mix_color(k["flash"], k["well"], self.flash["step"] / FLASH_STEPS)
            for y in self.flash["rows"]:
                top = self.board_y + y * self.cell
                c.create_rectangle(
                    self.board_x, top, self.board_x + self.board_w, top + self.cell,
                    fill=color, outline="", tags="dynamic",
                )
        if not g.over:
            p = g.piece
            color = self.get_piece_color(p.kind, dim)
            if self.show_guide and not dim and not self.flash:
                ghost = g.ghost_y()
                for cx, cy in p.cells:
                    if ghost + cy >= 0:
                        self.draw_ghost(
                            self.board_x + (p.x + cx) * self.cell, self.board_y + (ghost + cy) * self.cell, color
                        )
            for cx, cy in p.cells:
                if p.y + cy >= 0:
                    self.draw_block(
                        self.board_x + (p.x + cx) * self.cell, self.board_y + (p.y + cy) * self.cell,
                        self.cell, color,
                    )
        self.draw_side()
        if g.over:
            self.draw_overlay("Game over", f"Score {g.score:,}", "Press R to play again")
        elif g.paused:
            self.draw_overlay("Paused", None, "Press P to go on")

    def get_piece_color(self, kind, dim=False):
        color = self.colors["pieces"][kind]
        if dim:
            return mix_color(color, self.colors["well"], 0.6)
        return color

    def draw_block(self, x, y, size, color):
        """Draws one block, lit from the top left."""
        if color not in self.shades:
            self.shades[color] = (mix_color(color, "#ffffff", 0.3), mix_color(color, "#000000", 0.25))
        light, dark = self.shades[color]
        c = self.canvas
        x0, y0, x1, y1 = x + 1, y + 1, x + size - 1, y + size - 1
        b = max(2, round(size * 0.13))
        c.create_rectangle(x0, y0, x1, y1, fill=color, outline="", tags="dynamic")
        c.create_polygon(
            x0, y0, x1, y0, x1 - b, y0 + b, x0 + b, y0 + b, x0 + b, y1 - b, x0, y1,
            fill=light, outline="", tags="dynamic",
        )
        c.create_polygon(
            x1, y1, x0, y1, x0 + b, y1 - b, x1 - b, y1 - b, x1 - b, y0 + b, x1, y0,
            fill=dark, outline="", tags="dynamic",
        )

    def draw_ghost(self, x, y, color):
        """Draws one cell of the outline that shows where the piece will land."""
        k = self.colors
        width = max(1, self.scale(1.5))
        inset = 1 + width // 2
        self.canvas.create_rectangle(
            x + inset, y + inset, x + self.cell - inset, y + self.cell - inset,
            fill=mix_color(color, k["well"], 0.85), outline=mix_color(color, k["well"], 0.35),
            width=width, tags="dynamic",
        )

    def draw_preview(self, kind, center_x, center_y, size, faded=False):
        """Draws a piece in gray, centered on a point, as in the Next and Hold cards."""
        _, cells = SHAPES[kind]
        xs = [x for x, _ in cells]
        ys = [y for _, y in cells]
        left = center_x - (min(xs) + max(xs) + 1) * size // 2
        top = center_y - (min(ys) + max(ys) + 1) * size // 2
        color = self.colors["muted"]
        if faded:
            color = mix_color(color, self.colors["card"], 0.6)
        for x, y in cells:
            self.draw_block(left + x * size, top + y * size, size, color)

    def draw_side(self):
        """Draws the next pieces, the held piece and the numbers of the score card."""
        c, g, k, f, s = self.canvas, self.game, self.colors, self.fonts, self.scale
        x0, y0, x1, y1 = self.next_box
        for kind, (center, size) in zip(g.queue, ((92, 26), (178, 20), (246, 20))):
            self.draw_preview(kind, (x0 + x1) // 2, y0 + s(center), s(size))
        if g.hold_kind is not None:
            x0, y0, x1, y1 = self.hold_box
            self.draw_preview(g.hold_kind, (x0 + x1) // 2, y0 + s(84), s(26), faded=not g.can_hold)

        x0, y0, x1, y1 = self.stats_box
        inner0, inner1, middle = x0 + s(16), x1 - s(16), (x0 + x1) // 2
        score = f"{g.score:,}"
        font = f["big"] if f["big"].measure(score) <= inner1 - inner0 else f["value"]
        c.create_text(inner0, y0 + s(40), text=score, fill=k["text"], font=font, anchor="nw", tags="dynamic")
        if self.best:
            c.create_text(
                inner0, y0 + s(84), text=f"BEST {self.best:,}", fill=k["muted"], font=f["label"],
                anchor="nw", tags="dynamic",
            )
        for x, value in ((inner0, g.level), (middle + s(8), g.lines)):
            c.create_text(
                x, y0 + s(146), text=str(value), fill=k["text"], font=f["value"], anchor="nw", tags="dynamic"
            )
        progress = g.lines % 10
        c.create_text(
            inner1, y0 + s(220), text=f"{progress} / 10", fill=k["muted"], font=f["label"],
            anchor="ne", tags="dynamic",
        )
        if progress:
            end = inner0 + (inner1 - inner0) * progress // 10
            create_round_rect(
                c, inner0, y0 + s(246), end, y0 + s(254), s(4), fill=k["muted"], outline="", tags="dynamic"
            )

    def draw_overlay(self, title, line, hint):
        """Draws a card in the middle of the well, for a pause or the end of a game."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        cx = self.board_x + self.board_w // 2
        cy = self.board_y + self.board_h // 2
        half_w = min(s(115), self.board_w // 2 - s(12))
        half_h = s(66) if line else s(52)
        create_round_rect(
            c, cx - half_w, cy - half_h, cx + half_w, cy + half_h, s(14),
            fill=k["card"], outline=k["frame"], width=max(1, s(1.5)), tags="dynamic",
        )
        top = cy - half_h
        c.create_text(cx, top + s(34), text=title, fill=k["text"], font=f["overlay"], tags="dynamic")
        if line:
            c.create_text(cx, top + s(72), text=line, fill=k["accent"], font=f["value"], tags="dynamic")
        c.create_text(cx, cy + half_h - s(22), text=hint, fill=k["muted"], font=f["small"], tags="dynamic")


def run_smoke_test(root, app):
    """Presses keys by itself for a few seconds, then closes the window; returns the errors met."""
    errors = catch_errors(root)
    keys = ["Left", "Right", "Up", "x", "z", "Down", "c", "g", "t", "p", "p", "space", "r"]

    def press(count=0):
        if count < 240:
            app.on_key(SimpleNamespace(keysym=keys[count % len(keys)], keycode=0))
            root.after(10, press, count + 1)
        else:
            root.destroy()

    root.after(500, press)
    return errors


def main():
    run_game(App, run_smoke_test, PROGRESS_FILE)


if __name__ == "__main__":
    main()
