"""Slide Out: a puzzle game of sliding blocks, written with Python and tkinter.

Blocks 2 or 3 cells long lie on a board with an exit in its right wall. Each one slides only along
its length, as far as the free cells let it. Slide them out of the way until the key block, the red
one, can leave through the exit. Drag a block to move it, or click it and use the arrow keys. A
move is one block sliding any distance.

Run it with `python pgslideout.py`. It needs only the Python standard library, and levels.txt in
the same folder. With `--smoke-test` it plays by itself for a few seconds and closes, as the build
workflow runs it.
"""

import ctypes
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
PROGRESS_FILE = Path.home() / ".slideout.json"

# A level gives three stars. One goes out when the moves exceed the fewest possible by each of
# these factors, and one for each hint. The last star always stays.
STAR_LIMITS = (1.2, 1.6)

# The layout in pixels at 100% size. The window scales it to suit the screen. The grid of the
# board is GRID wide and high, whatever the number of cells.
BOARD_WIDTH, BOARD_HEIGHT = 600, 600
INSET = 18
PAD = 22
GAP = 20
SIDE = 200
GRID = 520
DESIGN_HEIGHT = 2 * PAD + BOARD_HEIGHT + 2 * INSET

# Animations, in seconds: a block glides to its place in GLIDE_TIME, and the key block leaves
# the board in EXIT_TIME.
GLIDE_TIME = 0.12
EXIT_TIME = 0.5
FRAME_MS = 15

# How far in pixels the pointer must travel before a press on a block counts as a drag.
DRAG_START = 5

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
        "wall": "#4a5268",
        "stone": "#626c86",
    },
    "light": {
        "page": "#dfe3ec",
        "card": "#f7f8fb",
        "shadow": "#c6ccd9",
        "frame": "#8590a6",
        "board": "#ffffff",
        "line": "#d3d8e3",
        "keycap": "#e4e8f0",
        "keyedge": "#c9cfdb",
        "track": "#c3c9d6",
        "knob": "#ffffff",
        "text": "#1c2030",
        "muted": "#5f677c",
        "accent": "#d9480f",
        "wall": "#9aa3b8",
        "stone": "#7b859c",
    },
}

# The colors of the blocks, in the order in which they are given out. The key block has its own.
BLOCKS = ("#3f8fd6", "#2fa174", "#9272d4", "#d2a21a", "#2fa3a8", "#c0699a", "#7886a0", "#5f9e3a")
KEY = "#e5383b"

TIPS = {
    "drag": "Drag a block along its length, or click it and use the arrow keys.",
    "key": "Slide the red block out through the exit.",
    "walls": "Gray walls never move.",
    "large": "This board is 7 × 7: more room, more blocks.",
    "erase": "Press E again to erase your stars and start again from level 1.",
}

CONTROLS = [
    (["Drag"], "Slide a block"),
    (["Click"], "Choose a block"),
    (["U"], "Undo"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["←", "→"], "Other level"),
    (["T"], "Theme"),
    (["E"], "Erase progress"),
    (["Esc"], "Quit"),
]

# A block lies along a row (horizontal) or a column, which is its line. It is length cells long and
# starts at the cell start of that line. The first block of a level is the key block.
Block = namedtuple("Block", "horizontal length line start")
Level = namedtuple("Level", "size blocks walls fewest visited")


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



def get_cells(block, start=None):
    """Returns the (row, column) cells that a block covers, at its own start or at another one."""
    start = block.start if start is None else start
    return [
        (block.line, start + k) if block.horizontal else (start + k, block.line) for k in range(block.length)
    ]


def read_board(text):
    """Returns the size, the blocks and the walls of a board that is written as in levels.txt.

    The rows are separated by /. A dot is an empty cell, # a wall, K the key block and a letter
    any other block.
    """
    rows = text.split("/")
    places = {}
    walls = []
    for row, line in enumerate(rows):
        for column, letter in enumerate(line):
            if letter == "#":
                walls.append((row, column))
            elif letter != ".":
                places.setdefault(letter, []).append((row, column))
    blocks = []
    for letter in sorted(places, key=lambda letter: (letter != "K", letter)):
        cells = places[letter]
        horizontal = cells[0][0] == cells[-1][0]
        blocks.append(Block(horizontal, len(cells), cells[0][0] if horizontal else cells[0][1], cells[0][1] if horizontal else cells[0][0]))
    return len(rows), tuple(blocks), tuple(walls)


def read_level(line):
    """Returns a level from its line in levels.txt. The top of that file explains the format."""
    fewest, visited, board = line.split()
    size, blocks, walls = read_board(board)
    return Level(size, blocks, walls, int(fewest), int(visited))


def read_levels(path=LEVELS_FILE):
    """Returns the levels of a file: one on each line, except for the lines that start with a #."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [read_level(line) for line in lines if line and not line.startswith("#")]


def is_valid(size, blocks, walls, positions):
    """Tells whether blocks at these positions lie on the board, on free cells, none over another."""
    if len(positions) != len(blocks):
        return False
    used = set(walls)
    for block, start in zip(blocks, positions):
        if not isinstance(start, int) or not 0 <= start <= size - block.length:
            return False
        cells = get_cells(block, start)
        if used.intersection(cells):
            return False
        used.update(cells)
    return True


def find_range(size, blocks, walls, positions, index):
    """Returns the lowest and highest start that a block can slide to from where it is."""
    block = blocks[index]
    used = set(walls)
    for other, (shape, start) in enumerate(zip(blocks, positions)):
        if other != index:
            used.update(get_cells(shape, start))
    low = high = positions[index]
    while low > 0 and not used.intersection(get_cells(block, low - 1)[:1]):
        low -= 1
    while high < size - block.length and not used.intersection(get_cells(block, high + 1)[-1:]):
        high += 1
    return low, high


def make_masks(size, blocks, walls):
    """Returns the cells of every block at every start, and those of the walls, as bits of numbers."""
    wall = 0
    for row, column in walls:
        wall |= 1 << row * size + column
    masks = []
    for block in blocks:
        masks.append([
            sum(1 << row * size + column for row, column in get_cells(block, start))
            for start in range(size - block.length + 1)
        ])
    return masks, wall


def solve(size, blocks, walls, positions=None, most=None):
    """Returns the moves that take the key block out, and how many positions the search found.

    This is a breadth-first search, so the moves are the fewest possible. A move is a pair of the
    number of a block and the start it slides to. If there is no way out, or the search has found
    more than most positions, the moves are None.
    """
    masks, wall = make_masks(size, blocks, walls)
    positions = tuple(block.start for block in blocks) if positions is None else tuple(positions)
    goal = size - blocks[0].length
    if positions[0] == goal:
        return [], 1
    taken = wall
    for mask, start in zip(masks, positions):
        taken |= mask[start]
    parents = {positions: None}
    queue = [(positions, taken)]
    for state, taken in queue:
        for index, mask in enumerate(masks):
            start = state[index]
            others = taken ^ mask[start]
            for step in (-1, 1):
                place = start + step
                while 0 <= place < len(mask) and not mask[place] & others:
                    child = state[:index] + (place,) + state[index + 1:]
                    if child not in parents:
                        parents[child] = (state, index, place)
                        if index == 0 and place == goal:
                            moves = []
                            while parents[child]:
                                child, number, end = parents[child]
                                moves.append((number, end))
                            return moves[::-1], len(parents)
                        queue.append((child, others | mask[place]))
                    place += step
        if most is not None and len(parents) > most:
            return None, len(parents)
    return None, len(parents)


class Game:
    """The rules: the blocks of a level, where they are and the moves made."""

    def __init__(self, level=1, levels=None):
        self.levels = levels or read_levels()
        self.start(level)

    def start(self, level=None):
        """Starts a level, or the current one again."""
        if level is not None:
            self.level = level
        self.size, self.blocks, self.walls, self.fewest, _ = self.levels[self.level - 1]
        self.positions = tuple(block.start for block in self.blocks)
        self.history = []
        self.moves = 0
        self.hinted = set()
        self.plan = []
        self.last = None

    def get_board(self):
        """Returns how far the level has come, in lists and numbers that JSON can save."""
        return {
            "start": [block.start for block in self.levels[self.level - 1].blocks],
            "positions": list(self.positions),
            "history": [list(positions) for positions in self.history],
            "moves": self.moves,
            "hinted": [list(positions) for positions in self.hinted],
        }

    def resume(self, board):
        """Goes on with the level where a board from get_board() left it. Returns whether it could.

        A board from another level, or from this one before levels.txt changed, doesn't fit.
        """
        level = self.levels[self.level - 1]
        try:
            positions = tuple(board["positions"])
            history = [tuple(position) for position in board["history"]]
            hinted = {tuple(position) for position in board["hinted"]}
            moves = int(board["moves"])
            fits = tuple(board["start"]) == tuple(block.start for block in level.blocks) and all(
                is_valid(level.size, level.blocks, level.walls, position) for position in [positions, *history, *hinted]
            )
        except (KeyError, TypeError, ValueError):
            return False
        if not fits:
            return False
        self.positions, self.history, self.moves, self.hinted = positions, history, moves, hinted
        self.plan = []
        self.last = None
        return True

    @property
    def won(self):
        return self.positions[0] == self.size - self.blocks[0].length

    @property
    def limits(self):
        """The most moves for three stars and for two."""
        return [math.ceil(factor * self.fewest) for factor in STAR_LIMITS]

    @property
    def stars(self):
        return max(1, 3 - sum(self.moves > limit for limit in self.limits) - len(self.hinted))

    def get_twists(self, level):
        """Returns what makes a level special: "walls", or a "large" board."""
        size, _, walls, _, _ = self.levels[level - 1]
        return ({"walls"} if walls else set()) | ({"large"} if size > 6 else set())

    def get_news(self):
        """Returns the twists of this level that no level before it has."""
        return self.get_twists(self.level).difference(*map(self.get_twists, range(1, self.level)))

    def get_range(self, index):
        """Returns the lowest and highest start that a block can slide to."""
        return find_range(self.size, self.blocks, self.walls, self.positions, index)

    def slide(self, index, place, same=False):
        """Slides a block to a start. Returns what happened, or None if the rules don't allow it.

        With same, the slide goes on with the one before it, if that moved this block the same way
        and nothing else happened in between, so that a run of arrow keys is one move.
        """
        low, high = self.get_range(index)
        start = self.positions[index]
        if place == start or not low <= place <= high:
            return None
        way = 1 if place > start else -1
        if not (same and self.last == (index, way)):
            self.history.append(self.positions)
            self.moves += 1
        self.last = (index, way) if same else None
        self.positions = self.positions[:index] + (place,) + self.positions[index + 1:]
        self.plan = self.plan[1:] if self.plan[:1] == [(index, place)] else []
        return SimpleNamespace(index=index, before=start, after=place, won=self.won)

    def undo(self):
        """Takes back the last move, which still counts."""
        if self.history and not self.won:
            self.positions = self.history.pop()
            self.plan = []
            self.last = None

    def hint(self):
        """Returns a move on the way out, as the number of a block and its new start. It costs a star."""
        if not self.plan:
            self.plan = solve(self.size, self.blocks, self.walls, self.positions)[0] or []
        if not self.plan:
            return None
        # Asking again about the same position is free.
        self.last = None
        self.hinted.add(self.positions)
        return self.plan[0]

    def next_level(self):
        """Starts the next level if this one is cleared. After the last level comes the first."""
        if self.won:
            self.start(self.level % len(self.levels) + 1)


def ease(amount):
    """Returns an amount from 0 to 1 that starts and ends slowly, for movements."""
    amount = min(max(amount, 0), 1)
    return amount * amount * (3 - 2 * amount)


class App:
    """The window: draws the game and passes the mouse and the keys to it."""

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
        root.title("Slide Out")
        root.resizable(False, False)
        left = screen_left + max(0, (screen_width - self.width) // 2)
        top = screen_top + max(0, (screen_height - self.height - round(80 * dpi)) // 2)
        root.geometry(f"+{left}+{top}")
        self.canvas = tk.Canvas(
            root, width=self.width, height=self.height, highlightthickness=0, borderwidth=0
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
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
            "tiny": font(10, "bold"),
            "overlay": font(26, "bold"),
        }

    def place_grid(self):
        """Works out where the grid of the board goes, and how wide a cell is."""
        left, top, right, _ = self.card_box
        self.cell = self.scale(GRID) / self.game.size
        self.grid_left = (left + right) / 2 - self.scale(GRID) / 2
        self.grid_top = top + self.scale(INSET + 24)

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
        """Forgets the best stars and starts again from the first level. The theme stays."""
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
        """Forgets what was going on with the blocks before: another level or another try starts."""
        self.selected = None
        self.goal = None
        self.hover = None
        self.pressed = None
        self.glides = {}
        self.exit_start = None
        self.place_grid()
        news = sorted(self.game.get_news())
        self.message = TIPS["drag"] if self.game.level == 1 else TIPS[news[0]] if news else ""
        if self.game.level == 2:
            self.message = TIPS["key"]

    def open_level(self, level=None):
        """Shows a level, or the current one from its start."""
        if level is None or level in range(1, len(self.game.levels) + 1):
            self.game.start(level)
            self.save_board()
            self.reset_board()
            self.draw_static()
            self.draw()

    def get_block(self, x, y):
        """Returns the number of the block at a point of the window, or None."""
        column, row = (x - self.grid_left) / self.cell, (y - self.grid_top) / self.cell
        for index, block in enumerate(self.game.blocks):
            for cell_row, cell_column in get_cells(block, self.game.positions[index]):
                if cell_row <= row < cell_row + 1 and cell_column <= column < cell_column + 1:
                    return index
        return None

    def get_axis(self, index, x, y):
        """Returns where a point of the window is along the line of a block, in cells."""
        if self.game.blocks[index].horizontal:
            return (x - self.grid_left) / self.cell
        return (y - self.grid_top) / self.cell

    def on_move(self, event):
        hover = None if self.game.won else self.get_block(event.x, event.y)
        on_switch = "switch" in self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if hover is not None or on_switch else "")
        if hover != self.hover:
            self.hover = hover
            self.draw_blocks()

    def on_press(self, event):
        g = self.game
        self.cancel_erase()
        if "switch" in self.canvas.gettags("current"):
            # The switch is not part of the board: it must not move a block, open a level or end a
            # run of arrow keys, as the T key doesn't.
            self.toggle_theme()
        elif g.won:
            self.next_level()
        else:
            g.last = None
            index = self.get_block(event.x, event.y)
            self.message = ""
            self.clear_goal()
            if index is None:
                self.selected = None
            else:
                low, high = g.get_range(index)
                grab = self.get_axis(index, event.x, event.y) - g.positions[index]
                self.pressed = SimpleNamespace(
                    index=index, x=event.x, y=event.y, grab=grab, low=low, high=high, place=g.positions[index],
                    moved=False,
                )
            self.draw_numbers()
            self.draw_blocks()

    def on_drag(self, event):
        drag = self.pressed
        if drag is None:
            return
        if math.hypot(event.x - drag.x, event.y - drag.y) > self.scale(DRAG_START):
            drag.moved = True
        if drag.moved:
            place = self.get_axis(drag.index, event.x, event.y) - drag.grab
            drag.place = min(max(place, drag.low), drag.high)
            self.draw_blocks()

    def on_release(self, event):
        drag, self.pressed = self.pressed, None
        if drag is None:
            return
        if drag.moved:
            self.selected = drag.index
            self.slide(drag.index, round(drag.place), start=drag.place)
        else:
            self.selected = None if self.selected == drag.index else drag.index
            self.draw_blocks()

    def slide(self, index, place, same=False, start=None):
        """Slides a block and starts the animation. Returns whether the rules allow it."""
        g = self.game
        move = g.slide(index, place, same)
        if move is None:
            self.draw_blocks()
            return False
        self.save_board()
        self.clear_goal()
        self.glides[index] = (move.before if start is None else start, place, time.perf_counter())
        if move.won:
            self.exit_start = time.perf_counter() + GLIDE_TIME
            best = dict(self.progress.get("stars", {}))
            level = str(g.level)
            best[level] = max(g.stars, best.get(level, 0))
            self.remember(stars=best)
            self.selected = None
        self.draw_numbers()
        self.animate()
        return True

    def cancel_erase(self):
        """Takes back the question whether to erase the progress."""
        if self.message == TIPS["erase"]:
            self.message = ""
            self.draw_numbers()

    def on_key(self, event):
        g = self.game
        key = get_key(event)
        # Any key but a second E, or a modifier on its way to E, takes the question back.
        if key != "e" and not key.startswith(("shift", "control", "alt", "caps")):
            self.cancel_erase()
        if key == "escape":
            self.root.destroy()
        elif key == "t":
            self.toggle_theme()
        elif key == "e":
            # The first E asks, under the board. Another E while the question shows erases.
            if self.message == TIPS["erase"]:
                self.erase_progress()
            else:
                self.message = TIPS["erase"]
                self.draw_numbers()
        elif key == "r":
            self.open_level()
        elif key in ("prior", "next") or (key in ("left", "right") and self.selected is None):
            self.open_level(g.level + (1 if key in ("right", "next") else -1))
        elif g.won:
            if key in ("space", "return"):
                self.next_level()
        elif key in ("u", "backspace"):
            g.undo()
            self.save_board()
            self.glides, self.goal, self.message = {}, None, ""
            self.draw_numbers()
            self.draw_blocks()
        elif key == "h":
            self.show_hint()
        elif key in ("left", "right", "up", "down") and self.selected is not None:
            block = g.blocks[self.selected]
            if block.horizontal == (key in ("left", "right")):
                step = 1 if key in ("right", "down") else -1
                self.message = ""
                self.slide(self.selected, g.positions[self.selected] + step, same=True)

    def next_level(self):
        if self.exit_start is None or self.exit_done():
            self.game.next_level()
            self.open_level(self.game.level)

    def show_hint(self):
        """Chooses the block to slide next and marks where to slide it."""
        move = self.game.hint()
        self.save_board()
        self.message = ""
        self.selected = move[0] if move else None
        self.goal = move
        self.draw_numbers()
        self.draw_blocks()

    def clear_goal(self):
        """Removes the mark that a hint put on the board."""
        self.goal = None

    def exit_done(self):
        """Tells whether the key block has left the board."""
        return self.exit_start is not None and time.perf_counter() > self.exit_start + EXIT_TIME

    def animate(self):
        """Draws the blocks again and again, until nothing moves."""
        if self.animation_id is not None:
            self.root.after_cancel(self.animation_id)
            self.animation_id = None
        now = time.perf_counter()
        self.glides = {index: glide for index, glide in self.glides.items() if now < glide[2] + GLIDE_TIME}
        self.draw_blocks()
        if self.glides or (self.exit_start is not None and not self.exit_done()):
            self.animation_id = self.root.after(FRAME_MS, self.animate)
        elif self.game.won:
            self.draw_overlay()

    def get_place(self, index, now):
        """Returns where a block is at this moment, as a start in cells that may lie between two."""
        g = self.game
        place = g.positions[index]
        if self.pressed and self.pressed.index == index and self.pressed.moved:
            place = self.pressed.place
        elif index in self.glides:
            start, end, began = self.glides[index]
            place = start + (end - start) * ease((now - began) / GLIDE_TIME)
        if index == 0 and self.exit_start is not None:
            place += (g.blocks[0].length + 0.4) * ease((now - self.exit_start) / EXIT_TIME)
        return place

    def draw_block(self, index, now):
        """Draws a block: a rounded body with a light edge on top and ridges to grip."""
        c, g, k, u = self.canvas, self.game, self.colors, self.u
        block = g.blocks[index]
        place = self.get_place(index, now)
        gap = 4 * u
        x0, y0 = self.grid_left + self.cell * (place if block.horizontal else block.line), self.grid_top + self.cell * (block.line if block.horizontal else place)
        x1 = x0 + self.cell * (block.length if block.horizontal else 1)
        y1 = y0 + self.cell * (1 if block.horizontal else block.length)
        x0, y0, x1, y1 = x0 + gap, y0 + gap, x1 - gap, y1 - gap
        color = KEY if index == 0 else BLOCKS[(index - 1) % len(BLOCKS)]
        chosen = index == self.selected or (self.goal is not None and self.goal[0] == index)
        if index == self.hover and not chosen:
            color = mix_color(color, "#ffffff", 0.15)
        radius = 12 * u
        create_round_rect(c, x0, y0 + 4 * u, x1, y1 + 4 * u, radius, fill=mix_color(color, k["board"], 0.65), outline="", tags="blocks")
        edge = k["text"] if chosen else mix_color(color, "#000000", 0.3)
        create_round_rect(c, x0, y0, x1, y1, radius, fill=color, outline=edge, width=3 * u if chosen else 1.5 * u, tags="blocks")
        create_round_rect(
            c, x0 + 5 * u, y0 + 4 * u, x1 - 5 * u, y0 + 4 * u + (y1 - y0) * 0.22, 4 * u,
            fill=mix_color(color, "#ffffff", 0.28), outline="", tags="blocks",
        )
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        dark = mix_color(color, "#000000", 0.28)
        if index == 0:
            # A key: a ring on the left, a shaft and two teeth, pointing at the exit.
            ring = self.cell * 0.2
            rx = x0 + self.cell * 0.5
            c.create_oval(rx - ring, cy - ring, rx + ring, cy + ring, outline="#ffffff", width=4 * u, tags="blocks")
            tip = rx + ring + self.cell * 0.85
            c.create_line(rx + ring, cy, tip, cy, fill="#ffffff", width=4 * u, capstyle=tk.ROUND, tags="blocks")
            for tooth in (0.45, 0.8):
                x = rx + ring + self.cell * tooth
                c.create_line(x, cy, x, cy + self.cell * 0.2, fill="#ffffff", width=4 * u, capstyle=tk.ROUND, tags="blocks")
        else:
            # Ridges across the middle of the block, so that it is clear which way it slides.
            for step in (-1, 0, 1):
                if block.horizontal:
                    x = cx + step * self.cell * 0.16
                    c.create_line(x, cy - self.cell * 0.17, x, cy + self.cell * 0.17, fill=dark, width=3 * u, capstyle=tk.ROUND, tags="blocks")
                else:
                    y = cy + step * self.cell * 0.16
                    c.create_line(cx - self.cell * 0.17, y, cx + self.cell * 0.17, y, fill=dark, width=3 * u, capstyle=tk.ROUND, tags="blocks")

    def draw_wall(self, row, column):
        """Draws a wall cell, which never moves."""
        c, k, u = self.canvas, self.colors, self.u
        x0, y0 = self.grid_left + column * self.cell + 3 * u, self.grid_top + row * self.cell + 3 * u
        x1, y1 = x0 + self.cell - 6 * u, y0 + self.cell - 6 * u
        create_round_rect(c, x0, y0, x1, y1, 8 * u, fill=k["wall"], outline=k["stone"], width=2 * u, tags="walls")
        for step in (0.28, 0.5, 0.72):
            c.create_line(
                x0 + (x1 - x0) * step, y0 + 8 * u, x0 + (x1 - x0) * (step - 0.2), y1 - 8 * u,
                fill=k["stone"], width=2 * u, capstyle=tk.ROUND, tags="walls",
            )

    def draw_goal(self):
        """Draws a dashed frame where a hint says to slide the block, and an arrow toward it."""
        index, place = self.goal
        block, k, u, c = self.game.blocks[index], self.colors, self.u, self.canvas
        line, start = block.line, place
        x0 = self.grid_left + self.cell * (start if block.horizontal else line) + 4 * u
        y0 = self.grid_top + self.cell * (line if block.horizontal else start) + 4 * u
        x1 = x0 - 8 * u + self.cell * (block.length if block.horizontal else 1)
        y1 = y0 - 8 * u + self.cell * (1 if block.horizontal else block.length)
        create_round_rect(c, x0, y0, x1, y1, 12 * u, fill="", outline=k["accent"], width=3 * u, dash=(8, 6), tags="blocks")

    def draw_blocks(self):
        """Draws the walls and the blocks again, with the one that is moved last, in front."""
        c = self.canvas
        now = time.perf_counter()
        c.delete("blocks")
        c.delete("walls")
        for row, column in self.game.walls:
            self.draw_wall(row, column)
        moving = self.pressed.index if self.pressed and self.pressed.moved else None
        order = sorted(range(len(self.game.blocks)), key=lambda index: (index in self.glides or index == moving, index))
        for index in order:
            # Once the key block has left through the exit it is gone: the canvas can't cut it off
            # at the edge of the card, and it would lie over the frame and the edge of the window.
            if index == 0 and self.exit_done():
                continue
            self.draw_block(index, now)
        if self.goal is not None:
            self.draw_goal()
        c.tag_raise("overlay")

    def draw_static(self):
        """Draws what changes only with the theme or the level: the board, the cards and the labels."""
        c, k, f, s, u = self.canvas, self.colors, self.fonts, self.scale, self.u
        c.delete("all")

        # The board: a card with the grid on it, and a gap in its frame for the exit.
        x0, y0, x1, y1 = self.card_box
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(16), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(16), fill=k["board"], outline=k["frame"], width=max(1, s(1.5)))
        size, cell = self.game.size, self.cell
        gx0, gy0 = self.grid_left, self.grid_top
        gx1, gy1 = gx0 + size * cell, gy0 + size * cell
        c.create_rectangle(gx0, gy0, gx1, gy1, fill=k["card"], outline="")
        for i in range(1, size):
            c.create_line(gx0 + i * cell, gy0, gx0 + i * cell, gy1, fill=k["line"], width=max(1, s(1.5)))
            c.create_line(gx0, gy0 + i * cell, gx1, gy0 + i * cell, fill=k["line"], width=max(1, s(1.5)))
        frame = s(6)
        c.create_rectangle(gx0 - frame / 2, gy0 - frame / 2, gx1 + frame / 2, gy1 + frame / 2, outline=k["frame"], width=frame)
        row = self.game.blocks[0].line
        c.create_rectangle(
            gx1 - frame, gy0 + row * cell + s(3), gx1 + frame, gy0 + (row + 1) * cell - s(3), fill=k["board"], outline=""
        )
        # An arrow through the exit.
        ay = gy0 + (row + 0.5) * cell
        ax = gx1 + frame * 1.5
        c.create_polygon(
            ax, ay - s(10), ax + s(12), ay, ax, ay + s(10), fill=k["accent"], outline=k["accent"], width=s(2), joinstyle=tk.ROUND
        )
        c.create_text(ax + s(6), ay - s(24), text="EXIT", fill=k["muted"], font=f["tiny"])

        x, y = self.title_xy
        c.create_text(x, y - s(2), text="SLIDE", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="OUT", fill=k["accent"], font=f["title"], anchor="nw")

        for box, label in ((self.level_box, "LEVEL"), (self.keys_box, "CONTROLS")):
            self.draw_card(box)
            c.create_text(
                box[0] + s(16), box[1] + s(16), text=label, fill=k["muted"], font=f["label"], anchor="nw"
            )

        x0, y0, x1, y1 = self.level_box
        c.create_line(x0 + s(16), y0 + s(90), x1 - s(16), y0 + s(90), fill=k["line"], width=max(1, s(1)))
        c.create_text(x0 + s(16), y0 + s(104), text="MOVES", fill=k["muted"], font=f["label"], anchor="nw")

        # The keys, drawn as keycaps.
        x0, y0, x1, y1 = self.keys_box
        y = y0 + s(48)
        for keys, action in CONTROLS:
            x = x0 + s(16)
            for key in keys:
                width = max(s(22), f["key"].measure(key) + s(12))
                create_round_rect(c, x, y - s(9), x + width, y + s(13), s(5), fill=k["keyedge"], outline="")
                create_round_rect(c, x, y - s(11), x + width, y + s(11), s(5), fill=k["keycap"], outline="")
                c.create_text(x + width / 2, y, text=key, fill=k["text"], font=f["key"])
                x += width + s(4)
            c.create_text(x0 + s(76), y, text=action, fill=k["muted"], font=f["small"], anchor="w")
            y += s(27)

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
        """Draws what changes as the game goes on: the blocks, the numbers and the messages."""
        self.canvas.delete("overlay")
        self.draw_numbers()
        self.animate()

    def draw_stars(self, x, y, radius, count, tag):
        """Draws three stars next to each other, with their middle at x. The first count are lit."""
        for star in range(3):
            color = self.colors["accent"] if star < count else self.colors["track"]
            create_star(self.canvas, x + (star - 1) * 2.4 * radius, y, radius, color, tags=tag)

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
        c.create_text(
            (x0 + x1) / 2, y1 - s(26), text=self.message, fill=k["text"], font=f["body"], tags="numbers"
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


def run_smoke_test(root, app):
    """Plays by itself for a few seconds, then closes; returns the errors met."""
    errors = []

    def report(kind, error, trace):
        errors.append(error)
        root.destroy()

    root.report_callback_exception = report
    keys = ["h", "t", "u", "r", "e", "t", "right", "left", "next", "prior"]

    def get_point(index, place):
        """Returns the point of the window in the middle of a block that starts at place."""
        block = app.game.blocks[index]
        along = app.grid_left if block.horizontal else app.grid_top
        across = app.grid_top if block.horizontal else app.grid_left
        x, y = along + (place + 0.5) * app.cell, across + (block.line + 0.5) * app.cell
        return (x, y) if block.horizontal else (y, x)

    def drag(index, place):
        """Drags a block to a start with the mouse, as a player does."""
        start = app.game.positions[index]
        points = [get_point(index, start + (place - start) * step / 4) for step in range(5)]
        app.on_move(SimpleNamespace(x=points[0][0], y=points[0][1]))
        app.on_press(SimpleNamespace(x=points[0][0], y=points[0][1]))
        for x, y in points[1:]:
            app.on_drag(SimpleNamespace(x=x, y=y))
        app.on_release(SimpleNamespace(x=points[-1][0], y=points[-1][1]))

    def click_and_press(index, place):
        """Clicks a block and slides it with the arrow keys."""
        start = app.game.positions[index]
        x, y = get_point(index, start)
        app.on_press(SimpleNamespace(x=x, y=y))
        app.on_release(SimpleNamespace(x=x, y=y))
        horizontal = app.game.blocks[index].horizontal
        name = ("right" if place > start else "left") if horizontal else ("down" if place > start else "up")
        for _ in range(abs(place - start)):
            app.on_key(SimpleNamespace(keysym=name, keycode=0))

    def press(count=0):
        if count < 300:
            if count % 60 == 0:
                # Levels from the whole game, so that every kind of board is drawn.
                app.open_level(1 + count * len(app.game.levels) // 300)
            move = app.game.hint()
            if move and not app.game.won:
                (drag if count % 2 else click_and_press)(*move)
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
