"""Slide Tiles: a sliding tile puzzle written with Python and tkinter.

Numbered tiles lie in a square frame with one gap. Click a tile in the row or column of the gap to
slide it, and the tiles between, into the gap. The arrow keys slide the tile beside the gap. A level
is cleared when the tiles are in order, with the gap in the last place.

Run it with `python pgslidetiles.py`. It needs only the Python standard library, and levels.txt in
the same folder. With `--smoke-test` it plays by itself for a few seconds and closes, as the build
workflow runs it.
"""

import colorsys
import ctypes
import functools
import heapq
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
PROGRESS_FILE = Path.home() / ".slidetiles.json"

# A position is a tuple of the tiles in the cells of the frame, row by row from the top left. The
# gap is 0. The tiles are in order when each tile is in the cell with its number minus one.
# A click that slides several tiles counts one move for each tile.

# A level gives three stars. One goes out when the moves exceed the fewest possible by each of
# these factors, and one for each hint. The last star always stays.
STAR_LIMITS = (1.2, 1.6)

# How long a hint may search, in seconds, for a way back to the known way to the end.
HINT_SECONDS = 0.4

# The layout in pixels at 100% size. The window scales it to suit the screen. The tiles lie in a
# square of BOARD_SIZE, and the message goes under it.
BOARD_SIZE = 560
MESSAGE_HEIGHT = 46
BOARD_WIDTH, BOARD_HEIGHT = BOARD_SIZE, BOARD_SIZE + MESSAGE_HEIGHT
INSET = 18
PAD = 22
GAP = 20
SIDE = 230
DESIGN_HEIGHT = 2 * PAD + BOARD_HEIGHT + 2 * INSET

# The space between tiles and the roundness of their corners, in the same pixels.
TILE_SPACE = 9
TILE_ROUND = 14

# Animation, in seconds: a tile slides to its place in SLIDE_TIME.
SLIDE_TIME = 0.12
FRAME_MS = 15

THEMES = {
    "dark": {
        "page": "#171d24",
        "card": "#212a34",
        "shadow": "#10151a",
        "frame": "#4a5a6c",
        "board": "#0e1318",
        "line": "#2c3844",
        "keycap": "#303d4a",
        "keyedge": "#1a222a",
        "track": "#38485a",
        "knob": "#171d24",
        "text": "#eaf0f5",
        "muted": "#8796a6",
        "accent": "#ff7a59",
        "slot": "#18212a",
        "ink": "#12171d",
        "saturation": 0.5,
        "value": 0.92,
    },
    "light": {
        "page": "#e3e9ee",
        "card": "#f8fafc",
        "shadow": "#c9d3dc",
        "frame": "#8497a8",
        "board": "#ffffff",
        "line": "#e2e8ee",
        "keycap": "#e6ecf1",
        "keyedge": "#cbd5dd",
        "track": "#c4cfd9",
        "knob": "#ffffff",
        "text": "#1a2430",
        "muted": "#586878",
        "accent": "#e04a1f",
        "slot": "#edf1f5",
        "ink": "#ffffff",
        "saturation": 0.72,
        "value": 0.64,
    },
}

TIPS = {
    "slide": "Click a tile in the row or column of the gap, or use the arrow keys.",
    "order": "Put the tiles in order, with the gap in the last place.",
    "hint": "The tile to slide next is marked.",
    "erase": "Press E again to erase your stars and start again from level 1.",
}

CONTROLS = [
    (["Click"], "Slide"),
    (["←", "↑", "↓", "→"], "Move tile"),
    (["U"], "Take back"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["PgUp", "PgDn"], "Other level"),
    (["T"], "Theme"),
    (["E"], "Erase progress"),
    (["Esc"], "Quit"),
]

Level = namedtuple("Level", "tiles fewest solution")
Slide = namedtuple("Slide", "tile start end")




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




@functools.lru_cache(maxsize=None)
def get_goal(size):
    """Returns the position in which the tiles are in order."""
    return tuple(range(1, size * size)) + (0,)


@functools.lru_cache(maxsize=None)
def get_neighbors(size):
    """Returns, for each cell, the numbers of the cells right beside it."""
    result = []
    for cell in range(size * size):
        row, column = divmod(cell, size)
        beside = [cell - size] * (row > 0) + [cell + size] * (row < size - 1)
        beside += [cell - 1] * (column > 0) + [cell + 1] * (column < size - 1)
        result.append(tuple(beside))
    return tuple(result)


@functools.lru_cache(maxsize=None)
def get_distances(size):
    """Returns the table of distances: how many cells a tile is from its place, in each cell."""
    table = [[0] * size * size]
    for tile in range(1, size * size):
        home_row, home_column = divmod(tile - 1, size)
        table.append([
            abs(cell // size - home_row) + abs(cell % size - home_column) for cell in range(size * size)
        ])
    return tuple(map(tuple, table))


def get_size(tiles):
    """Returns how many cells wide a position is."""
    return math.isqrt(len(tiles))


def is_solvable(tiles):
    """Tells whether the tiles can be put in order. Half of all positions can't.

    A move of one tile changes how many pairs are in the wrong order (the inversions) by an even
    number on a board of odd width, and keeps the parity of inversions plus the gap's row on a
    board of even width.
    """
    size = get_size(tiles)
    order = [tile for tile in tiles if tile]
    inversions = sum(a > b for i, a in enumerate(order) for b in order[i + 1:])
    if size % 2:
        return inversions % 2 == 0
    return (inversions + size - tiles.index(0) // size) % 2 == 1


def swap_gap(tiles, tile):
    """Returns the position after a tile beside the gap slides into it."""
    cell, gap = tiles.index(tile), tiles.index(0)
    moved = list(tiles)
    moved[cell], moved[gap] = 0, tile
    return tuple(moved)


@functools.lru_cache(maxsize=None)
def count_line_conflicts(line, number, is_row):
    """Returns the moves a row or a column costs beyond the distances of its tiles.

    Two tiles of a line conflict if both belong in it, but in the other order: one of them has to
    leave the line and come back, which costs two more moves. The fewest tiles to remove so that
    none conflict are those not in the longest run that is in order.
    """
    size = len(line)
    places = [
        (tile - 1) % size if is_row else (tile - 1) // size
        for tile in line if tile and ((tile - 1) // size if is_row else (tile - 1) % size) == number
    ]
    longest = []
    for place in places:
        longest.append(1 + max((run for run, before in zip(longest, places) if before < place), default=0))
    return 2 * (len(places) - max(longest, default=0))


def estimate_moves(tiles):
    """Returns a number of moves that no way to the end can do with fewer.

    It is the sum of the distances of the tiles from their places, plus two for each conflict in a
    row or a column (the linear conflict).
    """
    size = get_size(tiles)
    table = get_distances(size)
    total = sum(table[tile][cell] for cell, tile in enumerate(tiles))
    for number in range(size):
        total += count_line_conflicts(tiles[number * size:(number + 1) * size], number, True)
        total += count_line_conflicts(tiles[number::size], number, False)
    return total


class TooHard(Exception):
    """The search for the fewest moves stopped, because it looked at too many positions."""


def solve(tiles, most=None):
    """Returns the fewest tiles to slide, one at a time, that put the tiles in order.

    This is an IDA* search: it tries all ways of a length, and when none ends, of a length that is
    two more. The estimate of the moves still needed is estimate_moves(), kept up to date from one
    position to the next. The search stops with TooHard after most positions, if most is given.
    """
    size = get_size(tiles)
    neighbors, table = get_neighbors(size), get_distances(size)
    board = list(tiles)
    rows = [count_line_conflicts(tuple(board[n * size:(n + 1) * size]), n, True) for n in range(size)]
    columns = [count_line_conflicts(tuple(board[n::size]), n, False) for n in range(size)]
    way = []
    looked = 0

    def search(spent, bound, gap, last, distance, conflicts):
        """Returns -1 if a way to the end is in way, else the least length above bound that is possible."""
        nonlocal looked
        if spent + distance + conflicts > bound:
            return spent + distance + conflicts
        if distance == 0:
            return -1
        looked += 1
        if most is not None and looked > most:
            raise TooHard
        least = 1 << 30
        gap_row, gap_column = divmod(gap, size)
        for cell in neighbors[gap]:
            if cell == last:
                continue
            tile = board[cell]
            new_distance = distance + table[tile][gap] - table[tile][cell]
            board[gap], board[cell] = tile, 0
            row, column = divmod(cell, size)
            if row == gap_row:
                # Sliding sideways: the row changes, and the tile goes from one column to the next.
                old = rows[row] + columns[column] + columns[gap_column]
                new_row = count_line_conflicts(tuple(board[row * size:(row + 1) * size]), row, True)
                new_a = count_line_conflicts(tuple(board[column::size]), column, False)
                new_b = count_line_conflicts(tuple(board[gap_column::size]), gap_column, False)
                saved = (rows[row], columns[column], columns[gap_column])
                rows[row], columns[column], columns[gap_column] = new_row, new_a, new_b
                new = new_row + new_a + new_b
            else:
                old = columns[column] + rows[row] + rows[gap_row]
                new_column = count_line_conflicts(tuple(board[column::size]), column, False)
                new_a = count_line_conflicts(tuple(board[row * size:(row + 1) * size]), row, True)
                new_b = count_line_conflicts(tuple(board[gap_row * size:(gap_row + 1) * size]), gap_row, True)
                saved = (columns[column], rows[row], rows[gap_row])
                columns[column], rows[row], rows[gap_row] = new_column, new_a, new_b
                new = new_column + new_a + new_b
            way.append(tile)
            found = search(spent + 1, bound, cell, gap, new_distance, conflicts - old + new)
            if found == -1:
                return -1
            least = min(least, found)
            way.pop()
            board[gap], board[cell] = 0, tile
            if row == gap_row:
                rows[row], columns[column], columns[gap_column] = saved
            else:
                columns[column], rows[row], rows[gap_row] = saved
        return least

    distance = sum(table[tile][cell] for cell, tile in enumerate(tiles))
    conflicts = sum(rows) + sum(columns)
    bound = distance + conflicts
    while search(0, bound, board.index(0), -1, distance, conflicts) != -1:
        bound += 2
    return way


def follow_way(tiles, way):
    """Returns the positions on a way, from the first position to the last."""
    positions = [tiles]
    for tile in way:
        positions.append(swap_gap(positions[-1], tile))
    return positions


def make_route(tiles, way):
    """Returns a dictionary of the positions on a way, each with the tile to slide next."""
    return dict(zip(follow_way(tiles, way), way))


def find_route_back(tiles, route, most=30000):
    """Returns the way from a position to the nearest position of a route, or None.

    This is a breadth-first search that looks at no more than most positions.
    """
    parents = {tiles: None}
    queue = [tiles]
    for position in queue:
        if position in route:
            way = []
            while parents[position] is not None:
                position, tile = parents[position]
                way.append(tile)
            return way[::-1]
        if len(parents) > most:
            break
        gap = position.index(0)
        for cell in get_neighbors(get_size(tiles))[gap]:
            after = swap_gap(position, position[cell])
            if after not in parents:
                parents[after] = (position, position[cell])
                queue.append(after)
    return None


def search_loosely(tiles, seconds, weight=3):
    """Returns a way to the end that is not the shortest, or the way to the position that came
    nearest to the end, if the time is up. This is a weighted A* search: it trusts the estimate
    of the moves still needed weight times as much as the moves made."""
    goal = get_goal(get_size(tiles))
    deadline = time.perf_counter() + seconds
    spent = {tiles: 0}
    parents = {tiles: None}
    best = (estimate_moves(tiles), tiles)
    heap = [(weight * best[0], 0, tiles)]
    count = 0
    while heap:
        _, _, position = heapq.heappop(heap)
        if position == goal:
            best = (0, position)
            break
        count += 1
        if count % 128 == 0 and time.perf_counter() > deadline:
            break
        for cell in get_neighbors(get_size(tiles))[position.index(0)]:
            tile = position[cell]
            after = swap_gap(position, tile)
            if after not in spent or spent[position] + 1 < spent[after]:
                spent[after] = spent[position] + 1
                parents[after] = (position, tile)
                estimate = estimate_moves(after)
                best = min(best, (estimate, after))
                heapq.heappush(heap, (spent[after] + weight * estimate, count, after))
    way = []
    position = best[1]
    while parents[position] is not None:
        position, tile = parents[position]
        way.append(tile)
    return way[::-1]


def find_route(tiles, route, seconds=HINT_SECONDS):
    """Returns a route from a position to the end, as a dictionary like make_route().

    It first looks for a short way back to the route that is known. A small board is solved
    exactly. For a position far from the known route, it falls back to a loose search that
    stops after some seconds.
    """
    if get_size(tiles) <= 3:
        return make_route(tiles, solve(tiles))
    back = find_route_back(tiles, route)
    if back is not None:
        position = follow_way(tiles, back)[-1]
        way = back
        while position in route:
            way = way + [route[position]]
            position = swap_gap(position, route[position])
        return make_route(tiles, way)
    return make_route(tiles, search_loosely(tiles, seconds))


def read_level(line):
    """Returns a level from its line in levels.txt. The top of that file explains the format."""
    fewest, tiles, solution = line.split()
    return Level(tuple(int(tile, 16) for tile in tiles), int(fewest), tuple(int(tile, 16) for tile in solution))


def read_levels(path=LEVELS_FILE):
    """Returns the levels of a file: one on each line, except for the lines that start with a #."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [read_level(line) for line in lines if line and not line.startswith("#")]


def fits_start(tiles, start):
    """Tells whether tiles can be a position of the level that starts with start: the same tiles,
    and a position that can be solved."""
    return (
        isinstance(tiles, tuple) and len(tiles) == len(start) and sorted(tiles) == sorted(start)
        and all(isinstance(tile, int) for tile in tiles) and is_solvable(tiles)
    )


class Game:
    """The rules: the tiles of a level, the moves made and the hints given."""

    def __init__(self, level=1, levels=None):
        self.levels = levels or read_levels()
        self.start(level)

    def start(self, level=None):
        """Starts a level, or the current one again."""
        if level is not None:
            self.level = level
        self.tiles, self.fewest, solution = self.levels[self.level - 1]
        self.size = get_size(self.tiles)
        self.history = []
        self.moves = 0
        self.hinted = set()
        # The positions on the way to the end that the hint follows, with the tile to slide next.
        self.route = make_route(self.tiles, solution)

    def get_board(self):
        """Returns how far the level has come, in lists and numbers that JSON can save."""
        return {
            "start": list(self.levels[self.level - 1].tiles),
            "tiles": list(self.tiles),
            "history": [list(tiles) for tiles in self.history],
            "moves": self.moves,
            "hinted": [list(tiles) for tiles in self.hinted],
        }

    def resume(self, board):
        """Goes on with the level where a board from get_board() left it. Returns whether it could.

        A board from another level, or from this one before levels.txt changed, doesn't fit.
        """
        start = self.levels[self.level - 1].tiles
        try:
            tiles = tuple(board["tiles"])
            history = [tuple(position) for position in board["history"]]
            hinted = {tuple(position) for position in board["hinted"]}
            moves = int(board["moves"])
            fits = tuple(board["start"]) == start and all(fits_start(p, start) for p in [tiles, *history, *hinted])
        except (KeyError, TypeError, ValueError):
            return False
        if not fits:
            return False
        self.tiles, self.history, self.moves, self.hinted = tiles, history, moves, hinted
        return True

    @property
    def won(self):
        return self.tiles == get_goal(self.size)

    @property
    def limits(self):
        """The most moves for three stars and for two."""
        return [math.ceil(factor * self.fewest) for factor in STAR_LIMITS]

    @property
    def stars(self):
        return max(1, 3 - sum(self.moves > limit for limit in self.limits) - len(self.hinted))

    def slide(self, cell):
        """Slides the tile in a cell, and the tiles between it and the gap, into the gap.

        Returns the Slides that happened, one for each tile, or None if the rules don't allow it:
        the cell must be in the row or the column of the gap. Each tile slid counts as a move.
        """
        size, gap = self.size, self.tiles.index(0)
        if cell == gap or (cell // size != gap // size and cell % size != gap % size):
            return None
        step = (1 if cell > gap else -1) * (1 if cell // size == gap // size else size)
        slides, tiles = [], list(self.tiles)
        for end in range(gap, cell, step):
            tiles[end] = tiles[end + step]
            slides.append(Slide(tiles[end], end + step, end))
        tiles[cell] = 0
        self.history.append(self.tiles)
        self.tiles = tuple(tiles)
        self.moves += len(slides)
        return slides

    def push(self, row_step, column_step):
        """Slides the tile beside the gap that moves in a direction, such as (0, -1) to the left.

        Returns the Slides, or None if no tile can move that way.
        """
        gap_row, gap_column = divmod(self.tiles.index(0), self.size)
        row, column = gap_row - row_step, gap_column - column_step
        if 0 <= row < self.size and 0 <= column < self.size:
            return self.slide(row * self.size + column)
        return None

    def undo(self):
        """Takes back the last click, which still counts."""
        if self.history and not self.won:
            self.tiles = self.history.pop()

    def hint(self):
        """Returns the tile to slide next, on the way to the end, or None if the level is cleared. It costs a star."""
        if self.won:
            return None
        if self.tiles not in self.route:
            self.route = find_route(self.tiles, self.route)
        # Asking again about the same position is free.
        self.hinted.add(self.tiles)
        return self.route[self.tiles]

    def next_level(self):
        """Starts the next level if this one is cleared. After the last level comes the first."""
        if self.won:
            self.start(self.level % len(self.levels) + 1)


def get_tile_color(tile, size, colors):
    """Returns the color of a tile: a wash that runs from teal over blue and purple to pink, along
    the diagonal of the frame, so that the tiles in order make a smooth picture."""
    row, column = divmod(tile - 1, size)
    hue = (0.5 + 0.45 * (row + column) / (2 * size - 2)) % 1
    red, green, blue = colorsys.hsv_to_rgb(hue, colors["saturation"], colors["value"])
    return f"#{round(red * 255):02x}{round(green * 255):02x}{round(blue * 255):02x}"


def ease(amount):
    """Returns an amount from 0 to 1 that starts and ends slowly, for movements."""
    amount = min(max(amount, 0), 1)
    return amount * amount * (3 - 2 * amount)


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
        root.title("Slide Tiles")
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
            "overlay": font(26, "bold"),
        }
        # The number on a tile is a third of the width of the tile, so each size of board has its own font.
        self.tile_fonts = {
            size: font(BOARD_SIZE / size * 0.38, "bold") for size in {get_size(level.tiles) for level in self.game.levels}
        }

    def place_tiles(self):
        """Works out where the frame of tiles goes, in pixels of the window."""
        left, top, right, _ = self.card_box
        self.pitch = self.u * BOARD_SIZE / self.game.size
        self.frame_xy = ((left + right) / 2 - self.u * BOARD_SIZE / 2, top + self.scale(INSET))

    def get_center(self, cell):
        """Returns the middle of a cell in pixels of the window."""
        row, column = divmod(cell, self.game.size)
        x, y = self.frame_xy
        return x + (column + 0.5) * self.pitch, y + (row + 0.5) * self.pitch

    def get_cell(self, x, y):
        """Returns the number of the cell at a point of the window, or None."""
        column, row = (int((a - b) // self.pitch) for a, b in zip((x, y), self.frame_xy))
        size = self.game.size
        return row * size + column if 0 <= row < size and 0 <= column < size else None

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
        """Forgets what was going on with the tiles before: another level or another try starts."""
        self.slides = {}
        self.hover = None
        self.marked = None
        self.place_tiles()
        self.message = TIPS["slide"] if self.game.level == 1 else TIPS["order"] if self.game.level == 2 else ""

    def open_level(self, level=None):
        """Shows a level, or the current one from its start."""
        if level is None or level in range(1, len(self.game.levels) + 1):
            self.game.start(level)
            self.save_board()
            self.reset_board()
            self.draw_static()
            self.draw()

    def on_move(self, event):
        cell = None if self.game.won else self.get_cell(event.x, event.y)
        hover = cell if cell is not None and self.can_slide(cell) else None
        on_switch = "switch" in self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if hover is not None or on_switch else "")
        if hover != self.hover:
            self.hover = hover
            self.draw_tiles()

    def can_slide(self, cell):
        """Tells whether the tile in a cell is in the row or the column of the gap."""
        size, gap = self.game.size, self.game.tiles.index(0)
        return cell != gap and (cell // size == gap // size or cell % size == gap % size)

    def cancel_erase(self):
        """Takes the question about erasing back, because something else was done."""
        if self.message == TIPS["erase"]:
            self.message = ""
            self.draw_numbers()

    def on_click(self, event):
        self.cancel_erase()
        if "switch" in self.canvas.gettags("current"):
            self.toggle_theme()
        elif self.game.won:
            self.next_level()
        else:
            cell = self.get_cell(event.x, event.y)
            if cell is not None:
                self.show_slides(self.game.slide(cell))

    def on_key(self, event):
        g = self.game
        key = get_key(event)
        if key != "e":
            self.cancel_erase()
        if key == "escape":
            self.root.destroy()
        elif key == "t":
            self.toggle_theme()
        elif key == "e":
            # The first E asks, under the tiles. Another E while the question shows erases.
            if self.message == TIPS["erase"]:
                self.erase_progress()
            else:
                self.message = TIPS["erase"]
                self.draw_numbers()
        elif key == "r":
            self.open_level()
        elif key in ("prior", "next"):
            self.open_level(g.level + (1 if key == "next" else -1))
        elif g.won:
            if key in ("space", "return"):
                self.next_level()
        elif key in ("u", "backspace"):
            g.undo()
            self.save_board()
            self.slides, self.marked, self.message = {}, None, ""
            self.draw()
        elif key == "h":
            self.show_hint()
        elif key in ("left", "right", "up", "down"):
            row, column = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}[key]
            self.show_slides(g.push(row, column))

    def next_level(self):
        if not self.slides:
            self.game.next_level()
            self.open_level(self.game.level)

    def show_hint(self):
        """Marks the tile to slide next."""
        tile = self.game.hint()
        self.save_board()
        self.marked = tile
        self.message = TIPS["hint"] if tile else ""
        self.draw()

    def show_slides(self, slides):
        """Starts the animation of tiles that slid, and keeps the result. Does nothing if slides is None."""
        if slides is None:
            return
        g, now = self.game, time.perf_counter()
        self.save_board()
        for slide in slides:
            self.slides[slide.tile] = (slide.start, now)
        self.marked = None
        self.message = ""
        if g.won:
            best = dict(self.progress.get("stars", {}))
            level = str(g.level)
            best[level] = max(g.stars, best.get(level, 0))
            self.remember(stars=best)
        self.draw_numbers()
        self.animate()

    def animate(self):
        """Draws the tiles again and again until none moves."""
        if self.animation_id is not None:
            self.root.after_cancel(self.animation_id)
            self.animation_id = None
        now = time.perf_counter()
        self.slides = {tile: slide for tile, slide in self.slides.items() if now < slide[1] + SLIDE_TIME}
        self.draw_tiles(now)
        if self.slides:
            self.animation_id = self.root.after(FRAME_MS, self.animate)
        elif self.game.won:
            self.draw_overlay()

    def draw_tiles(self, now=None):
        """Draws the tiles, the gap's slot and the marks on them."""
        c, g, k, u = self.canvas, self.game, self.colors, self.u
        now = now or time.perf_counter()
        c.delete("tiles")
        half = self.pitch / 2 - TILE_SPACE * u / 2
        for cell, tile in enumerate(g.tiles):
            if not tile:
                continue
            x, y = self.get_center(cell)
            if tile in self.slides:
                start, began = self.slides[tile]
                amount = 1 - ease((now - began) / SLIDE_TIME)
                (x0, y0) = self.get_center(start)
                x, y = x + (x0 - x) * amount, y + (y0 - y) * amount
            color = get_tile_color(tile, g.size, k)
            if cell == self.hover:
                color = mix_color(color, "#ffffff" if self.theme == "dark" else "#000000", 0.12)
            edge = mix_color(color, k["board"], 0.35)
            create_round_rect(
                c, x - half, y - half + 3 * u, x + half, y + half + 3 * u, TILE_ROUND * u, fill=edge, outline="", tags="tiles"
            )
            marked = tile == self.marked
            create_round_rect(
                c, x - half, y - half, x + half, y + half, TILE_ROUND * u, fill=color,
                outline=k["accent"] if marked else "", width=4 * u if marked else 0, tags="tiles",
            )
            ink = k["ink"]
            c.create_text(x, y, text=str(tile), fill=ink, font=self.tile_fonts[g.size], tags="tiles")
            if tile == cell + 1:
                # A small dot shows a tile that is in its place.
                dot = 5 * u
                c.create_oval(
                    x + half - 4 * dot, y - half + 2 * dot, x + half - 2 * dot, y - half + 4 * dot,
                    fill=mix_color(color, ink, 0.45), outline="", tags="tiles",
                )
        c.tag_raise("overlay")

    def draw_static(self):
        """Draws what changes only with the theme or the level: the board, the cards and the labels."""
        c, g, k, f, s, u = self.canvas, self.game, self.colors, self.fonts, self.scale, self.u
        c.delete("all")

        # The board: a card with a slot under each cell.
        x0, y0, x1, y1 = self.card_box
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(16), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(16), fill=k["board"], outline=k["frame"], width=max(1, s(1.5)))
        for cell in range(g.size * g.size):
            x, y = self.get_center(cell)
            half = self.pitch / 2 - TILE_SPACE * u / 2
            create_round_rect(c, x - half, y - half, x + half, y + half, TILE_ROUND * u, fill=k["slot"], outline="")

        x, y = self.title_xy
        c.create_text(x, y - s(2), text="SLIDE", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="TILES", fill=k["accent"], font=f["title"], anchor="nw")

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
        y = y0 + s(52)
        for keys, action in CONTROLS:
            x = x0 + s(16)
            for key in keys:
                width = max(s(22), f["key"].measure(key) + s(12))
                create_round_rect(c, x, y - s(9), x + width, y + s(13), s(5), fill=k["keyedge"], outline="")
                create_round_rect(c, x, y - s(11), x + width, y + s(11), s(5), fill=k["keycap"], outline="")
                c.create_text(x + width / 2, y, text=key, fill=k["text"], font=f["key"])
                x += width + s(4)
            c.create_text(x0 + s(124), y, text=action, fill=k["muted"], font=f["small"], anchor="w")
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
        """Draws what changes as the game goes on: the tiles, the numbers and the messages."""
        self.canvas.delete("overlay")
        self.draw_tiles()
        self.draw_numbers()
        self.animate()

    def draw_stars(self, x, y, radius, count, tag):
        """Draws three stars next to each other, with their middle at x. The first count are lit."""
        for star in range(3):
            color = self.colors["accent"] if star < count else self.colors["track"]
            create_star(self.canvas, x + (star - 1) * 2.4 * radius, y, radius, color, tags=tag)

    def draw_numbers(self):
        """Draws the numbers of the side cards and the message under the tiles."""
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
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2 - s(MESSAGE_HEIGHT / 2)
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
    keys = ["h", "t", "u", "left", "r", "e", "t", "up", "next", "down", "prior", "right", "u"]

    def press(count=0):
        if count < 300:
            if count % 60 == 0:
                # Levels from the whole game, so that both sizes of board are drawn.
                app.open_level(1 + count * len(app.game.levels) // 300)
            tile = app.game.hint()
            if tile:
                x, y = app.get_center(app.game.tiles.index(tile))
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
