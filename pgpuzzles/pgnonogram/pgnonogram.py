"""Nonogram: a picture logic puzzle, written with Python and tkinter.

The numbers beside a row and above a column give the lengths of the runs of filled cells in that
line, in order. Click a cell to fill it, right click to mark a cell you know is empty, and drag
to do several cells of a line at once. A level is cleared when every line fits its numbers: the
picture shows then, with its name.

Run it with `python pgnonogram.py`. It needs only the Python standard library, and levels.txt in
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
PROGRESS_FILE = Path.home() / ".nonogram.json"

# A cell is unknown, filled or marked as empty. A line is a string with a character for each cell.
UNKNOWN, FILLED, MARKED = ".", "#", "x"

# A level gives three stars. Each hint takes one out, and the last star always stays. There are no
# lives: you can fill and mark as you like, and a wrong cell costs nothing until you ask for a hint.
STARS = 3

# The layout in pixels at 100% size. The window scales it to suit the screen.
BOARD_WIDTH, BOARD_HEIGHT = 680, 640
INSET = 18
PAD = 22
GAP = 20
SIDE = 200
DESIGN_HEIGHT = 2 * PAD + BOARD_HEIGHT + 2 * INSET

# On the board: the strip under the numbers and the grid, the space around them, and the sizes a
# cell can have. Larger pictures get smaller cells, down to the smallest that is still readable.
STRIP = 64
MARGIN = 12
CELL_LARGEST, CELL_SMALLEST = 46, 18

# How often the guide lines are drawn, as a help to count cells in a long line.
GUIDE = 5

# Animations, in seconds. The picture shows in WIN_TIME.
WIN_TIME = 0.6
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
        "cell": "#1a1e2a",
        "hover": "#262c3d",
        "cross": "#6b7490",
        # The colors of the pictures. The first one is the color of a cell while you play.
        "inks": ("#6fa8ff", "#f5c542", "#6dd3a0", "#ff8f6b", "#c792ea", "#4fd1d9"),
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
        "hover": "#dde3f0",
        "cross": "#8791a8",
        "inks": ("#2f5fd0", "#c98a00", "#1f9d63", "#d9480f", "#8e44c8", "#0e8f9a"),
    },
}

TIPS = {
    "start": "Click to fill a cell, right click to mark it empty. Drag to do a line.",
    "fade": "The numbers of a line fade when the line is right.",
    "wrong": "That cell was wrong, and is set right.",
    "erase": "Press E again to erase your stars and start again from level 1.",
}

CONTROLS = [
    (["Click"], "Fill a cell"),
    (["Right"], "Mark empty"),
    (["Drag"], "A whole line"),
    (["U"], "Undo"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["←", "→"], "Other level"),
    (["M"], "Fill or mark"),
    (["T"], "Theme"),
    (["E"], "Erase progress"),
    (["Esc"], "Quit"),
]

# A level: its name, its picture as a tuple of rows of # and ., and how hard it is.
Level = namedtuple("Level", "name picture difficulty")
# What the line solver found: the grid, whether it is solved, and how much work it took.
Solution = namedtuple("Solution", "grid solved passes steps hard")
# A hint: the cell, what it is set to, and the line that decides it, such as ("row", 3).
Hint = namedtuple("Hint", "row column value line")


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




def get_clues(line):
    """Returns the lengths of the runs of filled cells in a line, or [0] if there are none."""
    return [len(run) for run in re.findall(f"{FILLED}+", line)] or [0]


def get_columns(rows):
    """Returns the columns of a grid of rows, each as a string."""
    return ["".join(row[index] for row in rows) for index in range(len(rows[0]))]


def solve_line(clues, line):
    """Returns a line with every cell that its clues decide, or None if the clues can't fit it.

    A cell is decided when it is filled, or when it is empty, in every way the clues fit the line
    around the cells that are known. The ways are not listed: a table says, for each place, whether
    the first clues fit before it and the others after it. The line has a gap added at its end, so
    that each run is followed by a gap.
    """
    cells = line + MARKED
    size = len(line)
    runs = [clue for clue in clues if clue]
    count = len(runs)

    def fits(place, clue):
        """Tells whether a run of this length can start at a place: no empty cell in it, no filled one after."""
        end = place + clue
        return end <= size and MARKED not in cells[place:end] and cells[end] != FILLED

    # before[i][j]: the first i cells can hold the first j runs, with the next run free to start at i.
    before = [[False] * (count + 1) for _ in range(size + 2)]
    before[0][0] = True
    for place in range(size + 1):
        for done in range(count + 1):
            if not before[place][done]:
                continue
            if cells[place] != FILLED:
                before[place + 1][done] = True
            if done < count and fits(place, runs[done]):
                before[place + runs[done] + 1][done + 1] = True
    if not before[size + 1][count]:
        return None
    # after[i][j]: the cells from i on can hold the runs from j on.
    after = [[False] * (count + 1) for _ in range(size + 2)]
    after[size + 1][count] = True
    for place in range(size, -1, -1):
        for done in range(count, -1, -1):
            if cells[place] != FILLED and after[place + 1][done]:
                after[place][done] = True
            if done < count and fits(place, runs[done]) and after[place + runs[done] + 1][done + 1]:
                after[place][done] = True
    can_fill, can_empty = [False] * size, [False] * size
    for place in range(size + 1):
        for done in range(count + 1):
            if not before[place][done]:
                continue
            if place < size and cells[place] != FILLED and after[place + 1][done]:
                can_empty[place] = True
            if done < count and fits(place, runs[done]) and after[place + runs[done] + 1][done + 1]:
                end = place + runs[done]
                for index in range(place, end):
                    can_fill[index] = True
                if end < size:
                    can_empty[end] = True
    result = [
        FILLED if fill and not empty else MARKED if empty and not fill else cell
        for cell, fill, empty in zip(line, can_fill, can_empty)
    ]
    return "".join(result)


def count_decided(line, new):
    """Returns how many cells that are unknown in a line are decided in new."""
    return sum(old == UNKNOWN and cell != UNKNOWN for old, cell in zip(line, new))


def solve_grid(row_clues, column_clues, grid=None):
    """Solves a puzzle line by line, as a player does, without ever guessing.

    It goes over every row and then every column, again and again, until nothing is left to find.
    The result says whether the puzzle is solved, in how many such passes, in how many steps (a step
    decides something new in a line), and how many of those steps need the empty cells that are
    already known: the others work with the filled cells alone. A puzzle with two solutions, or one
    that needs a guess, is not solved. If the grid has a contradiction, solved is None.
    """
    rows, columns = len(row_clues), len(column_clues)
    grid = [row for row in grid] if grid else [UNKNOWN * columns] * rows
    passes = steps = hard = 0
    changed = True
    while changed:
        changed = False
        for kind in ("row", "column"):
            for index in range(rows if kind == "row" else columns):
                if kind == "row":
                    line, clues = grid[index], row_clues[index]
                else:
                    line, clues = "".join(row[index] for row in grid), column_clues[index]
                new = solve_line(clues, line)
                if new is None:
                    return Solution(tuple(grid), None, passes, steps, hard)
                if new != line:
                    changed = True
                    steps += 1
                    # Whether the line would decide less if it knew the filled cells only.
                    plain = solve_line(clues, line.replace(MARKED, UNKNOWN))
                    hard += count_decided(line, plain) < count_decided(line, new)
                    if kind == "row":
                        grid[index] = new
                    else:
                        for row, cell in enumerate(new):
                            grid[row] = grid[row][:index] + cell + grid[row][index + 1:]
        passes += changed
    solved = all(UNKNOWN not in row for row in grid)
    return Solution(tuple(grid), solved, passes, steps, hard)


def read_level(line):
    """Returns a level from its line in levels.txt. The top of that file explains the format."""
    difficulty, name, *picture = line.split()
    return Level(name.replace("_", " "), tuple(picture), float(difficulty))


def read_levels(path=LEVELS_FILE):
    """Returns the levels of a file: one on each line, except for the lines that start with a #."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [read_level(line) for line in lines if line and not line.startswith("#")]


def fits_picture(grid, picture):
    """Tells whether a grid can be a position of a level: the same size, and known cells only."""
    return (
        isinstance(grid, (list, tuple))
        and len(grid) == len(picture)
        and all(isinstance(row, str) and len(row) == len(picture[0]) for row in grid)
        and all(set(row) <= {UNKNOWN, FILLED, MARKED} for row in grid)
    )


class Game:
    """The rules: the numbers of a level, the cells filled and marked so far, and the hints asked."""

    def __init__(self, level=1, levels=None):
        self.levels = levels or read_levels()
        self.start(level)

    def start(self, level=None):
        """Starts a level, or the current one again."""
        if level is not None:
            self.level = level
        self.name, self.picture, _ = self.levels[self.level - 1]
        self.rows, self.columns = len(self.picture), len(self.picture[0])
        self.row_clues = [get_clues(row) for row in self.picture]
        self.column_clues = [get_clues(column) for column in get_columns(self.picture)]
        self.grid = (UNKNOWN * self.columns,) * self.rows
        self.history = []
        self.hints = 0
        self.stroke = None

    def get_board(self):
        """Returns how far the level has come, in lists and numbers that JSON can save."""
        return {
            "picture": list(self.picture),
            "grid": list(self.grid),
            "history": [list(grid) for grid in self.history],
            "hints": self.hints,
        }

    def resume(self, board):
        """Goes on with the level where a board from get_board() left it. Returns whether it could.

        A board from another level, or from this one before levels.txt changed, doesn't fit.
        """
        try:
            grid = tuple(board["grid"])
            history = [tuple(position) for position in board["history"]]
            hints = int(board["hints"])
            fits = tuple(board["picture"]) == self.picture and all(
                fits_picture(position, self.picture) for position in [grid, *history]
            ) and hints >= 0
        except (KeyError, TypeError, ValueError):
            return False
        if not fits:
            return False
        self.grid, self.history, self.hints, self.stroke = grid, history, hints, None
        return True

    def get_line(self, kind, index):
        """Returns a row or a column of the grid as a string."""
        return self.grid[index] if kind == "row" else "".join(row[index] for row in self.grid)

    def is_done(self, kind, index):
        """Tells whether the filled cells of a row or a column fit its numbers."""
        clues = (self.row_clues if kind == "row" else self.column_clues)[index]
        return get_clues(self.get_line(kind, index).replace(MARKED, UNKNOWN)) == clues

    @property
    def won(self):
        return all(self.is_done("row", row) for row in range(self.rows)) and all(
            self.is_done("column", column) for column in range(self.columns)
        )

    @property
    def stars(self):
        return max(1, STARS - self.hints)

    def begin(self, row, column, kind):
        """Starts a stroke on a cell with FILLED or MARKED. Returns what the stroke does, or None if
        the level is cleared or a stroke is running: a second button doesn't start another one.

        On a cell that already is of this kind it erases, and then only cells of this kind. Otherwise
        it sets the cell, and the rest of the stroke only sets cells that are still unknown.
        """
        if self.won or self.stroke is not None:
            return None
        value = UNKNOWN if self.grid[row][column] == kind else kind
        self.stroke = SimpleNamespace(start=(row, column), kind=kind, value=value, base=self.grid)
        return self.drag(row, column)

    def drag(self, row, column):
        """Goes on with the stroke to a cell. It covers the line from where it started: along the
        row or along the column, whichever the cell is farther along. Returns the cells that changed.
        """
        stroke = self.stroke
        if stroke is None:
            return set()
        row0, column0 = stroke.start
        if abs(column - column0) >= abs(row - row0):
            step = 1 if column >= column0 else -1
            cells = [(row0, c) for c in range(column0, column + step, step)]
        else:
            step = 1 if row >= row0 else -1
            cells = [(r, column0) for r in range(row0, row + step, step)]
        grid = list(stroke.base)
        for index, (r, c) in enumerate(cells):
            before = grid[r][c]
            if index == 0 or (before == UNKNOWN if stroke.value != UNKNOWN else before == stroke.kind):
                grid[r] = grid[r][:c] + stroke.value + grid[r][c + 1:]
        grid = tuple(grid)
        changed = {
            (r, c) for r in range(self.rows) for c in range(self.columns) if grid[r][c] != self.grid[r][c]
        }
        self.grid = grid
        return changed

    def end(self):
        """Ends the stroke. Returns whether it changed anything, which can be taken back."""
        stroke, self.stroke = self.stroke, None
        if stroke is None or stroke.base == self.grid:
            return False
        self.history.append(stroke.base)
        return True

    def paint(self, start, end, kind):
        """Makes a whole stroke from one cell to another. Returns whether it changed anything."""
        if self.begin(*start, kind) is None:
            return False
        self.drag(*end)
        return self.end()

    def undo(self):
        """Takes back the last stroke or hint. A hint that was used still costs its star."""
        if self.history and not self.won:
            self.grid = self.history.pop()
            self.stroke = None

    def get_wrong(self):
        """Returns the first cell, in reading order, that is filled but empty in the picture, or
        marked but filled in it. Returns None if all is right so far."""
        for r, row in enumerate(self.grid):
            for c, cell in enumerate(row):
                if cell != UNKNOWN and (cell == FILLED) != (self.picture[r][c] == FILLED):
                    return r, c
        return None

    def hint(self):
        """Sets a cell that logic decides now, and returns a Hint, or None if the level is cleared.

        If a cell is wrong, it sets that one right. Otherwise it looks for the first row or column
        where the cells that are known decide one more. It costs a star.
        """
        if self.won:
            return None
        wrong = self.get_wrong()
        if wrong is not None:
            row, column = wrong
            hint = Hint(row, column, self.picture[row][column], None)
        else:
            hint = self.find_deduction()
            if hint is None:
                return None
        self.history.append(self.grid)
        line = self.grid[hint.row]
        self.grid = (
            *self.grid[:hint.row],
            line[:hint.column] + (FILLED if hint.value == FILLED else MARKED) + line[hint.column + 1:],
            *self.grid[hint.row + 1:],
        )
        self.hints += 1
        self.stroke = None
        return hint._replace(value=self.grid[hint.row][hint.column])

    def find_deduction(self):
        """Returns a Hint for the first cell that one line decides, rows first, or None."""
        for kind in ("row", "column"):
            for index in range(self.rows if kind == "row" else self.columns):
                line = self.get_line(kind, index)
                clues = (self.row_clues if kind == "row" else self.column_clues)[index]
                new = solve_line(clues, line)
                for place, (old, cell) in enumerate(zip(line, new)):
                    if old != cell:
                        row, column = (index, place) if kind == "row" else (place, index)
                        return Hint(row, column, cell, (kind, index))
        return None

    def next_level(self):
        """Starts the next level if this one is cleared. After the last level comes the first."""
        if self.won:
            self.start(self.level % len(self.levels) + 1)


def fit_board(row_clues, column_clues):
    """Returns the size of a cell, of the numbers, and of the space for the numbers, as the board
    has them at 100% size: the largest cell for which the numbers and the grid fit the board.
    """
    width = BOARD_WIDTH - 2 * MARGIN
    height = BOARD_HEIGHT - STRIP - 2 * MARGIN
    most_rows = max(map(len, row_clues))
    most_columns = max(map(len, column_clues))
    for cell in range(CELL_LARGEST, CELL_SMALLEST - 1, -1):
        font = min(19, max(11, round(cell * 0.5)))
        numbers_width = most_rows * round(font * 1.5) + 8
        numbers_height = most_columns * round(font * 1.35) + 8
        if numbers_width + len(column_clues) * cell <= width and numbers_height + len(row_clues) * cell <= height:
            break
    return SimpleNamespace(cell=cell, font=font, numbers_width=numbers_width, numbers_height=numbers_height)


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
        self.tool = FILLED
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
        root.title("Nonogram")
        root.resizable(False, False)
        left = screen_left + max(0, (screen_width - self.width) // 2)
        top = screen_top + max(0, (screen_height - self.height - round(80 * dpi)) // 2)
        root.geometry(f"+{left}+{top}")
        self.canvas = tk.Canvas(
            root, width=self.width, height=self.height, highlightthickness=0, borderwidth=0
        )
        self.canvas.pack()
        # The right button is number 3, but number 2 on a Mac.
        for number in (1, 2, 3):
            self.canvas.bind(f"<Button-{number}>", self.on_press)
            self.canvas.bind(f"<B{number}-Motion>", self.on_drag)
            self.canvas.bind(f"<ButtonRelease-{number}>", self.on_release)
        self.canvas.bind("<Motion>", self.on_move)
        self.canvas.bind("<Leave>", self.on_leave)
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
        self.level_box = (left, pad + s(86), right, pad + s(254))
        self.keys_box = (left, pad + s(268), right, pad + s(566))
        self.switch_box = (left, bottom - s(54), right, bottom)

    def make_fonts(self):
        self.family = pick_font_family(self.root)
        self.clue_fonts = {}

        def font(size, weight="normal"):
            # A negative size is in pixels, so text scales with the rest of the window.
            return tkfont.Font(root=self.root, family=self.family, size=-self.scale(size), weight=weight)

        self.fonts = {
            "title": font(26, "bold"),
            "label": font(11, "bold"),
            "big": font(30, "bold"),
            "body": font(13),
            "small": font(12),
            "key": font(11, "bold"),
            "overlay": font(26, "bold"),
        }

    def get_clue_font(self, size):
        """Returns the font of the numbers beside the grid, for this size at 100%."""
        if size not in self.clue_fonts:
            self.clue_fonts[size] = tkfont.Font(
                root=self.root, family=self.family, size=-self.scale(size), weight="bold"
            )
        return self.clue_fonts[size]

    def place_board(self):
        """Works out how large the cells are and where the grid and its numbers go."""
        g, u = self.game, self.u
        fit = fit_board(g.row_clues, g.column_clues)
        self.fit = fit
        self.cell = fit.cell * u
        left, top, right, _ = self.card_box
        total_width = fit.numbers_width + g.columns * fit.cell
        total_height = fit.numbers_height + g.rows * fit.cell
        board_left = left + INSET * u + (BOARD_WIDTH * u - total_width * u) / 2
        board_top = top + INSET * u + ((BOARD_HEIGHT - STRIP) * u - total_height * u) / 2
        self.grid_left = board_left + fit.numbers_width * u
        self.grid_top = board_top + fit.numbers_height * u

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
        """Forgets what was going on with the grid before: another level or another try starts."""
        self.hover = None
        self.hinted = None
        self.won_at = None
        self.erasing = False
        self.stroke_button = None
        self.place_board()
        level = self.game.level
        self.message = TIPS["start"] if level == 1 else TIPS["fade"] if level == 2 else ""

    def open_level(self, level=None):
        """Shows a level, or the current one from its start."""
        if level is None or level in range(1, len(self.game.levels) + 1):
            self.game.start(level)
            self.save_board()
            self.reset_board()
            self.draw_static()
            self.draw()

    def get_cell(self, x, y, clamp=False):
        """Returns the row and column of the cell at a point of the window, or None.

        With clamp, a point beside the grid counts as the nearest cell, to go on with a drag.
        """
        g = self.game
        row = math.floor((y - self.grid_top) / self.cell)
        column = math.floor((x - self.grid_left) / self.cell)
        if clamp:
            return min(max(row, 0), g.rows - 1), min(max(column, 0), g.columns - 1)
        return (row, column) if 0 <= row < g.rows and 0 <= column < g.columns else None

    def get_kind(self, number):
        """Returns what a button of the mouse sets: the left one the tool, the right one the other."""
        other = MARKED if self.tool == FILLED else FILLED
        return self.tool if number == 1 else other

    def on_move(self, event):
        hover = None if self.game.won else self.get_cell(event.x, event.y)
        tags = self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if hover is not None or "switch" in tags or "tool" in tags else "")
        if self.game.stroke is None:
            self.set_hover(hover)

    def on_leave(self, event):
        if self.game.stroke is None:
            self.set_hover(None)

    def set_hover(self, hover):
        """Tints the row and the column of the cell under the pointer."""
        if hover != self.hover:
            old, self.hover = self.hover, hover
            self.redraw_cells(self.get_cross(old) | self.get_cross(hover))

    def get_cross(self, cell):
        """Returns the cells of the row and the column of a cell."""
        if cell is None:
            return set()
        g, (row, column) = self.game, cell
        return {(row, c) for c in range(g.columns)} | {(r, column) for r in range(g.rows)}

    def cancel_erase(self):
        """Takes back the question to erase the progress. Returns whether it was showing."""
        asking = self.erasing
        if asking:
            self.erasing = False
            self.message = ""
            self.draw_numbers()
        return asking

    def on_press(self, event):
        # Any click but a second E answers the question to erase the progress: no.
        self.cancel_erase()
        # A click on the switch or the tool buttons must not count as a click on the board.
        tags = self.canvas.gettags("current")
        if "switch" in tags:
            self.toggle_theme()
        elif "tool" in tags:
            self.set_tool(FILLED if "fill" in tags else MARKED)
        elif self.game.won:
            self.next_level()
        else:
            cell = self.get_cell(event.x, event.y)
            # A second button while a stroke runs does nothing, and neither does its release.
            if cell is not None and self.game.stroke is None:
                self.stroke_button = event.num
                self.hinted = None
                self.message = ""
                self.set_hover(cell)
                self.redraw_cells(self.game.begin(*cell, self.get_kind(event.num)))
                self.draw_numbers()

    def on_drag(self, event):
        g = self.game
        if g.stroke is not None:
            cell = self.get_cell(event.x, event.y, clamp=True)
            self.set_hover(cell)
            self.redraw_cells(g.drag(*cell))

    def on_release(self, event):
        g = self.game
        if g.stroke is None or event.num != self.stroke_button:
            return
        if g.end():
            self.save_board()
        self.draw_clues()
        if g.won:
            self.win()
        self.draw_numbers()

    def set_tool(self, tool):
        """Chooses what the left button sets: filled or marked cells."""
        self.tool = tool
        self.draw_static()
        self.draw()

    def on_key(self, event):
        g = self.game
        key = get_key(event)
        asked = self.erasing
        if key != "e" or not asked:
            self.cancel_erase()
        if key == "escape":
            self.root.destroy()
        elif key == "t":
            self.toggle_theme()
        elif key == "m":
            self.set_tool(MARKED if self.tool == FILLED else FILLED)
        elif key == "e":
            # The first E asks, under the grid, also when a level is cleared. Another E at once erases.
            if asked:
                self.erase_progress()
            else:
                self.erasing = True
                self.message = TIPS["erase"]
                self.draw_numbers()
        elif key == "r":
            self.open_level()
        elif key in ("left", "right"):
            self.open_level(g.level + (1 if key == "right" else -1))
        elif g.won:
            if key in ("space", "return"):
                self.next_level()
        elif key in ("u", "backspace"):
            g.undo()
            self.save_board()
            self.hinted, self.message = None, ""
            self.draw()
        elif key == "h":
            self.show_hint()

    def next_level(self):
        if self.won_at is None or time.perf_counter() > self.won_at + WIN_TIME:
            self.game.next_level()
            self.open_level(self.game.level)

    def show_hint(self):
        """Sets a cell that logic decides now and rings it."""
        g = self.game
        hint = g.hint()
        if hint is None:
            return
        self.save_board()
        self.hinted = (hint.row, hint.column)
        if hint.line is None:
            self.message = TIPS["wrong"]
        else:
            kind, index = hint.line
            what = "is filled" if hint.value == FILLED else "is empty"
            self.message = f"{kind.capitalize()} {index + 1} decides it: the cell {what}."
        self.draw()
        if g.won:
            self.win()

    def win(self):
        """Saves the stars of a cleared level and lets the picture show."""
        g = self.game
        best = dict(self.progress.get("stars", {}))
        level = str(g.level)
        best[level] = max(g.stars, best.get(level, 0))
        self.remember(stars=best)
        self.hinted = None
        self.won_at = time.perf_counter()
        self.hover = None
        self.animate()

    def animate(self):
        """Draws the cells again and again while the picture shows."""
        if self.animation_id is not None:
            self.root.after_cancel(self.animation_id)
            self.animation_id = None
        self.redraw_cells(None)
        if self.won_at is not None and time.perf_counter() < self.won_at + WIN_TIME:
            self.animation_id = self.root.after(FRAME_MS, self.animate)
        else:
            self.draw_numbers()

    def get_win_progress(self):
        """Returns how far the picture has shown, from 0 to 1. It is 0 while the level is played."""
        if self.won_at is None:
            return 0
        return min((time.perf_counter() - self.won_at) / WIN_TIME, 1)

    def draw_cell(self, row, column, progress):
        """Draws one cell: its ground, then its fill or its cross, and the ring of a hint."""
        c, g, k, u = self.canvas, self.game, self.colors, self.u
        tag = f"cell{row}_{column}"
        c.delete(tag)
        x0 = self.grid_left + column * self.cell
        y0 = self.grid_top + row * self.cell
        gap = max(1, 1.5 * u)
        box = (x0 + gap, y0 + gap, x0 + self.cell - gap, y0 + self.cell - gap)
        radius = max(2, self.cell * 0.14)
        state = g.grid[row][column]
        ground = k["cell"]
        if self.hover is not None and (row == self.hover[0] or column == self.hover[1]):
            ground = k["hover"]
        ground = mix_color(ground, k["board"], progress)
        create_round_rect(c, *box, radius, fill=ground, outline="", tags=tag)
        if state == FILLED:
            ink = k["inks"][(g.level - 1) % len(k["inks"])]
            create_round_rect(c, *box, radius, fill=mix_color(k["inks"][0], ink, progress), outline="", tags=tag)
        elif state == MARKED and progress < 0.5:
            cross = self.cell * 0.2
            cx, cy = x0 + self.cell / 2, y0 + self.cell / 2
            color = mix_color(k["cross"], k["board"], 2 * progress)
            for sign in (1, -1):
                c.create_line(
                    cx - cross, cy - sign * cross, cx + cross, cy + sign * cross,
                    fill=color, width=max(1.5, self.cell * 0.09), capstyle=tk.ROUND, tags=tag,
                )
        if self.hinted == (row, column):
            c.create_oval(*box, outline=k["accent"], width=max(2, 2.5 * u), tags=tag)
        c.tag_lower(tag, "guides")

    def redraw_cells(self, cells):
        """Draws some cells again, or all of them if cells is None."""
        g = self.game
        progress = ease(self.get_win_progress())
        # The guide lines fade as the picture shows.
        self.canvas.itemconfigure("guides", fill=mix_color(self.colors["frame"], self.colors["board"], progress))
        if cells is None:
            cells = [(r, c) for r in range(g.rows) for c in range(g.columns)]
        for row, column in cells:
            self.draw_cell(row, column, progress)

    def draw_static(self):
        """Draws what changes only with the theme or the level: the board, the cards and the labels."""
        c, k, f, s, u = self.canvas, self.colors, self.fonts, self.scale, self.u
        c.delete("all")
        x0, y0, x1, y1 = self.card_box
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(16), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(16), fill=k["board"], outline=k["frame"], width=max(1, s(1.5)))
        x, y = self.title_xy
        c.create_text(x, y - s(2), text="NONO", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="GRAM", fill=k["accent"], font=f["title"], anchor="nw")
        for box, label in ((self.level_box, "LEVEL"), (self.keys_box, "CONTROLS")):
            self.draw_card(box)
            c.create_text(
                box[0] + s(16), box[1] + s(16), text=label, fill=k["muted"], font=f["label"], anchor="nw"
            )
        # The tool: what the left button sets. The right button sets the other one.
        x0, y0, x1, y1 = self.level_box
        c.create_line(x0 + s(16), y0 + s(96), x1 - s(16), y0 + s(96), fill=k["line"], width=max(1, s(1)))
        c.create_text(x0 + s(16), y0 + s(108), text="LEFT BUTTON", fill=k["muted"], font=f["label"], anchor="nw")
        half = (x1 - x0 - s(32) - s(6)) / 2
        for index, (tool, name) in enumerate(((FILLED, "fill"), (MARKED, "mark"))):
            left = x0 + s(16) + index * (half + s(6))
            top, bottom = y0 + s(128), y0 + s(156)
            chosen = self.tool == tool
            tags = ("tool", name)
            create_round_rect(
                c, left, top, left + half, bottom, s(8), fill=k["accent"] if chosen else k["keycap"],
                outline="", tags=tags,
            )
            c.create_text(
                left + half / 2, (top + bottom) / 2, text=name.capitalize(),
                fill=k["board"] if chosen else k["text"], font=f["key"], tags=tags,
            )
        # The keys, drawn as keycaps.
        x0, y0, x1, y1 = self.keys_box
        y = y0 + s(46)
        for keys, action in CONTROLS:
            x = x0 + s(16)
            for key in keys:
                width = max(s(22), f["key"].measure(key) + s(12))
                create_round_rect(c, x, y - s(9), x + width, y + s(13), s(5), fill=k["keyedge"], outline="")
                create_round_rect(c, x, y - s(11), x + width, y + s(11), s(5), fill=k["keycap"], outline="")
                c.create_text(x + width / 2, y, text=key, fill=k["text"], font=f["key"])
                x += width + s(4)
            c.create_text(x0 + s(76), y, text=action, fill=k["muted"], font=f["small"], anchor="w")
            y += s(22.5)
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
        self.draw_guides()

    def draw_guides(self):
        """Draws the lines that mark every GUIDE cells, which help to count along a line."""
        c, g, k, u = self.canvas, self.game, self.colors, self.u
        width = max(1, 1.5 * u)
        for column in range(GUIDE, g.columns, GUIDE):
            x = self.grid_left + column * self.cell
            c.create_line(x, self.grid_top, x, self.grid_top + g.rows * self.cell, fill=k["frame"], width=width, tags="guides")
        for row in range(GUIDE, g.rows, GUIDE):
            y = self.grid_top + row * self.cell
            c.create_line(self.grid_left, y, self.grid_left + g.columns * self.cell, y, fill=k["frame"], width=width, tags="guides")
        # Always there, so that the cells are drawn below them.
        c.create_line(0, 0, 0, 0, tags="guides")

    def draw_card(self, box, tags=()):
        """Draws a card: a rounded panel with a soft shadow below it."""
        x0, y0, x1, y1 = box
        s = self.scale
        create_round_rect(self.canvas, x0, y0 + s(3), x1, y1 + s(3), s(12), fill=self.colors["shadow"], outline="", tags=tags)
        create_round_rect(self.canvas, x0, y0, x1, y1, s(12), fill=self.colors["card"], outline="", tags=tags)

    def draw(self):
        """Draws what changes as the game goes on: the cells, the numbers and the messages."""
        self.redraw_cells(None)
        self.draw_clues()
        self.draw_numbers()
        if self.won_at is not None:
            self.animate()

    def draw_clues(self):
        """Draws the numbers beside the rows and above the columns. Those of a line that is right fade."""
        c, g, k, u = self.canvas, self.game, self.colors, self.u
        c.delete("clues")
        fit = self.fit
        font = self.get_clue_font(fit.font)
        slot_width, slot_height = round(fit.font * 1.5) * u, round(fit.font * 1.35) * u
        done_color = mix_color(k["text"], k["board"], 0.8)
        for kind, count in (("row", g.rows), ("column", g.columns)):
            for index in range(count):
                clues = (g.row_clues if kind == "row" else g.column_clues)[index]
                color = done_color if g.is_done(kind, index) else k["text"]
                for place, clue in enumerate(reversed(clues)):
                    if kind == "row":
                        x = self.grid_left - 6 * u - (place + 0.5) * slot_width
                        y = self.grid_top + (index + 0.5) * self.cell
                    else:
                        x = self.grid_left + (index + 0.5) * self.cell
                        y = self.grid_top - 6 * u - (place + 0.5) * slot_height
                    c.create_text(x, y, text=str(clue), fill=color, font=font, tags="clues")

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
            x0 + s(16), y0 + s(32), text=str(g.level), fill=k["text"], font=f["big"], anchor="nw", tags="numbers"
        )
        c.create_text(
            x0 + s(16), y0 + s(70), text=f"{g.columns} × {g.rows}", fill=k["muted"], font=f["small"],
            anchor="nw", tags="numbers",
        )
        self.draw_stars(x1 - s(47), y0 + s(58), s(9), g.stars, "numbers")
        best = self.progress.get("stars", {}).get(str(g.level))
        if best:
            c.create_text(
                x1 - s(16), y0 + s(16), text=f"Best: {best}", fill=k["muted"], font=f["small"], anchor="ne", tags="numbers"
            )
        x0, _, x1, y1 = self.card_box
        middle, center = (x0 + x1) / 2, y1 - s(INSET + STRIP / 2)
        if g.won and not self.erasing:
            ink = k["inks"][(g.level - 1) % len(k["inks"])]
            name = c.create_text(middle, center - s(11), text=g.name, fill=ink, font=f["overlay"], tags="numbers")
            _, _, right, _ = c.bbox(name)
            self.draw_stars(right + s(52), center - s(11), s(11), g.stars, "numbers")
            last = g.level == len(g.levels)
            hint = "That was the last level. Click for the first" if last else "Click for the next level"
            c.create_text(middle, center + s(20), text=hint, fill=k["muted"], font=f["small"], tags="numbers")
        else:
            c.create_text(middle, center, text=self.message, fill=k["text"], font=f["body"], tags="numbers")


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
    keys = ["h", "t", "m", "u", "r", "e", "t", "right", "left", "m"]

    def click(row, column, number, motion=0):
        """Presses on a cell, drags to another one and lets go, as the mouse does."""
        x = app.grid_left + (column + 0.5) * app.cell
        y = app.grid_top + (row + 0.5) * app.cell
        app.on_move(SimpleNamespace(x=x, y=y))
        app.on_press(SimpleNamespace(x=x, y=y, num=number))
        if motion:
            app.on_drag(SimpleNamespace(x=x + motion * app.cell, y=y, num=number))
        app.on_release(SimpleNamespace(x=x, y=y, num=number))

    def press(count=0):
        if count < 300:
            if count % 60 == 0:
                # Levels from the whole game, so that the small and the large boards are drawn.
                app.open_level(1 + count * len(app.game.levels) // 300)
            g = app.game
            step = count % 60
            if step < g.rows:
                # Fill the runs of one row of the picture by dragging along them.
                for match in re.finditer(f"{FILLED}+", g.picture[step]):
                    click(step, match.start(), 1, match.end() - match.start() - 1)
            elif step == g.rows + 1:
                click(0, 0, 3, g.columns - 1)
            elif step == g.rows + 2:
                app.show_hint()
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
