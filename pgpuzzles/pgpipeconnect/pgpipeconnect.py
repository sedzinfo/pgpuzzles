"""Pipe Connect: a puzzle game of colored pipes, written with Python and tkinter.

Drag from a dot to the other dot of its color to connect them with a pipe. Pipes can't cross. A
level is cleared when every two dots are connected and the pipes fill the board.

Run it with `python -m pgpuzzles.pgpipeconnect` in the top folder of the repository. It needs only
the Python standard library, pgpuzzles/helpers.py, pgpuzzles/window.py and levels.txt. With
`--smoke-test` it plays by itself for a few seconds and closes, as the build workflow runs it.
"""

import math
import time
import tkinter as tk
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.helpers import create_round_rect, ease, get_key, get_text_color, mix_color
from pgpuzzles.window import BASE_THEMES, ERASE_TIP, INSET, GameWindow, catch_errors, run_game

LEVELS_FILE = Path(__file__).with_name("levels.txt")
PROGRESS_FILE = Path.home() / ".pipeconnect.json"

# A level gives three stars. One goes out when the moves exceed the number of pipes by each of
# these factors, and one for each hint. The last star always stays.
STAR_LIMITS = (1.5, 2.5)

# The layout in pixels at 100% size. The window scales it to suit the screen.
BOARD = 572
MESSAGE = 28

# The width of a pipe and of a dot, as parts of a cell.
PIPE_WIDTH = 0.36
DOT_WIDTH = 0.66

# Animations, in seconds: a ring around the dots that were just connected, and the pipe of a hint.
EVENT_TIMES = {"ring": 0.45, "grow": 0.5}
FRAME_MS = 15

THEMES = {
    "dark": {
        **BASE_THEMES["dark"],
        "grid": "#323848",
    },
    "light": {
        **BASE_THEMES["light"],
        "grid": "#d3d8e3",
    },
}

# The colors of the pipes: red, blue, yellow, green, orange, sky, purple, brown, magenta, lime,
# pink and teal. A board with fewer pipes uses the first ones.
PIPES = {
    "r": "#e02424",
    "b": "#2350ea",
    "y": "#ffdf3d",
    "g": "#12863f",
    "o": "#f28a0c",
    "s": "#5fd0fa",
    "p": "#9b63ff",
    "n": "#85543f",
    "m": "#e322a4",
    "l": "#8ee53f",
    "k": "#f2a5d8",
    "t": "#14b392",
}

TIPS = {
    "start": "Drag from a dot to the other dot of its color.",
    "full": "Every dot is connected, but the pipes must also fill the board.",
    "erase": ERASE_TIP,
}

# The rows of the Controls card. window.py adds the rows of T, E and Esc after them.
CONTROLS = [
    (["Drag"], "Draw a pipe"),
    (["U"], "Undo"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["←", "→"], "Other level"),
    (["L"], "Letters"),
]

# The cells of a board are numbered row by row. The pipes of a level are its solution: the cells
# of each color, from one dot to the other.
Level = namedtuple("Level", "size pipes")


def find_neighbors(size):
    """Returns a list with the cells beside each cell of a board."""
    return [
        [
            (row + down) * size + column + right
            for down, right in ((-1, 0), (0, -1), (0, 1), (1, 0))
            if 0 <= row + down < size and 0 <= column + right < size
        ]
        for row in range(size) for column in range(size)
    ]


def read_level(line):
    """Returns a level from its line in levels.txt. The top of that file explains the format."""
    _, *rows = line.split()
    size, cells = len(rows), "".join(rows)
    neighbors = find_neighbors(size)
    pipes = {}
    for start, letter in enumerate(cells):
        color = letter.lower()
        if letter == color or color in pipes:
            continue
        pipe = [start]
        while len(pipe) == 1 or cells[pipe[-1]] == color:
            pipe.append(next(
                cell for cell in neighbors[pipe[-1]] if cells[cell].lower() == color and cell not in pipe
            ))
        pipes[color] = tuple(pipe)
    return Level(size, pipes)


def write_level(level, difficulty):
    """Returns the line of a level in levels.txt."""
    letters = [""] * level.size ** 2
    for color, pipe in level.pipes.items():
        for cell in pipe:
            letters[cell] = color.upper() if cell in (pipe[0], pipe[-1]) else color
    rows = ["".join(letters[start:start + level.size]) for start in range(0, len(letters), level.size)]
    return " ".join([str(difficulty), *rows])


def read_levels(path=LEVELS_FILE):
    """Returns the levels of a file: one on each line, except for the lines that start with a #."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [read_level(line) for line in lines if line and not line.startswith("#")]


def cut_pipe(pipe, taken):
    """Returns what is left of a pipe when another one takes some cells: the part before them."""
    for index, cell in enumerate(pipe):
        if cell in taken:
            return pipe[:index] if index > 1 else ()
    return pipe


class Game:
    """The rules: the dots of a level, the pipes drawn so far, and the moves made."""

    def __init__(self, level=1, levels=None):
        self.levels = levels or read_levels()
        self.start(level)

    def start(self, level=None):
        """Starts a level, or the current one again."""
        if level is not None:
            self.level = level
        self.size, self.solution = self.levels[self.level - 1]
        self.ends = {cell: color for color, pipe in self.solution.items() for cell in (pipe[0], pipe[-1])}
        self.pipes = dict.fromkeys(self.solution, ())
        self.drawing = None
        self.history = []
        self.moves = 0
        self.last = None
        self.hinted = set()

    def is_connected(self, color):
        """Tells whether a pipe connects the two dots of a color. Every pipe starts at a dot."""
        pipe = self.pipes[color]
        return len(pipe) > 1 and pipe[-1] in self.ends

    @property
    def connected(self):
        """How many colors are connected."""
        return sum(map(self.is_connected, self.pipes))

    @property
    def filled(self):
        """How many cells the pipes fill."""
        return sum(map(len, self.pipes.values()))

    @property
    def won(self):
        return self.connected == len(self.pipes) and self.filled == self.size ** 2

    @property
    def limits(self):
        """The most moves for three stars and for two."""
        return [math.ceil(factor * len(self.pipes)) for factor in STAR_LIMITS]

    @property
    def stars(self):
        return max(1, 3 - sum(self.moves > limit for limit in self.limits) - len(self.hinted))

    def get_color(self, cell):
        """Returns the color of the dot or the pipe in a cell, or None."""
        if cell in self.ends:
            return self.ends[cell]
        return next((color for color, pipe in self.pipes.items() if cell in pipe), None)

    def press(self, cell):
        """Starts to draw: a new pipe from a dot, or on from a cell of a pipe. Tells whether it can."""
        self.release()
        color = self.get_color(cell)
        if color is None or self.won:
            return False
        pipe = self.pipes[color]
        if cell in self.ends:
            pipe = (cell,)
        else:
            # Of a pipe between two dots the longer part stays.
            if self.is_connected(color) and pipe.index(cell) < len(pipe) // 2:
                pipe = pipe[::-1]
            pipe = pipe[:pipe.index(cell) + 1]
        self.drawing = color
        self.before = dict(self.pipes)
        self.lay_pipe(color, pipe)
        return True

    def lay_pipe(self, color, pipe):
        """Puts a pipe on the board as it was before, and cuts the pipes that are in its way."""
        self.pipes = {other: cut_pipe(old, pipe) for other, old in self.before.items()}
        self.pipes[color] = pipe

    def drag(self, cell):
        """Draws on toward a cell, as far as the rules allow. Pipes in the way are cut.

        They come back when the drawn pipe turns back before it is released.
        """
        if self.drawing is None:
            return
        pipe = self.pipes[self.drawing]
        row, column = divmod(cell, self.size)
        while pipe[-1] != cell:
            if cell in pipe:
                pipe = pipe[:pipe.index(cell) + 1]
                break
            # One step along the longer way to the cell, or else along the shorter one.
            tip_row, tip_column = divmod(pipe[-1], self.size)
            down, right = row - tip_row, column - tip_column
            steps = [(abs(down), self.size if down > 0 else -self.size), (abs(right), 1 if right > 0 else -1)]
            places = [pipe[-1] + step for distance, step in sorted(steps, reverse=True) if distance]
            place = next((place for place in places if self.can_enter(pipe, place)), None)
            if place is None:
                break
            pipe = pipe[:pipe.index(place) + 1] if place in pipe else pipe + (place,)
        if pipe != self.pipes[self.drawing]:
            self.lay_pipe(self.drawing, pipe)

    def can_enter(self, pipe, cell):
        """Tells whether the drawn pipe can go on to a cell beside its tip, or back to it."""
        if cell in pipe:
            return True
        connected = len(pipe) > 1 and pipe[-1] in self.ends
        return not connected and self.ends.get(cell, self.drawing) == self.drawing

    def release(self):
        """Ends the drawing. It is a move if it changed the board, unless the last one had its color."""
        color, self.drawing = self.drawing, None
        if color is None:
            return
        if len(self.pipes[color]) == 1:
            self.pipes[color] = ()
        if self.pipes != self.before:
            self.history.append(self.before)
            self.moves += color != self.last
            self.last = color

    def undo(self):
        """Takes back the last change of the board. The move still counts."""
        if self.history and not self.won:
            self.pipes = self.history.pop()

    def hint(self):
        """Draws a pipe of the solution and returns its color. It costs a star, once for each color."""
        wrong = [color for color, pipe in self.solution.items() if self.pipes[color] not in (pipe, pipe[::-1])]
        if not wrong:
            return None
        # Pipes that were connected in a wrong way come first, then those that are not finished.
        color = max(wrong, key=lambda color: (self.is_connected(color), len(self.pipes[color])))
        self.before = self.pipes
        self.history.append(self.before)
        self.lay_pipe(color, self.solution[color])
        self.hinted.add(color)
        self.last = None
        return color

    def next_level(self):
        """Starts the next level if this one is cleared. After the last level comes the first."""
        if self.won:
            self.start(self.level % len(self.levels) + 1)


def get_part(points, amount):
    """Returns the first part of a line through some points. An amount of 1 gives all of it."""
    whole = int(amount * (len(points) - 1))
    if whole >= len(points) - 1:
        return points
    rest = amount * (len(points) - 1) - whole
    (x0, y0), (x1, y1) = points[whole:whole + 2]
    return points[:whole + 1] + [(x0 + (x1 - x0) * rest, y0 + (y1 - y0) * rest)]


class App(GameWindow):
    """The window: draws the game and passes the mouse and the keys to it."""

    THEMES = THEMES
    TITLE = "Pipe Connect"
    FONTS = {"mark": (20, "bold")}

    def __init__(self, root, progress_file=None):
        super().__init__(root, Game(), progress_file)
        self.letters = bool(self.progress.get("letters"))
        self.animation_id = None
        self.open_window(*self.get_design_size(BOARD, BOARD + MESSAGE))
        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Motion>", self.on_move)
        root.bind("<Key>", self.on_key)
        self.reset_board()
        self.apply_theme()

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        self.make_side_layout(BOARD, BOARD + MESSAGE)

    def reset_board(self):
        """Forgets what was going on before: another level or another try starts."""
        self.events = {}
        self.pointer = None
        self.cell = BOARD * self.u / self.game.size
        self.message = TIPS["start"] if self.game.level == 1 else ""

    def get_place(self, cell):
        """Returns the middle of a cell as a point of the window."""
        row, column = divmod(cell, self.game.size)
        left, top, _, _ = self.card_box
        inset = self.scale(INSET)
        return left + inset + (column + 0.5) * self.cell, top + inset + (row + 0.5) * self.cell

    def get_cell(self, x, y, nearest=False):
        """Returns the cell at a point of the window, or None. With nearest, it is never None."""
        left, top, _, _ = self.card_box
        inset, last = self.scale(INSET), self.game.size - 1
        column, row = math.floor((x - left - inset) / self.cell), math.floor((y - top - inset) / self.cell)
        if nearest:
            column, row = min(max(column, 0), last), min(max(row, 0), last)
        return row * self.game.size + column if 0 <= row <= last and 0 <= column <= last else None

    def on_move(self, event):
        cell = None if self.game.won else self.get_cell(event.x, event.y)
        can_draw = cell is not None and self.game.get_color(cell) is not None
        on_switch = "switch" in self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if can_draw or on_switch else "")

    def on_press(self, event):
        self.cancel_erase()
        if "switch" in self.canvas.gettags("current"):
            self.toggle_theme()
        elif self.game.won:
            self.next_level()
        else:
            cell = self.get_cell(event.x, event.y)
            if cell is not None and self.game.press(cell):
                self.message = ""
                self.pointer = event.x, event.y
                self.draw()

    def on_drag(self, event):
        g = self.game
        if g.drawing is None:
            return
        was_connected = g.is_connected(g.drawing)
        # A fast mouse skips cells: go through the points between here and where it was before.
        (x0, y0), (x1, y1) = self.pointer, (event.x, event.y)
        count = math.ceil(3 * math.hypot(x1 - x0, y1 - y0) / self.cell)
        for i in range(1, count + 1):
            g.drag(self.get_cell(x0 + (x1 - x0) * i / count, y0 + (y1 - y0) * i / count, nearest=True))
        self.pointer = x1, y1
        if g.is_connected(g.drawing) and not was_connected:
            self.events["ring", g.drawing] = time.perf_counter()
        if g.won:
            self.finish_drawing()
        self.draw()

    def on_release(self, event):
        if self.game.drawing is not None:
            self.finish_drawing()
            self.draw()

    def finish_drawing(self):
        """Ends the drawing, and keeps the stars if that clears the level."""
        g = self.game
        g.release()
        self.pointer = None
        if g.won:
            self.message = ""
            now = time.perf_counter()
            self.events.update({("ring", color): now for color in g.pipes})
            self.remember_stars()
        else:
            self.message = TIPS["full"] if g.connected == len(g.pipes) else ""

    def on_key(self, event):
        g = self.game
        key = get_key(event)
        if self.handle_key(key):
            return
        if key == "l":
            self.letters = not self.letters
            self.remember(letters=self.letters)
            self.draw()
        elif key in ("left", "right"):
            self.open_level(g.level + (1 if key == "right" else -1))
        elif g.won:
            if key in ("space", "return"):
                self.next_level()
        elif g.drawing is not None:
            # The other keys change the pipes: not while one is drawn.
            return
        elif key in ("u", "backspace"):
            g.undo()
            self.events, self.message = {}, ""
            self.draw()
        elif key == "h":
            self.show_hint()

    def next_level(self):
        if not self.events:
            self.game.next_level()
            self.open_level(self.game.level)

    def show_hint(self):
        """Draws a pipe of the solution."""
        color = self.game.hint()
        self.finish_drawing()
        if color is not None:
            self.events["grow", color] = time.perf_counter()
        self.draw()

    def animate(self):
        """Draws the board again and again until nothing on it moves."""
        if self.animation_id is not None:
            self.root.after_cancel(self.animation_id)
            self.animation_id = None
        now = time.perf_counter()
        self.events = {event: start for event, start in self.events.items() if now < start + EVENT_TIMES[event[0]]}
        self.draw_board(now)
        if self.events:
            self.animation_id = self.root.after(FRAME_MS, self.animate)
        elif self.game.won:
            self.draw_overlay()

    def get_progress(self, event, color, now):
        """Returns how far an event of a color is, from 0 to 1. It is 1 if there is no such event."""
        start = self.events.get((event, color))
        return 1 if start is None else min(max((now - start) / EVENT_TIMES[event], 0), 1)

    def draw_board(self, now):
        """Draws the pipes and the dots."""
        c, g, k, size = self.canvas, self.game, self.colors, self.cell
        c.delete("board")
        line = max(1, self.scale(1))
        for color, pipe in g.pipes.items():
            tint = mix_color(k["board"], PIPES[color], 0.24)
            for cell in pipe if color != g.drawing else ():
                x, y = self.get_place(cell)
                c.create_rectangle(
                    x - size / 2 + line, y - size / 2 + line, x + size / 2 - line, y + size / 2 - line,
                    fill=tint, outline="", tags="board",
                )
        if g.drawing is not None:
            # A soft spot under the pointer shows which color is drawn. It stays on the board.
            (x0, y0), (x1, y1) = self.get_place(0), self.get_place(g.size ** 2 - 1)
            x, y = min(max(self.pointer[0], x0), x1), min(max(self.pointer[1], y0), y1)
            color = mix_color(k["board"], PIPES[g.drawing], 0.35)
            c.create_oval(x - 0.6 * size, y - 0.6 * size, x + 0.6 * size, y + 0.6 * size, fill=color, outline="", tags="board")
        for color, pipe in g.pipes.items():
            if len(pipe) > 1:
                points = get_part([self.get_place(cell) for cell in pipe], ease(self.get_progress("grow", color, now)))
                edge = mix_color(PIPES[color], "#000000", 0.25)
                for fill, width in ((edge, PIPE_WIDTH * size), (PIPES[color], PIPE_WIDTH * size - 3 * self.u)):
                    c.create_line(points, fill=fill, width=width, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags="board")
        for cell, color in g.ends.items():
            x, y = self.get_place(cell)
            radius = DOT_WIDTH * size / 2
            ring = self.get_progress("ring", color, now)
            if ring < 1:
                reach = radius + 0.35 * size * ring
                c.create_oval(
                    x - reach, y - reach, x + reach, y + reach, width=5 * self.u * (1 - ring),
                    outline=PIPES[color], tags="board",
                )
            c.create_oval(
                x - radius, y - radius, x + radius, y + radius, fill=PIPES[color],
                outline=mix_color(PIPES[color], "#000000", 0.25), width=1.5 * self.u, tags="board",
            )
            if self.letters:
                c.create_text(
                    x, y, text=color.upper(), fill=get_text_color(PIPES[color]), font=self.fonts["mark"], tags="board"
                )
        c.tag_raise("overlay")

    def draw_static(self):
        """Draws what changes only with the theme or the level: the board, the cards and the labels."""
        c, k, f, s, u = self.canvas, self.colors, self.fonts, self.scale, self.u
        c.delete("all")

        # The board: a card with a grid.
        x0, y0, x1, y1 = self.card_box
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(16), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(16), fill=k["board"], outline=k["frame"], width=max(1, s(1.5)))
        left, top, length = x0 + s(INSET), y0 + s(INSET), BOARD * u
        for i in range(self.game.size + 1):
            for line in (
                (left, top + i * self.cell, left + length, top + i * self.cell),
                (left + i * self.cell, top, left + i * self.cell, top + length),
            ):
                c.create_line(line, fill=k["grid"], width=max(1, s(1.5)), capstyle=tk.PROJECTING)

        x, y = self.title_xy
        c.create_text(x, y - s(2), text="PIPE", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="CONNECT", fill=k["accent"], font=f["title"], anchor="nw")

        for box, label in ((self.level_box, "LEVEL"), (self.keys_box, "CONTROLS")):
            self.draw_card(box)
            c.create_text(
                box[0] + s(16), box[1] + s(16), text=label, fill=k["muted"], font=f["label"], anchor="nw"
            )

        x0, y0, x1, y1 = self.level_box
        c.create_line(x0 + s(16), y0 + s(90), x1 - s(16), y0 + s(90), fill=k["line"], width=max(1, s(1)))
        c.create_text(x0 + s(16), y0 + s(104), text="MOVES", fill=k["muted"], font=f["label"], anchor="nw")

        self.draw_controls(CONTROLS, 52, 28, 76)
        self.draw_theme_switch()

    def draw(self):
        """Draws what changes as the game goes on: the pipes, the numbers and the messages."""
        self.canvas.delete("overlay")
        self.draw_numbers()
        self.animate()

    def draw_numbers(self):
        """Draws the numbers of the side cards and the message under the board."""
        c, g, k, f, s = self.canvas, self.game, self.colors, self.fonts, self.scale
        c.delete("numbers")
        x0, y0, x1, y1 = self.level_box
        c.create_text(
            x0 + s(16), y0 + s(36), text=str(g.level), fill=k["text"], font=f["big"], anchor="nw", tags="numbers"
        )
        self.draw_stars(x1 - s(47), y0 + s(58), s(9), g.stars, "numbers")
        best = self.progress.get("stars", {}).get(str(g.level))
        if best:
            c.create_text(
                x1 - s(16), y0 + s(16), text=f"Best: {best}", fill=k["muted"], font=f["small"], anchor="ne", tags="numbers"
            )
        # After the slash: the most moves for the stars that are still lit. The last one always stays.
        limit = next((f" / {limit}" for limit in g.limits if g.moves <= limit and g.stars > 1), "")
        c.create_text(
            x0 + s(16), y0 + s(124), text=f"{g.moves}{limit}", fill=k["text"], font=f["value"],
            anchor="nw", tags="numbers",
        )
        x0, _, x1, y1 = self.card_box
        message = self.message or (
            f"{g.connected} of {len(g.pipes)} connected, {g.filled * 100 // g.size ** 2}% filled"
        )
        c.create_text(
            (x0 + x1) / 2, y1 - s(INSET + MESSAGE / 2 - 7), text=message, fill=k["text"], font=f["body"], tags="numbers"
        )


def run_smoke_test(root, app):
    """Plays by itself for a few seconds, then closes; returns the errors met."""
    errors = catch_errors(root)
    keys = ["h", "t", "l", "u", "r", "t", "right", "left", "l"]

    def play(count=0):
        if count < 150:
            g = app.game
            if count % 30 == 0:
                # Levels from the whole game, so that boards of all sizes are drawn.
                app.open_level(1 + count * (len(g.levels) - 1) // 120)
            # Draw the pipes one after the other: the last ones are left out if a key was pressed.
            pipe = list(g.solution.values())[count % len(g.solution)]
            for cell, handle in zip((pipe[0], *pipe, pipe[-1]), (app.on_press, *[app.on_drag] * len(pipe), app.on_release)):
                x, y = app.get_place(cell)
                app.on_move(SimpleNamespace(x=x, y=y))
                handle(SimpleNamespace(x=x, y=y))
            if count % 17 == 16:
                app.on_key(SimpleNamespace(keysym=keys[count // 17 % len(keys)], keycode=0))
            root.after(20, play, count + 1)
        else:
            root.destroy()

    root.after(500, play)
    return errors


def main():
    run_game(App, run_smoke_test, PROGRESS_FILE)


if __name__ == "__main__":
    main()
