"""Pipe Connect: a puzzle game of colored pipes, written with Python and tkinter.

Drag from a dot to the other dot of its color to connect them with a pipe. Pipes can't cross. A
level is cleared when every two dots are connected and the pipes fill the board.

Run it with `python pgpipeconnect.py`. It needs only the Python standard library, and levels.txt in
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
PROGRESS_FILE = Path.home() / ".pipeconnect.json"

# A level gives three stars. One goes out when the moves exceed the number of pipes by each of
# these factors, and one for each hint. The last star always stays.
STAR_LIMITS = (1.5, 2.5)

# The layout in pixels at 100% size. The window scales it to suit the screen.
BOARD = 572
INSET = 18
MESSAGE = 28
PAD = 22
GAP = 20
SIDE = 200
DESIGN_HEIGHT = 2 * PAD + BOARD + MESSAGE + 2 * INSET

# The width of a pipe and of a dot, as parts of a cell.
PIPE_WIDTH = 0.36
DOT_WIDTH = 0.66

# Animations, in seconds: a ring around the dots that were just connected, and the pipe of a hint.
EVENT_TIMES = {"ring": 0.45, "grow": 0.5}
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
}

CONTROLS = [
    (["Drag"], "Draw a pipe"),
    (["U"], "Undo"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["←", "→"], "Other level"),
    (["L"], "Letters"),
    (["T"], "Theme"),
    (["Esc"], "Quit"),
]

# The cells of a board are numbered row by row. The pipes of a level are its solution: the cells
# of each color, from one dot to the other.
Level = namedtuple("Level", "size pipes")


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


def ease(amount):
    """Returns an amount from 0 to 1 that starts and ends slowly, for movements."""
    amount = min(max(amount, 0), 1)
    return amount * amount * (3 - 2 * amount)


def get_part(points, amount):
    """Returns the first part of a line through some points. An amount of 1 gives all of it."""
    whole = int(amount * (len(points) - 1))
    if whole >= len(points) - 1:
        return points
    rest = amount * (len(points) - 1) - whole
    (x0, y0), (x1, y1) = points[whole:whole + 2]
    return points[:whole + 1] + [(x0 + (x1 - x0) * rest, y0 + (y1 - y0) * rest)]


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
        theme = self.progress.get("theme")
        self.theme = theme if theme in list(THEMES) else get_system_theme()
        self.letters = bool(self.progress.get("letters"))
        self.animation_id = None
        # Size the window to about two thirds of the screen height, never larger than fits.
        screen_left, screen_top, screen_width, screen_height = get_monitor(root)
        dpi = root.winfo_fpixels("1i") / 96 if sys.platform == "win32" else 1.0
        design_width = 2 * PAD + SIDE + GAP + BOARD + 2 * INSET
        largest = min(
            (screen_height - 90 * dpi) / DESIGN_HEIGHT, (screen_width - 40 * dpi) / design_width
        )
        self.u = max(0.6, min(largest, max(dpi, 0.7 * screen_height / DESIGN_HEIGHT)))
        self.make_layout()
        self.make_fonts()
        root.title("Pipe Connect")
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
            board_left, pad, board_left + s(BOARD + 2 * INSET), pad + s(BOARD + MESSAGE + 2 * INSET)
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
            "mark": font(20, "bold"),
            "overlay": font(26, "bold"),
        }

    def remember(self, **values):
        """Keeps values for the next time the game starts."""
        self.progress.update(values)
        if self.progress_file is not None:
            try:
                self.progress_file.write_text(json.dumps(self.progress), encoding="utf-8")
            except OSError:
                pass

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
        """Forgets what was going on before: another level or another try starts."""
        self.events = {}
        self.pointer = None
        self.cell = BOARD * self.u / self.game.size
        self.message = TIPS["start"] if self.game.level == 1 else ""

    def open_level(self, level=None):
        """Shows a level, or the current one from its start."""
        if level is None or level in range(1, len(self.game.levels) + 1):
            self.game.start(level)
            self.remember(level=self.game.level)
            self.reset_board()
            self.draw_static()
            self.draw()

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
            best = dict(self.progress.get("stars", {}))
            best[str(g.level)] = max(g.stars, best.get(str(g.level), 0))
            self.remember(stars=best)
        else:
            self.message = TIPS["full"] if g.connected == len(g.pipes) else ""

    def on_key(self, event):
        g = self.game
        key = get_key(event)
        if key == "escape":
            self.root.destroy()
        elif key == "t":
            self.toggle_theme()
        elif key == "l":
            self.letters = not self.letters
            self.remember(letters=self.letters)
            self.draw()
        elif key == "r":
            self.open_level()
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
                c.create_line(line, fill=k["line"], width=max(1, s(1.5)), capstyle=tk.PROJECTING)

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

        # The keys, drawn as keycaps.
        x0, y0, x1, y1 = self.keys_box
        y = y0 + s(54)
        for keys, action in CONTROLS:
            x = x0 + s(16)
            for key in keys:
                width = max(s(22), f["key"].measure(key) + s(12))
                create_round_rect(c, x, y - s(9), x + width, y + s(13), s(5), fill=k["keyedge"], outline="")
                create_round_rect(c, x, y - s(11), x + width, y + s(11), s(5), fill=k["keycap"], outline="")
                c.create_text(x + width / 2, y, text=key, fill=k["text"], font=f["key"])
                x += width + s(4)
            c.create_text(x0 + s(76), y, text=action, fill=k["muted"], font=f["small"], anchor="w")
            y += s(31)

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
        """Draws what changes as the game goes on: the pipes, the numbers and the messages."""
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
        message = self.message or (
            f"{g.connected} of {len(g.pipes)} connected, {g.filled * 100 // g.size ** 2}% filled"
        )
        c.create_text(
            (x0 + x1) / 2, y1 - s(INSET + MESSAGE / 2 - 7), text=message, fill=k["text"], font=f["body"], tags="numbers"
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


def get_text_color(color):
    """Returns black or white, whichever is easier to read on a color."""
    red, green, blue = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#000000" if 0.3 * red + 0.59 * green + 0.11 * blue > 140 else "#ffffff"


def run_smoke_test(root, app):
    """Plays by itself for a few seconds, then closes; returns the errors met."""
    errors = []

    def report(kind, error, trace):
        errors.append(error)
        root.destroy()

    root.report_callback_exception = report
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
