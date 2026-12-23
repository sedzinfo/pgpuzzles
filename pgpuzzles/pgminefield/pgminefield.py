"""Minefield: a logic game of hidden mines, written with Python and tkinter.

Mines hide under some cells of a grid. Click a cell to open it: it shows how many of the 8 cells
around it hold a mine, and a 0 opens the cells around it too. Right click, or F with the mouse
over a cell, puts a flag where you are sure of a mine. A click on an open number that has as many
flags as its number opens the cells around it that are left. A level is cleared when every cell without
a mine is open. Every level can be solved by logic alone, from the opening it starts with.

Run it with `python -m pgpuzzles.pgminefield` in the top folder of the repository. It needs only the
Python standard library, pgpuzzles/helpers.py, pgpuzzles/window.py and levels.txt. With `--smoke-test`
it plays by itself for a few seconds and closes, as the build workflow runs it.
"""

import functools
import math
import sys
import time
import tkinter as tk
from collections import Counter, defaultdict, namedtuple
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.helpers import create_round_rect, ease, get_key, mix_color
from pgpuzzles.window import BASE_THEMES, ERASE_TIP, INSET, GameWindow, catch_errors, run_game

LEVELS_FILE = Path(__file__).with_name("levels.txt")
PROGRESS_FILE = Path.home() / ".minefield.json"

# A mine you open costs a life. A level starts with LIVES of them, and starts again when they are gone.
LIVES = 3

# A level gives three stars. One goes out when you hit more mines than each of these numbers, and
# one for each hint. The last star always stays.
STAR_LIMITS = (0, 1)

# What the solver may try before it gives up on a group of numbers: the most cells it tries to put a
# mine on. A board that needs more than this is not a level.
MOST_NODES = 20000

# The layout in pixels at 100% size. The window scales it to suit the screen.
BOARD_WIDTH, BOARD_HEIGHT = 680, 600

# The strip under the cells that holds the message, and the largest cell.
STRIP = 46
MOST_CELL = 54

# Animations, in seconds: a cell pops open in POP_TIME, the cells of a cascade follow each other
# RIPPLE seconds apart, and the events of a single cell take EVENT_TIMES.
POP_TIME = 0.16
RIPPLE = 0.025
EVENT_TIMES = {"pop": POP_TIME, "boom": 0.6, "flag": 0.18, "shake": 0.3}
FRAME_MS = 15

THEMES = {
    "dark": {
        **BASE_THEMES["dark"],
        "error": "#ff5d73",
        "tile": "#3b4a86",
        "tile_edge": "#252f5c",
        "tile_hover": "#4d60b0",
        "well": "#1a1e2b",
        "mine": "#ff5d73",
        "boom": "#7a2538",
        "flag": "#ff8a4c",
        "pole": "#dfe3f0",
        "evidence": "#4cc9f0",
        "numbers": ("#5aa9ff", "#4cd08a", "#ff7a7a", "#b48cff", "#ffb04c", "#2fd9d0", "#ff8fd0", "#c4cbe0"),
    },
    "light": {
        **BASE_THEMES["light"],
        "error": "#d6204a",
        "tile": "#9fb2ee",
        "tile_edge": "#7d92d8",
        "tile_hover": "#b6c5f4",
        "well": "#edf0f8",
        "mine": "#d6204a",
        "boom": "#f6b3c1",
        "flag": "#e8501f",
        "pole": "#3a4060",
        "evidence": "#0b7fa8",
        "numbers": ("#1f5fd6", "#16803d", "#d6342f", "#7a3fd1", "#a85200", "#0a8a8a", "#c2257f", "#4a5266"),
    },
}

TIPS = {
    "open": "Click a cell to open it. Right click, or F, flags a mine.",
    "flagged": "This cell has a flag: take it off first, with a right click or F.",
    "hit": "That was a mine. Every level can be solved without guessing: H shows a sure move.",
    "none": "No sure move found from here.",
    "erase": ERASE_TIP,
}

# The rows of the Controls card. window.py adds the rows of T, E and Esc after them.
CONTROLS = [
    (["Click"], "Open, or chord"),
    (["F"], "Flag, or right click"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["←", "→"], "Other level"),
]

# A level: the cells in rows of the given width, the numbers of the cells with a mine, the cell where
# the level opens, and how hard the solver found it (see make_levels.py).
Level = namedtuple("Level", "width height mines opening difficulty multi")
# What the solver proves with one rule: the cells that are safe and those that are mines, and for each
# of them the numbers, as cells, that prove it.
Deduction = namedtuple("Deduction", "rule safe mines evidence")


@functools.lru_cache(maxsize=None)
def get_neighbors(width, height):
    """Returns, for each cell of a grid, the numbers of the cells around it. Cells count by rows."""
    result = []
    for row in range(height):
        for col in range(width):
            result.append(tuple(
                r * width + c for r in range(max(0, row - 1), min(height, row + 2))
                for c in range(max(0, col - 1), min(width, col + 2)) if (r, c) != (row, col)
            ))
    return tuple(result)


def count_mines(width, height, mines):
    """Returns for each cell how many of the cells around it hold a mine."""
    return [sum(place in mines for place in around) for around in get_neighbors(width, height)]


def read_level(line):
    """Returns a level from its line in levels.txt. The top of that file explains the format."""
    difficulty, multi, *rows = line.split()
    mines, opening = set(), None
    for row, word in enumerate(rows):
        for col, letter in enumerate(word):
            if letter == "#":
                mines.add(row * len(word) + col)
            elif letter == "o":
                opening = row * len(word) + col
    return Level(len(rows[0]), len(rows), frozenset(mines), opening, int(difficulty), int(multi))


def read_levels(path=LEVELS_FILE):
    """Returns the levels of a file: one on each line, except for the lines that start with a #."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [read_level(line) for line in lines if line and not line.startswith("#")]


def open_area(neighbors, numbers, opened, cell):
    """Returns the cells that opening a cell opens, the cell first: a 0 opens the cells around it too."""
    found, seen = [cell], {cell}
    for place in found:
        if numbers[place] == 0:
            for other in neighbors[place]:
                if other not in seen and other not in opened:
                    seen.add(other)
                    found.append(other)
    return found


def enumerate_group(cons, group):
    """Returns how the mines can lie on the cells of some numbers, or None if there are too many ways.

    cons says for numbers, as cells: the closed cells around it, and how many mines are still to be
    found there. group is a list of those numbers. The result is the list of their closed cells, and
    a dictionary: for each count of mines the cells can hold together, the cells that hold a mine in
    some way of placing them and in every way, as two bit masks over the list.
    """
    cells, index = [], {}
    for number in group:
        for cell in sorted(cons[number][0]):
            if cell not in index:
                index[cell] = len(cells)
                cells.append(cell)
    touching = [[] for _ in cells]
    left, need = [], []
    for place, number in enumerate(group):
        around, rest = cons[number]
        left.append(len(around))
        need.append(rest)
        for cell in around:
            touching[index[cell]].append(place)
    options = {}
    nodes = [MOST_NODES]

    def walk(place, mask, count):
        nodes[0] -= 1
        if nodes[0] < 0:
            raise OverflowError
        if place == len(cells):
            entry = options.setdefault(count, [0, mask])
            entry[0] |= mask
            entry[1] &= mask
            return
        for value in (0, 1):
            for number in touching[place]:
                left[number] -= 1
                need[number] -= value
            if all(0 <= need[number] <= left[number] for number in touching[place]):
                walk(place + 1, mask | (value << place), count + value)
            for number in touching[place]:
                left[number] += 1
                need[number] += value

    try:
        walk(0, 0, 0)
    except OverflowError:
        return None
    return cells, options


class Solver:
    """Clears a board with sure deductions only, and never guesses.

    It starts from the cells that are open and the mines that are known. Each time it makes the
    easiest deduction it can, in this order:
      single: one number is enough, because it has all its mines or as many closed cells as mines left;
      pair:   one number's closed cells lie inside those of another, so the rest of the other decides;
      group:  the numbers that touch each other together, by trying every way of placing the mines;
      count:  as the group, and with the count of mines left on the whole board too.
    The safe cells it finds are opened at once, which shows their numbers. run() gives the
    deductions one after the other.
    """

    def __init__(self, width, height, total, numbers, opened, mines=(), explain=False):
        self.neighbors = get_neighbors(width, height)
        self.size = width * height
        self.total = total
        self.numbers = numbers
        self.opened = set(opened)
        self.mines = set(mines)
        # With explain, each deduction says which numbers prove each of its cells.
        self.explain = explain

    @property
    def done(self):
        return len(self.opened) == self.size - self.total

    def get_cons(self):
        """Returns for each open number that still has closed cells around it: those cells, and how
        many mines are still to be found among them."""
        cons = {}
        for number in self.opened:
            around = self.neighbors[number]
            closed = [cell for cell in around if cell not in self.opened and cell not in self.mines]
            if closed:
                cons[number] = (frozenset(closed), self.numbers[number] - sum(cell in self.mines for cell in around))
        return cons

    def find_singles(self, cons):
        found = []
        for number, (cells, rest) in cons.items():
            if rest == 0 or rest == len(cells):
                found.append(Deduction(
                    "single", cells if rest == 0 else frozenset(), frozenset() if rest == 0 else cells,
                    dict.fromkeys(cells, (number,)),
                ))
        return found

    def find_pairs(self, cons):
        by_cell = defaultdict(list)
        for number, (cells, _) in cons.items():
            for cell in cells:
                by_cell[cell].append(number)
        found, seen = [], set()
        for first, (cells, rest) in cons.items():
            for cell in cells:
                for second in by_cell[cell]:
                    if second == first or (first, second) in seen:
                        continue
                    seen.add((first, second))
                    others, other_rest = cons[second]
                    if cells < others:
                        difference, count = others - cells, other_rest - rest
                        if count == 0 or count == len(difference):
                            found.append(Deduction(
                                "pair", difference if count == 0 else frozenset(),
                                frozenset() if count == 0 else difference, dict.fromkeys(difference, (first, second)),
                            ))
        return found

    @staticmethod
    def get_groups(cons):
        """Returns the numbers split into groups that touch each other through their closed cells."""
        by_cell = defaultdict(list)
        for number, (cells, _) in cons.items():
            for cell in cells:
                by_cell[cell].append(number)
        seen, groups = set(), []
        for start in sorted(cons):
            if start in seen:
                continue
            seen.add(start)
            stack, group = [start], []
            while stack:
                number = stack.pop()
                group.append(number)
                for cell in cons[number][0]:
                    for other in by_cell[cell]:
                        if other not in seen:
                            seen.add(other)
                            stack.append(other)
            groups.append(sorted(group))
        return groups

    @staticmethod
    def get_evidence(cons, group, cell):
        """Returns the fewest numbers of a group, found by adding the ones around, that settle a cell."""
        chosen = {number for number in group if cell in cons[number][0]}
        while True:
            result = enumerate_group(cons, sorted(chosen))
            if result is not None:
                cells, options = result
                place = cells.index(cell)
                if not any(entry[0] >> place & 1 for entry in options.values()) or all(
                    entry[1] >> place & 1 for entry in options.values()
                ):
                    return tuple(sorted(chosen))
            around = {cell for number in chosen for cell in cons[number][0]}
            more = {number for number in group if not cons[number][0].isdisjoint(around)} - chosen
            if not more:
                return tuple(group)
            chosen |= more

    def find_groups(self, cons):
        found = []
        for group in self.get_groups(cons):
            result = enumerate_group(cons, group) if len(group) > 1 else None
            if result is None:
                continue
            cells, options = result
            some = functools.reduce(int.__or__, (entry[0] for entry in options.values()))
            every = functools.reduce(int.__and__, (entry[1] for entry in options.values()))
            safe = frozenset(cell for place, cell in enumerate(cells) if not some >> place & 1)
            mines = frozenset(cell for place, cell in enumerate(cells) if every >> place & 1)
            if safe or mines:
                evidence = {cell: self.get_evidence(cons, group, cell) for cell in safe | mines} if self.explain else {}
                found.append(Deduction("group", safe, mines, evidence))
        return found

    def find_count(self, cons):
        """Tries every way of placing the mines on the whole board, as far as the mines left allow."""
        covered = set().union(*(cells for cells, _ in cons.values())) if cons else set()
        inside = [
            cell for cell in range(self.size)
            if cell not in covered and cell not in self.opened and cell not in self.mines
        ]
        results = []
        for group in self.get_groups(cons):
            result = enumerate_group(cons, group)
            if result is None:
                return []
            results.append(result)
        rest = self.total - len(self.mines)
        # sums[k] holds the counts of mines that the groups before k can hold together.
        sums = [{0}]
        for _, options in results:
            sums.append({a + b for a in sums[-1] for b in options})
        after = [{0}]
        for _, options in reversed(results):
            after.append({a + b for a in after[-1] for b in options})
        after.reverse()
        safe, mines = set(), set()
        for place, (cells, options) in enumerate(results):
            others = {a + b for a in sums[place] for b in after[place + 1]}
            fits = [
                count for count in options if any(0 <= rest - count - other <= len(inside) for other in others)
            ]
            for index, cell in enumerate(cells):
                if not any(options[count][0] >> index & 1 for count in fits):
                    safe.add(cell)
                elif all(options[count][1] >> index & 1 for count in fits):
                    mines.add(cell)
        fits = [count for count in range(len(inside) + 1) if rest - count in sums[-1]]
        if inside and fits and fits[-1] == 0:
            safe.update(inside)
        elif inside and fits and fits[0] == len(inside):
            mines.update(inside)
        if not safe and not mines:
            return []
        return [Deduction("count", frozenset(safe), frozenset(mines), {})]

    def apply(self, deduction):
        """Takes a deduction in. Returns whether it taught anything new."""
        mines = deduction.mines - self.mines
        safe = [cell for cell in sorted(deduction.safe) if cell not in self.opened]
        self.mines |= mines
        for cell in safe:
            if cell not in self.opened:
                self.opened.update(open_area(self.neighbors, self.numbers, self.opened, cell))
        return bool(mines or safe)

    def run(self):
        """Gives the deductions that lead on, the easiest first, until the board is clear or logic ends."""
        while not self.done:
            cons = self.get_cons()
            found = (
                self.find_singles(cons) or self.find_pairs(cons) or self.find_groups(cons) or self.find_count(cons)
            )
            progress = False
            for deduction in found:
                if self.apply(deduction):
                    progress = True
                    yield deduction
            if not progress:
                return


def solve_board(width, height, mines, opening):
    """Clears a board by logic from its opening. Returns whether it did, how many deductions of each
    rule it took, and how many safe cells stay closed."""
    numbers = count_mines(width, height, mines)
    solver = Solver(width, height, len(mines), numbers, open_area(get_neighbors(width, height), numbers, set(), opening))
    steps = Counter(deduction.rule for deduction in solver.run())
    return SimpleNamespace(cleared=solver.done, steps=steps, closed=solver.size - len(mines) - len(solver.opened))


class Game:
    """The rules: the cells of a level, which are open or flagged, the mines hit and the hints."""

    def __init__(self, level=1, levels=None):
        self.levels = levels or read_levels()
        self.start(level)

    def start(self, level=None):
        """Starts a level, or the current one again: only its opening is open."""
        if level is not None:
            self.level = level
        info = self.levels[self.level - 1]
        self.width, self.height, self.mines = info.width, info.height, info.mines
        self.neighbors = get_neighbors(self.width, self.height)
        self.numbers = count_mines(self.width, self.height, self.mines)
        self.opened = set(open_area(self.neighbors, self.numbers, set(), info.opening))
        self.flags = set()
        self.hits = []
        self.hinted = set()

    def get_board(self):
        """Returns where the level stands, as something that can be saved in a JSON file."""
        info = self.levels[self.level - 1]
        return {
            "start": [info.width, info.height, info.opening, *sorted(info.mines)],
            "opened": sorted(self.opened),
            "flags": sorted(self.flags),
            "hits": list(self.hits),
            "hinted": [[cell, kind] for cell, kind in sorted(self.hinted)],
        }

    def resume(self, board):
        """Goes on with the level where a board from get_board() left it. Returns whether it could.

        A board from another level, or from this one before levels.txt changed, doesn't fit.
        """
        info = self.levels[self.level - 1]
        try:
            opened = {int(cell) for cell in board["opened"]}
            flags = {int(cell) for cell in board["flags"]}
            hits = [int(cell) for cell in board["hits"]]
            hinted = {(int(cell), kind) for cell, kind in board["hinted"]}
            fits = (
                list(board["start"]) == [info.width, info.height, info.opening, *sorted(info.mines)]
                and set(open_area(self.neighbors, self.numbers, set(), info.opening)) <= opened
                and opened.isdisjoint(info.mines) and opened | flags | set(hits) <= set(range(self.width * self.height))
                and set(hits) <= info.mines and len(set(hits)) == len(hits) <= LIVES
                and flags.isdisjoint(opened | set(hits))
                and all(kind in ("safe", "mine") for _, kind in hinted)
            )
        except (KeyError, TypeError, ValueError):
            return False
        if not fits:
            return False
        self.opened, self.flags, self.hits, self.hinted = opened, flags, hits, hinted
        return True

    @property
    def lives(self):
        return LIVES - len(self.hits)

    @property
    def lost(self):
        return self.lives <= 0

    @property
    def won(self):
        return len(self.opened) == self.width * self.height - len(self.mines)

    @property
    def mines_left(self):
        """The mines minus the flags and the mines hit. It goes below 0 if there are too many flags."""
        return len(self.mines) - len(self.flags) - len(self.hits)

    @property
    def stars(self):
        return max(1, 3 - sum(len(self.hits) > limit for limit in STAR_LIMITS) - len(self.hinted))

    def open(self, cell):
        """Opens a cell. Returns what happened, or None if the rules don't allow it.

        A mine costs a life and stays shown. A safe cell opens, and a 0 opens the cells around it too,
        in the order of a flood, as cells. When the last safe cell opens, the mines that are left get
        their flags.
        """
        if self.won or self.lost or cell in self.opened or cell in self.hits or cell in self.flags:
            return None
        if cell in self.mines:
            self.hits.append(cell)
            return SimpleNamespace(cell=cell, opened=[], hit=True)
        area = open_area(self.neighbors, self.numbers, self.opened, cell)
        self.opened.update(area)
        self.flags.difference_update(area)
        if self.won:
            self.flags = set(self.mines) - set(self.hits)
        return SimpleNamespace(cell=cell, opened=area, hit=False)

    def chord(self, cell):
        """Opens the closed cells around an open number that has all its mines marked.

        A mine is marked by a flag or by being hit. When the marked cells around the number are as many
        as the number, each of its other closed cells opens as a click on it would, so a wrong flag means
        a mine is hit. Returns what each opening gave, in order. It is empty when nothing opens.
        """
        if self.won or self.lost or cell not in self.opened:
            return []
        around = self.neighbors[cell]
        marked = self.flags | set(self.hits)
        if sum(place in marked for place in around) != self.numbers[cell]:
            return []
        # An earlier opening can have opened a later cell with its cascade: open() leaves it out.
        results = [self.open(place) for place in around]
        return [result for result in results if result is not None]

    def flag(self, cell):
        """Puts a flag on a closed cell, or takes it off. Returns whether it has one now, or None."""
        if self.won or self.lost or cell in self.opened or cell in self.hits:
            return None
        self.flags ^= {cell}
        return cell in self.flags

    def hint(self):
        """Returns a cell that logic proves safe or a mine now, or None. It costs a star.

        The result says the cell, its kind ("safe" or "mine"), the rule that proves it and the
        numbers, as cells, that prove it. The easiest deduction that is of use comes first. Flags
        don't count: the hint doesn't trust them. Asking again about the same cell is free.
        """
        if self.won or self.lost:
            return None
        solver = Solver(
            self.width, self.height, len(self.mines), self.numbers, self.opened, self.hits, explain=True
        )
        for deduction in solver.run():
            for kind, cells in (("safe", deduction.safe), ("mine", deduction.mines)):
                useful = [
                    cell for cell in sorted(cells)
                    if (cell not in self.opened if kind == "safe" else cell not in self.flags | set(self.hits))
                ]
                if useful:
                    cell = useful[0]
                    self.hinted.add((cell, kind))
                    return SimpleNamespace(
                        cell=cell, kind=kind, rule=deduction.rule, evidence=deduction.evidence.get(cell, ())
                    )
        return None

    def next_level(self):
        """Starts the next level if this one is cleared. After the last level comes the first."""
        if self.won:
            self.start(self.level % len(self.levels) + 1)


def get_hint_text(hint, flagged):
    """Returns what the message says about a hint."""
    if flagged:
        return "Safe, though it has a flag: take the flag off, then open it."
    word = "Safe" if hint.kind == "safe" else "A mine"
    if hint.rule == "single":
        return f"{word}: the marked number has {'all its mines' if hint.kind == 'safe' else 'as many closed cells as mines left'}."
    if hint.rule == "pair":
        return f"{word}: the two marked numbers together show it."
    if hint.rule == "group":
        return f"{word}: the {len(hint.evidence)} marked numbers together show it."
    return f"{word}: only the count of mines left shows it."


class App(GameWindow):
    """The window: draws the game and passes the clicks and keys to it."""

    THEMES = THEMES
    TITLE = "Minefield"
    SIDE = 220
    LEVEL_BOTTOM = 266
    KEYS_TOP = 278
    KEYS_BOTTOM = 556
    FONTS = {"number": (20, "bold")}

    def __init__(self, root, progress_file=None):
        super().__init__(root, Game(), progress_file)
        self.animation_id = None
        self.open_window(*self.get_design_size(BOARD_WIDTH, BOARD_HEIGHT))
        self.canvas.bind("<Button-1>", self.on_click)
        self.bind_mouse(sys.platform == "darwin")
        self.canvas.bind("<Motion>", self.on_move)
        self.canvas.bind("<Leave>", self.on_leave)
        root.bind("<Key>", self.on_key)
        self.reset_board()
        self.apply_theme()

    def bind_mouse(self, mac):
        """Binds the buttons that flag and chord. Button 2 is the right button on a Mac, else the middle one."""
        self.canvas.bind("<Button-3>", self.on_flag)
        self.canvas.bind("<Control-Button-1>", self.on_flag)
        self.canvas.bind("<Button-2>", self.on_flag if mac else self.on_chord)

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        self.make_side_layout(BOARD_WIDTH, BOARD_HEIGHT)

    def place_cells(self):
        """Works out how large the cells are and where the grid goes: in the middle of the board."""
        g, s = self.game, self.scale
        size = min(BOARD_WIDTH // g.width, (BOARD_HEIGHT - STRIP) // g.height, MOST_CELL)
        self.cell = size * self.u
        self.fonts["number"].configure(size=-max(8, round(0.58 * self.cell)))
        left, top, right, _ = self.card_box
        self.grid_left = (left + right) / 2 - g.width * self.cell / 2
        self.grid_top = top + s(INSET) + (s(BOARD_HEIGHT - STRIP) - g.height * self.cell) / 2

    def get_box(self, index):
        """Returns the left, top, right and bottom of a cell in the window."""
        row, col = divmod(index, self.game.width)
        x, y = self.grid_left + col * self.cell, self.grid_top + row * self.cell
        return x, y, x + self.cell, y + self.cell

    def reset_board(self):
        """Forgets what was going on with the cells before: another level or another try starts."""
        self.events = {}
        self.drawn = set()
        self.hover = None
        self.hint = None
        self.place_cells()
        self.message = TIPS["open"] if self.game.level == 1 else ""

    def get_cell(self, x, y):
        """Returns the number of the cell at a point of the window, or None."""
        col, row = (x - self.grid_left) // self.cell, (y - self.grid_top) // self.cell
        if 0 <= col < self.game.width and 0 <= row < self.game.height:
            return int(row * self.game.width + col)
        return None

    def on_move(self, event):
        g = self.game
        cell = self.get_cell(event.x, event.y)
        hover = cell if cell is not None and not (g.won or g.lost or cell in g.opened or cell in g.hits) else None
        on_switch = "switch" in self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if hover is not None or on_switch else "")
        if hover != self.hover:
            changed = {self.hover, hover} - {None}
            self.hover = hover
            self.redraw(changed)

    def on_leave(self, event):
        """Takes the light off the cell when the pointer leaves the window, so that F flags nothing.

        A quick move can leave the window without a Motion event outside the cells.
        """
        if self.hover is not None:
            changed = {self.hover}
            self.hover = None
            self.redraw(changed)

    def on_click(self, event):
        g = self.game
        self.cancel_erase()
        if "switch" in self.canvas.gettags("current"):
            self.toggle_theme()
        elif g.won:
            self.next_level()
        elif g.lost:
            self.open_level()
        else:
            cell = self.get_cell(event.x, event.y)
            if cell is None:
                return
            # A click on an open number opens the cells around it, if it has its flags.
            if cell in g.opened:
                self.chord_cell(cell)
            else:
                self.open_cell(cell)

    def on_chord(self, event):
        """The middle button: opens around an open number that has its flags, as a click on it does."""
        self.cancel_erase()
        cell = self.get_cell(event.x, event.y)
        if cell is not None and not self.game.won and not self.game.lost:
            self.chord_cell(cell)

    def on_flag(self, event):
        self.cancel_erase()
        cell = self.get_cell(event.x, event.y)
        if cell is not None and not self.game.won and not self.game.lost:
            self.flag_cell(cell)

    def on_key(self, event):
        g = self.game
        key = get_key(event)
        if self.handle_key(key):
            return
        if key in ("left", "right"):
            self.open_level(g.level + (1 if key == "right" else -1))
        elif g.won:
            if key in ("space", "return"):
                self.next_level()
        elif key == "h":
            self.show_hint()
        elif key == "f" and self.hover is not None:
            self.flag_cell(self.hover)

    def next_level(self):
        if not self.events:
            self.game.next_level()
            self.open_level(self.game.level)

    def show_hint(self):
        """Marks a cell that logic proves safe or a mine, and the numbers that prove it."""
        g = self.game
        if g.won or g.lost:
            return
        self.hint = g.hint()
        self.save_board()
        self.message = TIPS["none"] if self.hint is None else get_hint_text(self.hint, self.hint.cell in g.flags)
        self.draw()

    def open_cell(self, cell):
        """Opens a cell and starts the animation."""
        g = self.game
        if cell in g.flags:
            self.message = TIPS["flagged"]
            self.events["shake", cell] = time.perf_counter()
            self.draw_numbers()
            self.animate()
            return
        flags = set(g.flags)
        result = g.open(cell)
        if result is not None:
            self.show_results(flags, [result])

    def chord_cell(self, cell):
        """Opens the cells around an open number that has its flags, and starts the animation."""
        flags = set(self.game.flags)
        results = self.game.chord(cell)
        if results:
            self.show_results(flags, results)

    def show_results(self, flags, results):
        """Shows what opening cells gave: the cells pop, the mines hit blow up, and the level may end.

        flags are the flags that the level had before.
        """
        g = self.game
        now = time.perf_counter()
        self.hint = None
        self.message = ""
        opened = set()
        for result in results:
            row, col = divmod(result.cell, g.width)
            for place in result.opened:
                distance = max(abs(place // g.width - row), abs(place % g.width - col))
                self.events["pop", place] = now + min(0.5, RIPPLE * distance)
            opened.update(result.opened, {result.cell})
            if result.hit:
                self.events["boom", result.cell] = now
                self.message = TIPS["hit"] if not g.lost else ""
        # A cleared level flags the mines that are left: they go up as a flag does.
        added = g.flags - flags
        for place in added:
            self.events["flag", place] = now
        self.save_board()
        if g.won:
            self.remember_stars()
        self.redraw(opened | added | self.get_marked())
        self.draw_numbers()
        self.animate()

    def flag_cell(self, cell):
        """Puts a flag on a cell, or takes it off."""
        if self.game.flag(cell) is None:
            return
        self.hint = None
        self.message = ""
        self.events["flag", cell] = time.perf_counter()
        self.save_board()
        self.redraw({cell} | self.get_marked())
        self.draw_numbers()
        self.animate()

    def get_marked(self):
        """Returns the cells that a hint marks, so that they are drawn again when it goes."""
        return self.marked

    @property
    def marked(self):
        hint = self.hint
        return set() if hint is None else {hint.cell, *hint.evidence}

    def animate(self):
        """Draws the cells that move or change, again and again until none does."""
        if self.animation_id is not None:
            self.root.after_cancel(self.animation_id)
            self.animation_id = None
        now = time.perf_counter()
        self.events = {
            event: start for event, start in self.events.items() if now < start + EVENT_TIMES[event[0]]
        }
        moving = {index for (_, index), start in self.events.items() if start <= now}
        # The cells that moved a moment ago are drawn once more, at rest.
        self.redraw(moving | self.drawn, now)
        self.drawn = moving
        if self.events:
            self.animation_id = self.root.after(FRAME_MS, self.animate)
        elif self.game.won or self.game.lost:
            self.draw_overlay()

    def get_progress(self, event, index, now):
        """Returns how far an event of a cell is, from 0 to 1. It is 1 if there is no such event."""
        start = self.events.get((event, index))
        return 1 if start is None else min(max((now - start) / EVENT_TIMES[event], 0), 1)

    def redraw(self, indexes, now=None):
        """Draws some cells again."""
        now = now or time.perf_counter()
        for index in indexes:
            self.draw_cell(index, now)
        self.canvas.tag_raise("overlay")

    def draw_mine(self, x, y, radius, color, tag):
        """Draws a mine: a burst with eight spikes and a bright dot in the middle."""
        points = []
        for i in range(16):
            reach = radius * (1 if i % 2 == 0 else 0.58)
            angle = math.pi * (i / 8 + 1 / 16)
            points.append((x + reach * math.sin(angle), y - reach * math.cos(angle)))
        self.canvas.create_polygon(
            points, fill=color, outline=color, width=max(1, radius * 0.12), joinstyle=tk.ROUND, tags=tag
        )
        dot = radius * 0.2
        self.canvas.create_oval(
            x - dot - radius * 0.1, y - dot - radius * 0.1, x + dot - radius * 0.1, y + dot - radius * 0.1,
            fill=self.colors["board"], outline="", tags=tag,
        )

    def draw_flag(self, x, y, size, color, tag):
        """Draws a flag: a pennant on a pole, with a small foot."""
        c, k = self.canvas, self.colors
        pole = x - 0.1 * size
        width = max(1.5, 0.07 * size)
        c.create_polygon(
            pole, y - 0.32 * size, x + 0.3 * size, y - 0.14 * size, pole, y + 0.04 * size,
            fill=color, outline=color, width=1, tags=tag,
        )
        c.create_line(pole, y - 0.32 * size, pole, y + 0.3 * size, fill=k["pole"], width=width, capstyle=tk.ROUND, tags=tag)
        c.create_line(
            pole - 0.2 * size, y + 0.3 * size, pole + 0.2 * size, y + 0.3 * size,
            fill=k["pole"], width=width, capstyle=tk.ROUND, tags=tag,
        )

    def draw_cell(self, index, now):
        """Draws one cell: closed, open with its number, flagged or a mine, with what a hint marks."""
        c, g, k, u = self.canvas, self.game, self.colors, self.u
        tag = f"cell{index}"
        c.delete(tag)
        x0, y0, x1, y1 = self.get_box(index)
        size = x1 - x0
        gap = max(1.0, 0.05 * size)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        half = size / 2 - gap
        radius = 0.2 * size
        hint = self.hint
        evidence = hint is not None and index in hint.evidence
        pop = self.get_progress("pop", index, now)
        shown = index in g.opened and (pop > 0 or ("pop", index) not in self.events)
        drop = 0.07 * size
        if shown:
            half *= 0.55 + 0.45 * ease(pop)
            fill = mix_color(k["well"], k["evidence"], 0.3) if evidence else k["well"]
            create_round_rect(
                c, cx - half, cy - half, cx + half, cy + half, radius, fill=fill,
                outline=k["evidence"] if evidence else "", width=max(2, 0.06 * size), tags=tag,
            )
            number = g.numbers[index]
            if number and pop > 0.3:
                c.create_text(cx, cy, text=str(number), fill=k["numbers"][number - 1], font=self.fonts["number"], tags=tag)
        elif index in g.hits:
            create_round_rect(c, cx - half, cy - half, cx + half, cy + half, radius, fill=k["boom"], outline=k["mine"], width=max(1, 0.04 * size), tags=tag)
            self.draw_mine(cx, cy, 0.34 * size, k["mine"], tag)
            boom = self.get_progress("boom", index, now)
            if boom < 1:
                reach = size * (0.5 + 1.6 * ease(boom))
                c.create_oval(cx - reach, cy - reach, cx + reach, cy + reach, outline=k["mine"], width=max(1, 4 * u * (1 - boom)), tags=tag)
        elif g.lost and index in g.mines and index not in g.flags:
            create_round_rect(c, cx - half, cy - half, cx + half, cy + half, radius, fill=k["well"], outline="", tags=tag)
            self.draw_mine(cx, cy, 0.3 * size, mix_color(k["mine"], k["well"], 0.35), tag)
        else:
            # A cell that is shaken, because it has a flag, trembles from side to side.
            shake = self.get_progress("shake", index, now)
            move = 0.12 * size * math.sin(6 * math.pi * shake) * (1 - shake)
            cx, x0, x1 = cx + move, x0 + move, x1 + move
            lit = index == self.hover
            create_round_rect(c, cx - half, cy - half + drop, cx + half, cy + half + drop, radius, fill=k["tile_edge"], outline="", tags=tag)
            create_round_rect(c, cx - half, cy - half, cx + half, cy + half, radius, fill=k["tile_hover"] if lit else k["tile"], outline="", tags=tag)
            if index in g.flags or (g.won and index in g.mines):
                grow = 0.6 + 0.4 * ease(self.get_progress("flag", index, now))
                self.draw_flag(cx, cy - 0.5 * drop, size * grow, k["flag"], tag)
                if g.lost and index not in g.mines:
                    c.create_line(cx - 0.3 * size, cy - 0.3 * size, cx + 0.3 * size, cy + 0.3 * size, fill=k["error"], width=max(2, 0.07 * size), tags=tag)
        if hint is not None and index == hint.cell:
            create_round_rect(
                c, x0 + gap, y0 + gap, x1 - gap, y1 - gap, radius, fill="", outline=k["accent"], width=max(2, 0.08 * size), tags=tag,
            )
            if hint.kind == "safe":
                c.create_line(
                    cx - 0.22 * size, cy, cx - 0.06 * size, cy + 0.17 * size, cx + 0.24 * size, cy - 0.2 * size,
                    fill=k["accent"], width=max(3, 0.1 * size), capstyle=tk.ROUND, joinstyle=tk.ROUND, tags=tag,
                )
            elif index not in g.flags:
                self.draw_flag(cx, cy, size, k["accent"], tag)

    def draw_static(self):
        """Draws what changes only with the theme or the level: the board, the cards and the labels."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        c.delete("all")

        # The board: a card.
        x0, y0, x1, y1 = self.card_box
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(16), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(16), fill=k["board"], outline=k["frame"], width=max(1, s(1.5)))

        x, y = self.title_xy
        c.create_text(x, y - s(2), text="MINE", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="FIELD", fill=k["accent"], font=f["title"], anchor="nw")

        for box, label in ((self.level_box, "LEVEL"), (self.keys_box, "CONTROLS")):
            self.draw_card(box)
            c.create_text(
                box[0] + s(16), box[1] + s(16), text=label, fill=k["muted"], font=f["label"], anchor="nw"
            )

        x0, y0, x1, y1 = self.level_box
        c.create_line(x0 + s(16), y0 + s(90), x1 - s(16), y0 + s(90), fill=k["line"], width=max(1, s(1)))
        c.create_text(x0 + s(16), y0 + s(104), text="MINES LEFT", fill=k["muted"], font=f["label"], anchor="nw")
        c.create_text(x0 + s(124), y0 + s(104), text="LIVES", fill=k["muted"], font=f["label"], anchor="nw")

        self.draw_controls(CONTROLS, 52, 28, 76)
        self.draw_theme_switch()

    def draw(self):
        """Draws what changes as the game goes on: the cells, the numbers and the messages."""
        self.canvas.delete("overlay")
        self.redraw(range(self.game.width * self.game.height))
        self.draw_numbers()
        self.animate()

    def draw_numbers(self):
        """Draws the numbers of the side card and the message under the cells."""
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
        # The mines left light up when a hint needs the count.
        counting = self.hint is not None and self.hint.rule == "count"
        c.create_text(
            x0 + s(16), y0 + s(124), text=str(g.mines_left), fill=k["accent"] if counting else k["text"],
            font=f["value"], anchor="nw", tags="numbers",
        )
        for life in range(LIVES):
            color = k["mine"] if life < g.lives else k["track"]
            self.draw_mine(x0 + s(134) + life * s(28), y0 + s(137), s(11), color, "numbers")
        x0, _, x1, y1 = self.card_box
        c.create_text(
            (x0 + x1) / 2, y1 - s(26), text=self.message, fill=k["text"], font=f["body"], tags="numbers"
        )

    def draw_overlay(self):
        """Draws a card in the middle of the board when a level is cleared or the lives are gone."""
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
        if g.won:
            c.create_text(cx, top + s(34), text=f"Level {g.level} cleared", fill=k["text"], font=f["overlay"], tags="overlay")
            self.draw_stars(cx, top + s(77), s(13), g.stars, "overlay")
            last = g.level == len(g.levels)
            hint = "That was the last level. Click for the first" if last else "Click for the next level"
        else:
            c.create_text(cx, top + s(34), text="Out of lives", fill=k["error"], font=f["overlay"], tags="overlay")
            c.create_text(cx, top + s(77), text=f"Level {g.level}", fill=k["text"], font=f["value"], tags="overlay")
            hint = "Click or press R to try again"
        c.create_text(cx, cy + half_h - s(22), text=hint, fill=k["muted"], font=f["small"], tags="overlay")


def run_smoke_test(root, app):
    """Plays by itself for a few seconds, then closes; returns the errors met."""
    errors = catch_errors(root)
    keys = ["h", "t", "f", "r", "e", "t", "right", "left", "h"]
    levels = [1, 20, 40, 60, 80, 100]

    def press(count=0):
        if count < 300:
            if count % 50 == 0:
                # Levels from the whole game, so that every size of board is drawn.
                app.open_level(levels[count // 50])
            hint = app.game.hint()
            if hint is not None:
                x0, y0, x1, y1 = app.get_box(hint.cell)
                event = SimpleNamespace(x=(x0 + x1) / 2, y=(y0 + y1) / 2)
                app.on_move(event)
                if hint.kind == "safe":
                    app.on_click(event)
                else:
                    app.on_flag(event)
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
