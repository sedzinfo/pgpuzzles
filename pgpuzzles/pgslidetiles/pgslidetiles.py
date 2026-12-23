"""Slide Tiles: a sliding tile puzzle written with Python and tkinter.

Numbered tiles lie in a square frame with one gap. Click a tile in the row or column of the gap to
slide it, and the tiles between, into the gap. The arrow keys slide the tile beside the gap. A level
is cleared when the tiles are in order, with the gap in the last place.

Run it with `python -m pgpuzzles.pgslidetiles` in the top folder of the repository. It needs only
the Python standard library, pgpuzzles/helpers.py, pgpuzzles/window.py and levels.txt in the
same folder. With `--smoke-test` it plays by itself for a few seconds and closes, as the build
workflow runs it.
"""

import colorsys
import functools
import heapq
import math
import time
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.helpers import create_round_rect, ease, get_key, mix_color
from pgpuzzles.window import BASE_THEMES, ERASE_TIP, INSET, GameWindow, catch_errors, run_game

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

# The space between tiles and the roundness of their corners, in the same pixels.
TILE_SPACE = 9
TILE_ROUND = 14

# Animation, in seconds: a tile slides to its place in SLIDE_TIME.
SLIDE_TIME = 0.12
FRAME_MS = 15

THEMES = {
    "dark": {
        **BASE_THEMES["dark"],
        "slot": "#18212a",
        "ink": "#12171d",
        "saturation": 0.5,
        "value": 0.92,
    },
    "light": {
        **BASE_THEMES["light"],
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
    "erase": ERASE_TIP,
}

# The rows of the Controls card. window.py adds the rows of T, E and Esc after them.
CONTROLS = [
    (["Click"], "Slide"),
    (["←", "↑", "↓", "→"], "Move tile"),
    (["U"], "Undo"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["PgUp", "PgDn"], "Other level"),
]

Level = namedtuple("Level", "tiles fewest solution")
Slide = namedtuple("Slide", "tile start end")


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


class App(GameWindow):
    """The window: draws the game and passes the clicks and keys to it."""

    THEMES = THEMES
    TITLE = "Slide Tiles"
    SIDE = 230

    def __init__(self, root, progress_file=None):
        super().__init__(root, Game(), progress_file)
        self.animation_id = None
        self.open_window(*self.get_design_size(BOARD_WIDTH, BOARD_HEIGHT))
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_move)
        root.bind("<Key>", self.on_key)
        self.reset_board()
        self.apply_theme()

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        self.make_side_layout(BOARD_WIDTH, BOARD_HEIGHT)

    def make_fonts(self):
        super().make_fonts()
        # The number on a tile is a third of the width of the tile, so each size of board has its own font.
        self.tile_fonts = {
            size: self.make_font(BOARD_SIZE / size * 0.38, "bold")
            for size in {get_size(level.tiles) for level in self.game.levels}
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

    def reset_board(self):
        """Forgets what was going on with the tiles before: another level or another try starts."""
        self.slides = {}
        self.hover = None
        self.marked = None
        self.place_tiles()
        self.message = TIPS["slide"] if self.game.level == 1 else TIPS["order"] if self.game.level == 2 else ""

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
        if self.handle_key(key):
            return
        if key in ("prior", "next"):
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
            self.remember_stars()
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

        self.draw_controls(CONTROLS, 52, 28, 124)
        self.draw_theme_switch()

    def draw(self):
        """Draws what changes as the game goes on: the tiles, the numbers and the messages."""
        self.canvas.delete("overlay")
        self.draw_tiles()
        self.draw_numbers()
        self.animate()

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

    def get_overlay_center(self):
        """Returns where the card of a cleared level goes: the middle of the tiles, above the message."""
        x, y = super().get_overlay_center()
        return x, y - self.scale(MESSAGE_HEIGHT / 2)


def run_smoke_test(root, app):
    """Plays by itself for a few seconds, then closes; returns the errors met."""
    errors = catch_errors(root)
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
    return errors


def main():
    run_game(App, run_smoke_test, PROGRESS_FILE)


if __name__ == "__main__":
    main()
