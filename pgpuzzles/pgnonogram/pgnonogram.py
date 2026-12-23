"""Nonogram: a picture logic puzzle, written with Python and tkinter.

The numbers beside a row and above a column give the lengths of the runs of filled cells in that
line, in order. Click a cell to fill it, right click to mark a cell you know is empty, and drag
to do several cells of a line at once. A level is cleared when every line fits its numbers: the
picture shows then, with its name.

Run it with `python -m pgpuzzles.pgnonogram` in the top folder of the repository. It needs only the
Python standard library, pgpuzzles/helpers.py, pgpuzzles/window.py and levels.txt. With `--smoke-test`
it plays by itself for a few seconds and closes, as the build workflow runs it.
"""

import math
import re
import time
import tkinter as tk
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.helpers import create_round_rect, ease, get_key, mix_color
from pgpuzzles.window import BASE_THEMES, ERASE_TIP, INSET, GameWindow, catch_errors, run_game

LEVELS_FILE = Path(__file__).with_name("levels.txt")
PROGRESS_FILE = Path.home() / ".nonogram.json"

# A cell is unknown, filled or marked as empty. A line is a string with a character for each cell.
UNKNOWN, FILLED, MARKED = ".", "#", "x"

# A level gives three stars. Each hint takes one out, and the last star always stays. There are no
# lives: you can fill and mark as you like, and a wrong cell costs nothing until you ask for a hint.
STARS = 3

# The layout in pixels at 100% size. The window scales it to suit the screen.
BOARD_WIDTH, BOARD_HEIGHT = 680, 640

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
        **BASE_THEMES["dark"],
        "cell": "#1a1e2a",
        "hover": "#262c3d",
        "cross": "#6b7490",
        # The colors of the pictures. The first one is the color of a cell while you play.
        "inks": ("#6fa8ff", "#f5c542", "#6dd3a0", "#ff8f6b", "#c792ea", "#4fd1d9"),
    },
    "light": {
        **BASE_THEMES["light"],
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
    "erase": ERASE_TIP,
}

# The rows of the Controls card. window.py adds the rows of T, E and Esc after them.
CONTROLS = [
    (["Click"], "Fill a cell"),
    (["Right click"], "Mark empty"),
    (["Drag"], "A whole line"),
    (["U"], "Undo"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["←", "→"], "Other level"),
    (["M"], "Fill or mark"),
]

# A level: its name, its picture as a tuple of rows of # and ., and how hard it is.
Level = namedtuple("Level", "name picture difficulty")
# What the line solver found: the grid, whether it is solved, and how much work it took.
Solution = namedtuple("Solution", "grid solved passes steps hard")
# A hint: the cell, what it is set to, and the line that decides it, such as ("row", 3).
Hint = namedtuple("Hint", "row column value line")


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

        If a cell is wrong, it sets that one right. Otherwise it looks for the row or column where
        the cells that are known decide the most cells, and sets the first of them. It costs a star.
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
        """Returns a Hint for the first cell of the line that decides the most cells now, or None.

        Rows come before columns, and a lower line before a higher one, when two lines decide as many.
        """
        best, found = 0, None
        for kind in ("row", "column"):
            for index in range(self.rows if kind == "row" else self.columns):
                line = self.get_line(kind, index)
                clues = (self.row_clues if kind == "row" else self.column_clues)[index]
                new = solve_line(clues, line)
                decided = count_decided(line, new)
                if decided > best:
                    best, found = decided, (kind, index, line, new)
        if found is None:
            return None
        kind, index, line, new = found
        place = next(place for place, (old, cell) in enumerate(zip(line, new)) if old != cell)
        row, column = (index, place) if kind == "row" else (place, index)
        return Hint(row, column, new[place], (kind, index))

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


class App(GameWindow):
    """The window: draws the game and passes the clicks and keys to it."""

    THEMES = THEMES
    TITLE = "Nonogram"
    LEVEL_BOTTOM = 254
    KEYS_TOP = 268

    def __init__(self, root, progress_file=None):
        super().__init__(root, Game(), progress_file)
        self.tool = FILLED
        self.animation_id = None
        self.open_window(*self.get_design_size(BOARD_WIDTH, BOARD_HEIGHT))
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

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        self.make_side_layout(BOARD_WIDTH, BOARD_HEIGHT)

    def make_fonts(self):
        """Makes the fonts of the window, and empties the cache of the clue fonts."""
        super().make_fonts()
        self.clue_fonts = {}

    def get_clue_font(self, size):
        """Returns the font of the numbers beside the grid, for this size at 100%."""
        if size not in self.clue_fonts:
            self.clue_fonts[size] = self.make_font(size, "bold")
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

    def is_asking_erase(self):
        """Returns whether the question to erase the progress shows, also on a cleared level."""
        return self.erasing

    def ask_erase(self):
        """Shows the question to erase the progress, under the grid."""
        self.erasing = True
        self.message = TIPS["erase"]
        self.draw_numbers()

    def cancel_erase(self):
        """Takes back the question whether to erase the progress."""
        if self.erasing:
            self.erasing = False
            self.message = ""
            self.draw_numbers()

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
        if self.handle_key(key):
            return
        if key == "m":
            self.set_tool(MARKED if self.tool == FILLED else FILLED)
        elif g.stroke is not None and key in ("left", "right", "u", "backspace", "h"):
            # These wait until the button is released, so the stroke is not cut off.
            return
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
        self.remember_stars()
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
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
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
        self.draw_controls(CONTROLS, 46, 22.5, 96)
        self.draw_theme_switch()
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


def run_smoke_test(root, app):
    """Plays by itself for a few seconds, then closes; returns the errors met."""
    errors = catch_errors(root)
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
    return errors


def main():
    run_game(App, run_smoke_test, PROGRESS_FILE)


if __name__ == "__main__":
    main()
