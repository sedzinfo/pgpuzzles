"""Laser: a puzzle game of mirrors and beams, written with Python and tkinter.

A laser sends a beam across a grid. Click a mirror to turn it between / and \\: the beam reflects off
mirrors and stops at walls and at the edge. A level is cleared when every target is lit and no
beam reaches a dark cell. Later levels add fixed mirrors, dark cells, beam splitters, more lasers
and colored beams.

Run it with `python pglaser.py`. It needs only the Python standard library, and levels.txt in the
same folder. With `--smoke-test` it plays by itself for a few seconds and closes, as the build
workflow runs it.
"""

import ctypes
import functools
import json
import math
import re
import subprocess
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

LEVELS_FILE = Path(__file__).with_name("levels.txt")
PROGRESS_FILE = Path.home() / ".laser.json"

# The four directions of a beam, as steps on the grid: up, right, down and left.
DIRS = ((0, -1), (1, 0), (0, 1), (-1, 0))
ARROWS = "^>v<"

# What a mirror does to a beam. A / sends a beam that goes up to the right, one that goes right up,
# one that goes down to the left and one that goes left down. These are the new directions, in the
# order of DIRS. A \ is the other way round.
TURNS = {"/": (1, 0, 3, 2), "\\": (3, 2, 1, 0)}

# The pieces in levels.txt: . empty, # wall, x dark cell, / or \ a mirror that turns, !/ or !\ a fixed
# mirror, s/ or s\ a splitter, ^ > v < a laser with the direction of its beam, o a target. A laser
# and a target may end in r, g or b for a color. A beam without a color is called amber.
TOKEN = re.compile(r"![/\\]|s[/\\]|[\^>v<][rgb]?|o[rgb]?|[/\\.#x]")

# A level gives three stars. One goes out when the clicks exceed the fewest possible by each of
# these factors, and one for each hint. The last star always stays.
STAR_LIMITS = (1.2, 1.6)

# The layout in pixels at 100% size. The window scales it to suit the screen.
BOARD_WIDTH, BOARD_HEIGHT = 660, 600
INSET = 18
PAD = 22
GAP = 20
SIDE = 200
DESIGN_HEIGHT = 2 * PAD + BOARD_HEIGHT + 2 * INSET

# A cell is at most MAX_CELL wide. STRIP is the height under the grid for the message.
MAX_CELL = 84
STRIP = 50

# Animations, in seconds: a mirror turns in TURN_TIME.
TURN_TIME = 0.18
FRAME_MS = 15

THEMES = {
    "dark": {
        "page": "#1b1e28",
        "card": "#252a36",
        "shadow": "#13151c",
        "frame": "#4f5870",
        "board": "#0f1118",
        "line": "#323848",
        "keycap": "#343a49",
        "keyedge": "#1e222c",
        "track": "#3a4052",
        "knob": "#1b1e28",
        "text": "#eceef4",
        "muted": "#8a91a6",
        "accent": "#f5c542",
        "cell": "#181b26",
        "wall": "#4f5870",
        "wallline": "#3a4155",
        "shade": "#000000",
        "warn": "#ff3b3b",
        "laser": "#3a4052",
        "mirror": "#dfe6f5",
        "metal": "#7b86a3",
        "split": "#6fd3ff",
        "beams": {"w": "#ffcf4d", "r": "#ff4d5e", "g": "#3ee68c", "b": "#4aa8ff"},
        "glow": True,
    },
    "light": {
        "page": "#dfe3ec",
        "card": "#f7f8fb",
        "shadow": "#c6ccd9",
        "frame": "#8590a6",
        "board": "#ffffff",
        "line": "#e3e6ee",
        "keycap": "#e4e8f0",
        "keyedge": "#c9cfdb",
        "track": "#c3c9d6",
        "knob": "#ffffff",
        "text": "#1c2030",
        "muted": "#5f677c",
        "accent": "#d9480f",
        "cell": "#eef1f7",
        "wall": "#8590a6",
        "wallline": "#6c7690",
        "shade": "#1c2030",
        "warn": "#e0182d",
        "laser": "#5f677c",
        "mirror": "#ffffff",
        "metal": "#4a5368",
        "split": "#0a8fd0",
        "beams": {"w": "#e58a00", "r": "#d62839", "g": "#139a55", "b": "#2468e0"},
        "glow": False,
    },
}

TIPS = {
    "turn": "Click a mirror to turn it. Light every target.",
    "fixed": "A mirror with bolts is fixed: it cannot turn.",
    "dark": "A dark cell must stay dark: no beam may reach it.",
    "split": "A splitter lets the beam go on and reflects it too.",
    "lasers": "Every laser sends a beam of its own.",
    "color": "A colored target needs a beam of its color.",
    "lit": "A beam reaches a dark cell.",
    "erase": "Press E again to erase your stars and start again from level 1.",
}

CONTROLS = [
    (["Click"], "Turn a mirror"),
    (["U"], "Undo"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["←", "→"], "Other level"),
    (["L"], "Letters"),
    (["T"], "Theme"),
    (["E"], "Erase progress"),
    (["Esc"], "Quit"),
]

Level = namedtuple("Level", "width height cells fewest difficulty")
Trace = namedtuple("Trace", "segments lit dark reached asked")
Solution = namedtuple("Solution", "settings count nodes")


class SearchLimit(Exception):
    """The solver gave up: the board has too many settings to try."""


def mix_color(color, other, amount):
    """Returns color moved toward other: amount 0 gives color, 1 gives other."""
    start = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    end = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(a + (b - a) * amount):02x}" for a, b in zip(start, end))


def create_round_rect(canvas, x0, y0, x1, y1, radius, **options):
    """Draws a rectangle with rounded corners on a canvas and returns its id."""
    r = radius
    points = [
        x0 + r, y0, x0 + r, y0, x1 - r, y0, x1 - r, y0, x1, y0,
        x1, y0 + r, x1, y0 + r, x1, y1 - r, x1, y1 - r, x1, y1,
        x1 - r, y1, x1 - r, y1, x0 + r, y1, x0 + r, y1, x0, y1,
        x0, y1 - r, x0, y1 - r, x0, y0 + r, x0, y0 + r, x0, y0,
    ]
    return canvas.create_polygon(points, smooth=True, **options)


def create_star(canvas, x, y, radius, color, **options):
    """Draws a star with five points on a canvas and returns its id."""
    points = []
    for i in range(10):
        reach = radius * (0.5 if i % 2 else 1)
        points.append((x + reach * math.sin(math.pi * i / 5), y - reach * math.cos(math.pi * i / 5)))
    return canvas.create_polygon(
        points, fill=color, outline=color, width=max(1, radius * 0.2), joinstyle=tk.ROUND, **options
    )


def pick_font_family(root):
    """Returns the first of a few clean fonts that is installed."""
    installed = set(tkfont.families(root))
    for family in ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Ubuntu", "Cantarell", "DejaVu Sans"):
        if family in installed:
            return family
    return "Helvetica"


def get_system_theme():
    """Returns "light" or "dark", as Windows is set for apps, and "dark" elsewhere."""
    if sys.platform == "win32":
        try:
            import winreg

            path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                light, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if light else "dark"
        except OSError:
            pass
    return "dark"


def enable_dpi_awareness():
    """Asks Windows to draw the window at the screen's own resolution, so text is sharp."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def set_title_bar(root, dark):
    """Makes the title bar dark or light on Windows 10 and 11."""
    if sys.platform != "win32":
        return
    try:
        root.update_idletasks()
        hwnd = int(root.wm_frame(), 16)
        value = ctypes.c_int(1 if dark else 0)
        # DWMWA_USE_IMMERSIVE_DARK_MODE is 20, and was 19 before Windows 10 20H1.
        for attribute in (20, 19):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )
            if result == 0:
                break
    except (AttributeError, OSError, ValueError):
        pass


def get_monitor(root):
    """Returns the left, top, width and height of the monitor under the mouse pointer.

    Tk sees only the whole desktop, which on Linux with several monitors spans all of them, so
    there the monitors come from xrandr. Without it, the whole desktop counts as one monitor.
    """
    whole = (0, 0, root.winfo_screenwidth(), root.winfo_screenheight())
    if not sys.platform.startswith("linux"):
        return whole
    try:
        text = subprocess.run(
            ["xrandr", "--listactivemonitors"], capture_output=True, text=True, timeout=2
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return whole
    monitors = [
        (int(x), int(y), int(w), int(h))
        for w, h, x, y in re.findall(r"(\d+)/\d+x(\d+)/\d+\+(\d+)\+(\d+)", text)
    ]
    px, py = root.winfo_pointerxy()
    for x, y, w, h in monitors:
        if x <= px < x + w and y <= py < y + h:
            return (x, y, w, h)
    return monitors[0] if monitors else whole


def get_key(event):
    """Returns the name of the key that was pressed, such as "u" or "left".

    Windows numbers the letter keys by their Latin letters in every keyboard layout, so U also works
    while the key types another letter, as with a Greek layout.
    """
    if sys.platform == "win32" and ord("A") <= event.keycode <= ord("Z"):
        return chr(event.keycode).lower()
    return event.keysym.lower()


def load_progress(path):
    """Returns what the game saved in a file, or an empty dictionary if it can't be read.

    A level that is not a whole number, and stars that are not whole numbers from 1 to 3 by level, are
    left out, so that a damaged or hand-edited file can't stop the game from starting.
    """
    try:
        progress = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(progress, dict):
        return {}
    if type(progress.get("level")) is not int:
        progress.pop("level", None)
    stars = progress.get("stars")
    if not isinstance(stars, dict):
        progress.pop("stars", None)
    else:
        progress["stars"] = {key: value for key, value in stars.items()
                             if key.isdigit() and type(value) is int and 1 <= value <= 3}
    return progress


def get_text_color(color):
    """Returns black or white, whichever is easier to read on a color."""
    red, green, blue = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#000000" if 0.3 * red + 0.59 * green + 0.11 * blue > 140 else "#ffffff"


def split_row(row):
    """Returns the pieces of a row of levels.txt, or raises ValueError if it isn't written right."""
    tokens = TOKEN.findall(row)
    if "".join(tokens) != row:
        raise ValueError(f"not a row of pieces: {row}")
    return tokens


def read_level(line):
    """Returns a level from its line in levels.txt. The top of that file explains the format."""
    fewest, difficulty, *rows = line.split()
    rows = [split_row(row) for row in rows]
    if len({len(row) for row in rows}) != 1:
        raise ValueError(f"rows of different lengths: {line}")
    cells = tuple(token for row in rows for token in row)
    return Level(len(rows[0]), len(rows), cells, int(fewest), int(difficulty))


def read_levels(path=LEVELS_FILE):
    """Returns the levels of a file: one on each line, except for the lines that start with a #."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [read_level(line) for line in lines if line and not line.startswith("#")]


def write_level(level):
    """Returns the line of a level in levels.txt."""
    rows = ("".join(level.cells[y * level.width:(y + 1) * level.width]) for y in range(level.height))
    return " ".join([str(level.fewest), str(level.difficulty), *rows])


def is_turning(token):
    """Tells whether a piece is a mirror or a splitter that a click turns."""
    return token[0] != "!" and token[-1] in "/\\"


def turn_token(token):
    """Returns a mirror or splitter turned the other way."""
    return token[:-1] + ("\\" if token[-1] == "/" else "/")


def normalize_token(token):
    """Returns a piece as if every mirror that turns were a /, to compare boards by their pieces."""
    return token.replace("\\", "/") if is_turning(token) else token


def trace_beams(cells, width, unset=frozenset()):
    """Follows every beam from its laser. Returns what it found:

    segments: the lines of the beams, as (x0, y0, x1, y1, color) in half cells, so that the middle of
        the cell in column 2 and row 1 is (5, 3)
    lit: for each target, the colors of the beams that reach it
    dark: the dark cells that a beam reaches
    reached: every cell that a beam enters
    asked: the pieces in unset that a beam reached. Such a beam stops there: the solver doesn't
        know yet which way the piece is turned.

    A beam that comes to the same piece in the same direction again has been there before, so it
    stops: beams that go around in a loop don't make this run forever.
    """
    height = len(cells) // width
    queue = [(i, ARROWS.index(token[0]), token[1:] or "w") for i, token in enumerate(cells) if token[0] in ARROWS]
    seen, segments, lit, dark, reached, asked = set(), set(), {}, set(), set(), set()
    while queue:
        state = queue.pop()
        if state in seen:
            continue
        seen.add(state)
        index, direction, color = state
        x, y = index % width, index // width
        dx, dy = DIRS[direction]
        nx, ny = x + dx, y + dy
        edge = (2 * x + 1, 2 * y + 1, 2 * x + 1 + dx, 2 * y + 1 + dy, color)
        if not (0 <= nx < width and 0 <= ny < height):
            segments.add(edge)
            continue
        target = ny * width + nx
        token = cells[target]
        if token == "#" or token[0] in ARROWS:
            segments.add(edge)
            continue
        segments.add((2 * x + 1, 2 * y + 1, 2 * nx + 1, 2 * ny + 1, color))
        reached.add(target)
        if token == "x":
            dark.add(target)
        elif token[0] == "o":
            lit.setdefault(target, set()).add(color)
        elif token == ".":
            queue.append((target, direction, color))
        elif target in unset:
            asked.add(target)
        else:
            queue.append((target, TURNS[token[-1]][direction], color))
            if token[0] == "s":
                queue.append((target, direction, color))
    return Trace(segments, lit, dark, reached, asked)


@functools.lru_cache(maxsize=4096)
def get_trace(cells, width):
    """Returns trace_beams() of a board, and keeps it for the next time."""
    return trace_beams(cells, width)


def is_lit(token, colors):
    """Tells whether a target is lit by beams of these colors. A target without a color takes any."""
    return (token[1:] in colors) if token[1:] else bool(colors)


def get_lit_color(token, colors):
    """Returns the color of the beam that lights a target, or None if the target is not lit.

    A target without a color shows the first of the colors that reach it.
    """
    return (token[1:] or sorted(colors)[0]) if is_lit(token, colors) else None


def is_cleared(cells, trace):
    """Tells whether every target is lit and no beam reaches a dark cell."""
    return not trace.dark and all(
        is_lit(token, trace.lit.get(index, ())) for index, token in enumerate(cells) if token[0] == "o"
    )


def solve(cells, width, most=20000):
    """Tries the settings of the mirrors that turn, and returns a Solution of how many boards clear.

    This is a search that turns a mirror only when a beam reaches it. A beam that hasn't reached a
    mirror yet doesn't care how it is turned, so the search doesn't try it. It gives up on a branch
    when a beam reaches a dark cell. nodes is how many settings it tried: the difficulty of a
    level. A mirror that no beam reaches can be turned either way, which doubles the count. If
    there is just one way (count is 1), settings has it: the shape of each mirror, by its number.
    A search that goes beyond most settings raises SearchLimit.
    """
    turning = [index for index, token in enumerate(cells) if is_turning(token)]
    found = SimpleNamespace(nodes=0, count=0, settings=None)

    def search(settings):
        found.nodes += 1
        if found.nodes > most:
            raise SearchLimit
        board = list(cells)
        for index, shape in settings.items():
            board[index] = cells[index][:-1] + shape
        board = tuple(board)
        trace = trace_beams(board, width, frozenset(turning) - settings.keys())
        if trace.dark:
            return
        if trace.asked:
            index = min(trace.asked)
            for shape in "/\\":
                search({**settings, index: shape})
        elif is_cleared(board, trace):
            found.count += 2 ** (len(turning) - len(settings))
            if found.settings is None:
                found.settings = {index: board[index][-1] for index in turning}

    search({})
    return Solution(found.settings, found.count, found.nodes)


@functools.lru_cache(maxsize=None)
def get_solution(cells, width):
    """Returns the shape of every mirror that turns, by its number, in a way that clears the board."""
    return solve(cells, width, most=10**6).settings


class Game:
    """The rules: the pieces of a level, how the mirrors are turned and the clicks made."""

    def __init__(self, level=1, levels=None):
        self.levels = levels or read_levels()
        self.start(level)

    def start(self, level=None):
        """Starts a level, or the current one again."""
        if level is not None:
            self.level = level
        self.width, self.height, self.cells, self.fewest, _ = self.levels[self.level - 1]
        self.first = self.cells
        self.history = []
        self.clicks = 0
        self.hinted = set()

    def get_board(self):
        """Returns how far the level has come, for the progress file."""
        return {
            "start": list(self.first), "cells": list(self.cells), "history": [list(cells) for cells in self.history],
            "hinted": [list(cells) for cells in self.hinted], "clicks": self.clicks,
        }

    def resume(self, board):
        """Goes on from a board of get_board(). Returns whether it fits the level.

        A board from another level, or from this one before levels.txt changed, doesn't fit.
        """
        try:
            cells = tuple(board["cells"])
            history = [tuple(position) for position in board["history"]]
            hinted = {tuple(position) for position in board["hinted"]}
            clicks = int(board["clicks"])
            shape = [normalize_token(token) for token in self.first]
            fits = tuple(board["start"]) == self.first and all(
                len(position) == len(shape) and all(
                    isinstance(token, str) and normalize_token(token) == piece for token, piece in zip(position, shape)
                )
                for position in [cells, *history, *hinted]
            )
        except (KeyError, TypeError, ValueError):
            return False
        if not fits:
            return False
        self.cells, self.history, self.hinted, self.clicks = cells, history, hinted, clicks
        return True

    @property
    def trace(self):
        return get_trace(self.cells, self.width)

    @property
    def won(self):
        return is_cleared(self.cells, self.trace)

    @property
    def limits(self):
        """The most clicks for three stars and for two."""
        return [math.ceil(factor * self.fewest) for factor in STAR_LIMITS]

    @property
    def stars(self):
        return max(1, 3 - sum(self.clicks > limit for limit in self.limits) - len(self.hinted))

    def get_twists(self, level):
        """Returns what makes a level special: "fixed" mirrors, "dark" cells, "split"ters, more "lasers"
        than one, or "color"."""
        cells = self.levels[level - 1].cells
        return {
            name for name, found in (
                ("fixed", any(token[0] == "!" for token in cells)),
                ("dark", "x" in cells),
                ("split", any(token[0] == "s" for token in cells)),
                ("lasers", sum(token[0] in ARROWS for token in cells) > 1),
                ("color", any(token[0] in ARROWS + "o" and len(token) == 2 for token in cells)),
            ) if found
        }

    def get_news(self):
        """Returns the twists of this level that no level before it has."""
        return self.get_twists(self.level).difference(*map(self.get_twists, range(1, self.level)))

    def click(self, index):
        """Turns the mirror in a cell. Returns what happened, or None if nothing turns there."""
        token = self.cells[index]
        if not is_turning(token) or self.won:
            return None
        self.history.append(self.cells)
        self.cells = self.cells[:index] + (turn_token(token),) + self.cells[index + 1:]
        self.clicks += 1
        return SimpleNamespace(index=index, before=token, after=self.cells[index], cleared=self.won)

    def undo(self):
        """Takes back the last click, which still counts."""
        if self.history and not self.won:
            self.cells = self.history.pop()

    def hint(self):
        """Returns the number of a mirror that is turned the wrong way, or None. It costs a star.

        A mirror that a beam reaches comes first, because turning it changes what you see.
        """
        if self.won:
            return None
        solution = get_solution(self.first, self.width)
        if not solution:
            return None
        wrong = [index for index, shape in solution.items() if self.cells[index][-1] != shape]
        if not wrong:
            return None
        # Asking again about the same position is free.
        self.hinted.add(self.cells)
        return min(wrong, key=lambda index: (index not in self.trace.reached, index))

    def next_level(self):
        """Starts the next level if this one is cleared. After the last level comes the first."""
        if self.won:
            self.start(self.level % len(self.levels) + 1)


class App:
    """The window: draws the game and passes the clicks and keys to it."""

    def __init__(self, root, progress_file=None):
        self.root = root
        self.progress_file = progress_file
        self.progress = load_progress(progress_file) if progress_file else {}
        self.game = Game()
        level = self.progress.get("level")
        if level in range(1, len(self.game.levels) + 1):
            self.game.start(level)
            self.game.resume(self.progress.get("board"))
        theme = self.progress.get("theme")
        self.theme = theme if theme in list(THEMES) else get_system_theme()
        self.letters = bool(self.progress.get("letters"))
        self.animation_id = None
        # Size the window to about two thirds of the screen height, never larger than fits.
        screen_left, screen_top, screen_width, screen_height = get_monitor(root)
        dpi = root.winfo_fpixels("1i") / 96 if sys.platform == "win32" else 1.0
        design_width = 2 * PAD + SIDE + GAP + BOARD_WIDTH + 2 * INSET
        largest = min(
            (screen_height - 90 * dpi) / DESIGN_HEIGHT, (screen_width - 40 * dpi) / design_width
        )
        self.u = max(0.6, min(largest, max(dpi, 0.7 * screen_height / DESIGN_HEIGHT)))
        self.make_layout()
        self.make_fonts()
        root.title("Laser")
        root.resizable(False, False)
        left = screen_left + max(0, (screen_width - self.width) // 2)
        top = screen_top + max(0, (screen_height - self.height - round(80 * dpi)) // 2)
        root.geometry(f"+{left}+{top}")
        self.canvas = tk.Canvas(
            root, width=self.width, height=self.height, highlightthickness=0, borderwidth=0
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_move)
        root.bind("<Key>", self.on_key)
        self.reset_board()
        self.apply_theme()

    def scale(self, value):
        """Returns a length of the layout at 100% size in pixels of this window."""
        return round(value * self.u)

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        s = self.scale
        left, pad = s(PAD), s(PAD)
        right = left + s(SIDE)
        board_left = right + s(GAP)
        self.card_box = (
            board_left, pad, board_left + s(BOARD_WIDTH + 2 * INSET), pad + s(BOARD_HEIGHT + 2 * INSET)
        )
        bottom = self.card_box[3]
        self.width = self.card_box[2] + pad
        self.height = bottom + pad
        self.title_xy = (left, pad)
        self.level_box = (left, pad + s(86), right, pad + s(246))
        self.keys_box = (left, pad + s(262), right, pad + s(566))
        self.switch_box = (left, bottom - s(54), right, bottom)

    def make_fonts(self):
        family = pick_font_family(self.root)

        def font(size, weight="normal"):
            # A negative size is in pixels, so text scales with the rest of the window.
            return tkfont.Font(root=self.root, family=family, size=-self.scale(size), weight=weight)

        self.fonts = {
            "title": font(26, "bold"),
            "label": font(11, "bold"),
            "big": font(30, "bold"),
            "value": font(22, "bold"),
            "body": font(13),
            "small": font(12),
            "key": font(11, "bold"),
            "mark": font(15, "bold"),
            "overlay": font(26, "bold"),
        }

    def place_board(self):
        """Works out how big the cells are and where the grid goes in the card."""
        g, s = self.game, self.scale
        left, top, right, _ = self.card_box
        area = s(BOARD_HEIGHT - STRIP)
        self.cell = min(s(BOARD_WIDTH) / g.width, area / g.height, s(MAX_CELL))
        self.grid_left = (left + right) / 2 - g.width * self.cell / 2
        self.grid_top = top + s(INSET) + (area - g.height * self.cell) / 2

    def get_center(self, index):
        """Returns the middle of a cell in the window."""
        g = self.game
        return (
            self.grid_left + (index % g.width + 0.5) * self.cell,
            self.grid_top + (index // g.width + 0.5) * self.cell,
        )

    def get_cell(self, x, y):
        """Returns the number of the cell at a point of the window, or None."""
        g = self.game
        column = math.floor((x - self.grid_left) / self.cell)
        row = math.floor((y - self.grid_top) / self.cell)
        return row * g.width + column if 0 <= column < g.width and 0 <= row < g.height else None

    def remember(self, **values):
        """Keeps values for the next time the game starts."""
        self.progress.update(values)
        if self.progress_file is not None:
            try:
                self.progress_file.write_text(json.dumps(self.progress), encoding="utf-8")
            except OSError:
                pass

    def save_board(self):
        """Keeps the level and how far it has come, to go on from there the next time."""
        self.remember(level=self.game.level, board=self.game.get_board())

    def erase_progress(self):
        """Forgets the best stars and starts again from the first level. The theme and the letters stay."""
        self.progress.pop("stars", None)
        self.open_level(1)

    def apply_theme(self):
        self.colors = THEMES[self.theme]
        self.root.configure(bg=self.colors["page"])
        self.canvas.configure(bg=self.colors["page"])
        set_title_bar(self.root, self.theme == "dark")
        self.draw_static()
        self.draw()

    def toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        self.remember(theme=self.theme)
        self.apply_theme()

    def reset_board(self):
        """Forgets what was going on with the board before: another level or another try starts."""
        self.turns = {}
        self.hover = None
        self.marked = None
        self.place_board()
        news = sorted(self.game.get_news())
        self.message = TIPS["turn"] if self.game.level == 1 else TIPS[news[0]] if news else ""

    def open_level(self, level=None):
        """Shows a level, or the current one from its start."""
        if level is None or level in range(1, len(self.game.levels) + 1):
            self.game.start(level)
            self.save_board()
            self.reset_board()
            self.draw_static()
            self.draw()

    def on_move(self, event):
        index = None if self.game.won else self.get_cell(event.x, event.y)
        hover = index if index is not None and is_turning(self.game.cells[index]) else None
        on_switch = "switch" in self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if hover is not None or on_switch else "")
        if hover != self.hover:
            self.hover = hover
            self.draw_board()

    def on_click(self, event):
        self.cancel_erase()
        if "switch" in self.canvas.gettags("current"):
            self.toggle_theme()
        elif self.game.won:
            self.next_level()
        else:
            self.choose(self.get_cell(event.x, event.y))

    def on_key(self, event):
        g = self.game
        key = get_key(event)
        if key != "e":
            self.cancel_erase()
        if key == "escape":
            self.root.destroy()
        elif key == "t":
            self.toggle_theme()
        elif key == "l":
            self.letters = not self.letters
            self.remember(letters=self.letters)
            self.draw()
        elif key == "e":
            # The first E asks, under the board. Another E while the question shows erases.
            if self.message == TIPS["erase"]:
                self.erase_progress()
            else:
                self.message = TIPS["erase"]
                self.draw_numbers()
        elif key == "r":
            self.open_level()
        elif key in ("left", "right"):
            self.open_level(g.level + (1 if key == "right" else -1))
        elif g.won:
            if key in ("space", "return", "kp_enter"):
                self.next_level()
        elif key in ("u", "backspace"):
            g.undo()
            self.save_board()
            self.turns, self.marked, self.message = {}, None, ""
            self.draw()
        elif key == "h":
            self.show_hint()

    def cancel_erase(self):
        """Takes back the question about erasing the progress: anything but a second E answers no."""
        if self.message == TIPS["erase"]:
            self.message = ""
            self.draw_numbers()

    def next_level(self):
        if not self.turns:
            self.game.next_level()
            self.open_level(self.game.level)

    def show_hint(self):
        """Marks a mirror that is turned the wrong way."""
        self.marked = self.game.hint()
        self.save_board()
        self.message = ""
        self.draw()

    def choose(self, index):
        """Handles a click on a cell, or beside the grid if index is None."""
        g = self.game
        self.message = ""
        self.marked = None
        if index is not None:
            before = g.cells[index]
            turned = g.click(index)
            if turned is not None:
                self.save_board()
                self.turns[index] = (time.perf_counter(), before)
                if g.won:
                    best = dict(self.progress.get("stars", {}))
                    level = str(g.level)
                    best[level] = max(g.stars, best.get(level, 0))
                    self.remember(stars=best)
            elif before[0] == "!":
                self.message = TIPS["fixed"]
        self.draw_numbers()
        self.animate()

    def animate(self):
        """Draws the board again and again while a mirror turns."""
        if self.animation_id is not None:
            self.root.after_cancel(self.animation_id)
            self.animation_id = None
        now = time.perf_counter()
        self.turns = {index: turn for index, turn in self.turns.items() if now < turn[0] + TURN_TIME}
        self.draw_board(now)
        if self.turns:
            self.animation_id = self.root.after(FRAME_MS, self.animate)
        elif self.game.won:
            self.draw_overlay()

    def draw_static(self):
        """Draws what changes only with the theme or the level: the board, the cards and the labels."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        c.delete("all")

        # The board: a card with a square for each cell.
        x0, y0, x1, y1 = self.card_box
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(16), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(16), fill=k["board"], outline=k["frame"], width=max(1, s(1.5)))
        g, half = self.game, self.cell * 0.48
        for index in range(len(g.cells)):
            x, y = self.get_center(index)
            create_round_rect(c, x - half, y - half, x + half, y + half, self.cell * 0.12, fill=k["cell"], outline="")

        x, y = self.title_xy
        c.create_text(x, y - s(2), text="LASER", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="MIRRORS", fill=k["accent"], font=f["title"], anchor="nw")

        for box, label in ((self.level_box, "LEVEL"), (self.keys_box, "CONTROLS")):
            self.draw_card(box)
            c.create_text(
                box[0] + s(16), box[1] + s(16), text=label, fill=k["muted"], font=f["label"], anchor="nw"
            )

        x0, y0, x1, y1 = self.level_box
        c.create_line(x0 + s(16), y0 + s(90), x1 - s(16), y0 + s(90), fill=k["line"], width=max(1, s(1)))
        c.create_text(x0 + s(16), y0 + s(104), text="CLICKS", fill=k["muted"], font=f["label"], anchor="nw")

        # The keys, drawn as keycaps.
        x0, y0, x1, y1 = self.keys_box
        y = y0 + s(52)
        for keys, action in CONTROLS:
            x = x0 + s(16)
            for key in keys:
                width = max(s(22), f["key"].measure(key) + s(12))
                create_round_rect(c, x, y - s(9), x + width, y + s(13), s(5), fill=k["keyedge"], outline="")
                create_round_rect(c, x, y - s(11), x + width, y + s(11), s(5), fill=k["keycap"], outline="")
                c.create_text(x + width / 2, y, text=key, fill=k["text"], font=f["key"])
                x += width + s(4)
            c.create_text(x0 + s(76), y, text=action, fill=k["muted"], font=f["small"], anchor="w")
            y += s(28)

        # The theme switch: the whole card is clickable.
        x0, y0, x1, y1 = self.switch_box
        self.draw_card(self.switch_box, tags="switch")
        middle_y = (y0 + y1) // 2
        c.create_text(
            x0 + s(16), middle_y, text="Dark mode", fill=k["text"], font=f["body"], anchor="w", tags="switch"
        )
        dark = self.theme == "dark"
        track1 = x1 - s(16)
        track0 = track1 - s(44)
        create_round_rect(
            c, track0, middle_y - s(12), track1, middle_y + s(12), s(12),
            fill=k["muted"] if dark else k["track"], outline="", tags="switch",
        )
        knob = track1 - s(12) if dark else track0 + s(12)
        c.create_oval(
            knob - s(9), middle_y - s(9), knob + s(9), middle_y + s(9),
            fill=k["knob"], outline="", tags="switch",
        )

    def draw_card(self, box, tags=()):
        """Draws a card: a rounded panel with a soft shadow below it."""
        x0, y0, x1, y1 = box
        s = self.scale
        create_round_rect(self.canvas, x0, y0 + s(3), x1, y1 + s(3), s(12), fill=self.colors["shadow"], outline="", tags=tags)
        create_round_rect(self.canvas, x0, y0, x1, y1, s(12), fill=self.colors["card"], outline="", tags=tags)

    def draw(self):
        """Draws what changes as the game goes on: the board, the numbers and the messages."""
        self.canvas.delete("overlay")
        self.draw_board()
        self.draw_numbers()
        self.animate()

    def draw_board(self, now=None):
        """Draws the beams and the pieces on the grid."""
        c, g = self.canvas, self.game
        now = now or time.perf_counter()
        c.delete("board")
        trace = g.trace
        self.draw_beams(trace)
        for index, token in enumerate(g.cells):
            x, y = self.get_center(index)
            if token == "#":
                self.draw_wall(x, y)
            elif token == "x":
                self.draw_shade(x, y, index in trace.dark)
            elif token[0] in ARROWS:
                self.draw_laser(x, y, token)
            elif token[0] == "o":
                self.draw_target(x, y, token, trace.lit.get(index, ()))
            elif token != ".":
                self.draw_mirror(x, y, token, self.get_angle(index, token, now), index)
        if self.marked is not None:
            x, y = self.get_center(self.marked)
            half = self.cell * 0.49
            create_round_rect(
                c, x - half, y - half, x + half, y + half, self.cell * 0.14,
                fill="", outline=self.colors["accent"], width=max(2, self.cell * 0.06), tags="board",
            )
        c.tag_raise("overlay")

    def get_angle(self, index, token, now):
        """Returns the angle of a mirror in radians: a / is turned -45 degrees, a \\ 45 degrees.

        A mirror that has just been clicked turns on from where it was, a quarter turn clockwise.
        """
        angle = -math.pi / 4 if token[-1] == "/" else math.pi / 4
        if index in self.turns:
            start, before = self.turns[index]
            old = -math.pi / 4 if before[-1] == "/" else math.pi / 4
            return old + math.pi / 2 * ease((now - start) / TURN_TIME)
        return angle

    def draw_beams(self, trace):
        """Draws the beams. In the dark theme they glow: wide faint lines below a thin bright one."""
        c, k, g = self.canvas, self.colors, self.game
        # Each layer: its width in cells, how far its color goes to the board, to white and to black.
        if k["glow"]:
            layers = ((0.34, 0.82, 0, 0), (0.2, 0.55, 0, 0), (0.07, 0, 0.7, 0))
        else:
            layers = ((0.15, 0, 0, 0.4), (0.085, 0, 0.15, 0))
        for width, fade, white, black in layers:
            for x0, y0, x1, y1, color in sorted(trace.segments):
                color = k["beams"][color]
                color = mix_color(mix_color(mix_color(color, k["board"], fade), "#ffffff", white), "#000000", black)
                # A beam that leaves the grid stops flat on its edge. Elsewhere the round ends join the
                # parts of a beam, and pieces cover them.
                out = x1 in (0, 2 * g.width) or y1 in (0, 2 * g.height)
                c.create_line(
                    self.grid_left + x0 * self.cell / 2, self.grid_top + y0 * self.cell / 2,
                    self.grid_left + x1 * self.cell / 2, self.grid_top + y1 * self.cell / 2,
                    fill=color, width=width * self.cell, capstyle=tk.BUTT if out else tk.ROUND, tags="board",
                )

    def draw_wall(self, x, y):
        """Draws a wall: a block of bricks."""
        c, k, size = self.canvas, self.colors, self.cell
        half = size * 0.44
        create_round_rect(c, x - half, y - half, x + half, y + half, size * 0.08, fill=k["wall"], outline="", tags="board")
        for row in (-0.15, 0.15):
            c.create_line(x - half, y + row * size, x + half, y + row * size, fill=k["wallline"], width=max(1, size * 0.03), tags="board")
        for row, column in ((-0.3, 0), (0, -0.2), (0, 0.2), (0.3, 0)):
            c.create_line(
                x + column * size, y + row * size - 0.15 * size, x + column * size, y + row * size + 0.15 * size,
                fill=k["wallline"], width=max(1, size * 0.03), tags="board",
            )

    def draw_shade(self, x, y, lit):
        """Draws a dark cell: a black square with a crossed-out circle, red if a beam reaches it."""
        c, k, size = self.canvas, self.colors, self.cell
        half = size * 0.44
        edge = k["warn"] if lit else k["muted"]
        create_round_rect(
            c, x - half, y - half, x + half, y + half, size * 0.08,
            fill=mix_color(k["shade"], k["warn"], 0.45) if lit else k["shade"], outline=edge, width=max(1, size * 0.04),
            tags="board",
        )
        r = size * 0.22
        c.create_oval(x - r, y - r, x + r, y + r, outline=edge, width=max(2, size * 0.05), tags="board")
        d = r * 0.707
        c.create_line(x - d, y + d, x + d, y - d, fill=edge, width=max(2, size * 0.05), tags="board")

    def draw_laser(self, x, y, token):
        """Draws a laser: a box with a nozzle that points the way of its beam."""
        c, k, size = self.canvas, self.colors, self.cell
        color = k["beams"][token[1:] or "w"]
        dx, dy = DIRS[ARROWS.index(token[0])]
        half = size * 0.27
        create_round_rect(
            c, x - half, y - half, x + half, y + half, size * 0.07, fill=k["laser"], outline=k["frame"],
            width=max(1, size * 0.03), tags="board",
        )
        # The nozzle is a triangle on the side of the beam.
        base, tip, wide = 0.22 * size, 0.46 * size, 0.15 * size
        points = [(x + dx * tip, y + dy * tip), (x + dx * base - dy * wide, y + dy * base + dx * wide),
                  (x + dx * base + dy * wide, y + dy * base - dx * wide)]
        c.create_polygon(points, fill=color, outline=color, width=max(1, size * 0.03), joinstyle=tk.ROUND, tags="board")
        r = size * 0.09
        c.create_oval(x - r, y - r, x + r, y + r, fill=color, outline="", tags="board")
        if self.letters and token[1:]:
            # The letter sits behind the laser, outside its box, so the dot and the nozzle stay free.
            c.create_text(x - dx * size * 0.4, y - dy * size * 0.4, text=token[1:].upper(),
                          fill=k["text"], font=self.fonts["mark"], tags="board")

    def draw_target(self, x, y, token, colors):
        """Draws a target: rings, filled and glowing in the color of the beam when it is lit."""
        c, k, size = self.canvas, self.colors, self.cell
        wanted = token[1:] or "w"
        lit = get_lit_color(token, colors)
        if lit:
            shown = k["beams"][lit]
            if k["glow"]:
                r = size * 0.43
                c.create_oval(x - r, y - r, x + r, y + r, fill=mix_color(shown, k["board"], 0.78), outline="", tags="board")
            r = size * 0.3
            c.create_oval(x - r, y - r, x + r, y + r, fill=shown, outline=mix_color(shown, "#000000", 0.3), width=max(2, size * 0.04), tags="board")
            r = size * 0.13
            c.create_oval(x - r, y - r, x + r, y + r, fill=mix_color(shown, "#ffffff", 0.7), outline="", tags="board")
        else:
            ring = k["beams"][wanted] if token[1:] else k["muted"]
            r = size * 0.3
            c.create_oval(x - r, y - r, x + r, y + r, fill=k["board"], outline=ring, width=max(2, size * 0.06), tags="board")
            r = size * 0.13
            c.create_oval(x - r, y - r, x + r, y + r, fill="", outline=ring, width=max(2, size * 0.05), tags="board")
            if colors:
                # A beam of another color reaches it: a cross in that color shows it doesn't count.
                d = size * 0.1
                for sign in (-1, 1):
                    c.create_line(
                        x - d, y - sign * d, x + d, y + sign * d, fill=k["beams"][sorted(colors)[0]],
                        width=max(2, size * 0.06), capstyle=tk.ROUND, tags="board",
                    )
        if self.letters and token[1:]:
            c.create_text(x, y + size * 0.4, text=token[1:].upper(), fill=k["text"], font=self.fonts["mark"], tags="board")

    def draw_mirror(self, x, y, token, angle, index):
        """Draws a mirror, fixed mirror or splitter as a line turned by an angle."""
        c, k, size = self.canvas, self.colors, self.cell
        reach = size * 0.42
        dx, dy = math.cos(angle) * reach, math.sin(angle) * reach
        ends = (x - dx, y - dy, x + dx, y + dy)
        if token[0] == "s":
            # A splitter is glass: a faint strip with a dashed line along it.
            c.create_line(*ends, fill=mix_color(k["split"], k["board"], 0.7), width=size * 0.17, capstyle=tk.ROUND, tags="board")
            dash = (max(2, round(size * 0.12)), max(2, round(size * 0.07)))
            c.create_line(*ends, fill=k["split"], width=size * 0.08, dash=dash, tags="board")
        else:
            c.create_line(*ends, fill=k["metal"], width=size * 0.15, capstyle=tk.ROUND, tags="board")
            c.create_line(*ends, fill=k["mirror"], width=size * 0.07, capstyle=tk.ROUND, tags="board")
        if token[0] == "!":
            # Bolts at both ends show that it is fixed.
            for sign in (-1, 1):
                r = size * 0.055
                bx, by = x + sign * dx, y + sign * dy
                c.create_oval(bx - r, by - r, bx + r, by + r, fill=k["metal"], outline=k["mirror"], width=max(1, size * 0.02), tags="board")
        else:
            # A hub in the middle shows that a click turns it.
            r = size * (0.14 if index == self.hover else 0.11)
            rim = k["accent"] if index == self.hover else k["metal"]
            c.create_oval(x - r, y - r, x + r, y + r, fill=k["knob"] if self.theme == "dark" else k["mirror"], outline=rim, width=max(2, size * 0.045), tags="board")

    def draw_stars(self, x, y, radius, count, tag):
        """Draws three stars next to each other, with their middle at x. The first count are lit."""
        for star in range(3):
            color = self.colors["accent"] if star < count else self.colors["track"]
            create_star(self.canvas, x + (star - 1) * 2.4 * radius, y, radius, color, tags=tag)

    def draw_numbers(self):
        """Draws the numbers of the side cards and the message under the grid."""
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
        # After the slash: the most clicks for the stars that are still lit. The last one always stays.
        limit = next((f" / {limit}" for limit in g.limits if g.clicks <= limit and g.stars > 1), "")
        c.create_text(
            x0 + s(16), y0 + s(124), text=f"{g.clicks}{limit}", fill=k["text"], font=f["value"],
            anchor="nw", tags="numbers",
        )
        message = self.message
        if not message and g.trace.dark:
            message = TIPS["lit"]
        x0, _, x1, y1 = self.card_box
        c.create_text(
            (x0 + x1) / 2, y1 - s(26), text=message, fill=k["warn"] if message == TIPS["lit"] else k["text"],
            font=f["body"], tags="numbers",
        )

    def draw_overlay(self):
        """Draws a card in the middle of the board when a level is cleared."""
        c, g, k, f, s = self.canvas, self.game, self.colors, self.fonts, self.scale
        c.delete("overlay")
        x0, y0, x1, y1 = self.card_box
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        half_w = s(150)
        half_h = s(70)
        create_round_rect(
            c, cx - half_w, cy - half_h + s(4), cx + half_w, cy + half_h + s(4), s(14),
            fill=k["shadow"], outline="", tags="overlay",
        )
        create_round_rect(
            c, cx - half_w, cy - half_h, cx + half_w, cy + half_h, s(14),
            fill=k["card"], outline=k["frame"], width=max(1, s(1.5)), tags="overlay",
        )
        top = cy - half_h
        c.create_text(cx, top + s(34), text=f"Level {g.level} cleared", fill=k["text"], font=f["overlay"], tags="overlay")
        self.draw_stars(cx, top + s(77), s(13), g.stars, "overlay")
        last = g.level == len(g.levels)
        hint = "That was the last level. Click for the first" if last else "Click for the next level"
        c.create_text(cx, cy + half_h - s(22), text=hint, fill=k["muted"], font=f["small"], tags="overlay")


def ease(amount):
    """Returns an amount from 0 to 1 that starts and ends slowly, for movements."""
    amount = min(max(amount, 0), 1)
    return amount * amount * (3 - 2 * amount)


def run_smoke_test(root, app):
    """Plays by itself for a few seconds, then closes; returns the errors met."""
    errors = []

    def report(kind, error, trace):
        errors.append(error)
        root.destroy()

    root.report_callback_exception = report
    keys = ["h", "t", "l", "u", "r", "e", "t", "right", "left", "l"]

    def press(count=0):
        if count < 300:
            if count % 60 == 0:
                # Levels from the whole game, so that every kind of piece is drawn.
                app.open_level(1 + count * len(app.game.levels) // 300)
            index = app.game.hint()
            if index is not None:
                x, y = app.get_center(index)
                app.on_move(SimpleNamespace(x=x, y=y))
                app.on_click(SimpleNamespace(x=x, y=y))
            if count % 17 == 0:
                app.on_key(SimpleNamespace(keysym=keys[count // 17 % len(keys)], keycode=0))
            root.after(15, press, count + 1)
        else:
            root.destroy()

    root.after(500, press)
    root.after(30000, root.destroy)
    return errors


def main():
    # The build workflow starts the .exe with --smoke-test: any error makes the exit code 1.
    smoke_test = "--smoke-test" in sys.argv
    enable_dpi_awareness()
    try:
        root = tk.Tk()
        app = App(root, None if smoke_test else PROGRESS_FILE)
        errors = run_smoke_test(root, app) if smoke_test else []
        root.mainloop()
    except Exception:
        if smoke_test:
            sys.exit(1)
        raise
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
