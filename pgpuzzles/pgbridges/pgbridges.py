"""Bridges: a puzzle game of islands and bridges, written with Python and tkinter.

Drag from an island toward a neighbor to build a bridge to it. Drag again for a double bridge, and a
third time to remove it. Every island needs as many bridges as its number, bridges can't cross, and
all islands must end up joined into one group. A click on a bridge removes it.

Run it with `python pgbridges.py`. It needs only the Python standard library, and levels.txt in the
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
import tkinter as tk
import tkinter.font as tkfont
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

LEVELS_FILE = Path(__file__).with_name("levels.txt")
PROGRESS_FILE = Path.home() / ".bridges.json"

# A level gives three stars. One goes out when the moves exceed the fewest possible by each of
# these factors, and one for each hint. The last star always stays.
STAR_LIMITS = (1.2, 1.6)

# The layout in pixels at 100% size. The window scales it to suit the screen.
BOARD_WIDTH, BOARD_HEIGHT = 660, 600
INSET = 18
PAD = 22
GAP = 20
SIDE = 200
DESIGN_HEIGHT = 2 * PAD + BOARD_HEIGHT + 2 * INSET

# The islands sit on a grid of cells. The board has room for 15 columns and 13 rows. The room
# under the grid is for the message. A cell is at most CELL_MOST pixels wide, so small boards
# don't grow too big.
MOST_COLUMNS, MOST_ROWS = 15, 13
GRID_HEIGHT = 556
CELL_MOST = 64

# The four directions in which an island sees its neighbors: right, down, left and up.
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))

THEMES = {
    "dark": {
        "page": "#12202b",
        "card": "#1b2e3d",
        "shadow": "#0d1720",
        "frame": "#46697f",
        "board": "#0b1822",
        "line": "#24394a",
        "keycap": "#27404f",
        "keyedge": "#162733",
        "track": "#32506a",
        "knob": "#12202b",
        "text": "#eaf3f8",
        "muted": "#8aa8ba",
        "accent": "#ffb347",
        "dot": "#1d3345",
        "island": "#ecd7a6",
        "ring": "#a68a52",
        "number": "#2b2314",
        "done": "#3fcf9c",
        "done_ring": "#1c8f68",
        "done_number": "#05281c",
        "plank": "#c98f55",
        "plank_edge": "#6b4725",
    },
    "light": {
        "page": "#e1edf3",
        "card": "#f8fbfc",
        "shadow": "#c3d3dc",
        "frame": "#7d9bad",
        "board": "#f4fafc",
        "line": "#d5e5ed",
        "keycap": "#e3edf2",
        "keyedge": "#c6d6df",
        "track": "#bdd0db",
        "knob": "#ffffff",
        "text": "#14222c",
        "muted": "#57707f",
        "accent": "#d9480f",
        "dot": "#cfe0e9",
        "island": "#f5e4b8",
        "ring": "#a8873f",
        "number": "#3a2d0f",
        "done": "#2a9d74",
        "done_ring": "#176a4c",
        "done_number": "#ffffff",
        "plank": "#a87038",
        "plank_edge": "#6b4725",
    },
}

TIPS = {
    "drag": "Drag from an island toward a neighbor to build a bridge.",
    "double": "Drag again for a double bridge, and a third time to remove it.",
    "full": "That island has all its bridges: click a bridge to remove it.",
    "crossed": "Bridges can't cross each other.",
    "apart": "Every island has its bridges, but they are not one group.",
    "add": "Build a bridge between the marked islands.",
    "remove": "This bridge is not in the solution: click it to remove it.",
    "erase": "Press E again to erase your stars and start again from level 1.",
}

CONTROLS = [
    (["Drag"], "Bridge"),
    (["Click"], "Remove"),
    (["U"], "Undo"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["←", "→"], "Other level"),
    (["T"], "Theme"),
    (["E"], "Erase progress"),
    (["Esc"], "Quit"),
]

Level = namedtuple("Level", "islands width height fewest key")

# A net is what a board of islands gives, for the rules and the solver: need is the number of each
# island, ends the two islands of each link, at the links of each island, crossing the links that
# cross each link, and around where an island meets its neighbors: direction -> (link, island).
Net = namedtuple("Net", "islands need ends at crossing around")

# The solver keeps for each link which numbers of bridges are still possible, as the bits of a
# number: bit 0 is none, bit 1 one bridge and bit 2 two. LOW and HIGH give the fewest and the
# most bridges that such a number still allows.
LOW = (None, 0, 1, 0, 2, 0, 1, 0)
HIGH = (None, 0, 1, 1, 2, 2, 2, 2)
ALL = 7

Rating = namedtuple("Rating", "solution deep guesses")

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




def read_level(line):
    """Returns a level from its line in levels.txt. The top of that file explains the format."""
    fewest, _, key = line.split()
    rows = key.split("/")
    islands = tuple(
        (x, y, int(cell)) for y, row in enumerate(rows) for x, cell in enumerate(row) if cell != "."
    )
    return Level(islands, len(rows[0]), len(rows), int(fewest), key)


def read_levels(path=LEVELS_FILE):
    """Returns the levels of a file: one on each line, except for the lines that start with a #."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [read_level(line) for line in lines if line and not line.startswith("#")]


@functools.lru_cache(maxsize=None)
def make_net(islands):
    """Returns the net of a tuple of islands (x, y, number), which are in order from the top left."""
    index = {(x, y): i for i, (x, y, _) in enumerate(islands)}
    most_x, most_y = max(x for x, _, _ in islands), max(y for _, y, _ in islands)
    ends, around = [], [{} for _ in islands]
    for i, (x, y, _) in enumerate(islands):
        # Each island looks right and down. The island it meets first is its neighbor.
        for dx, dy in DIRECTIONS[:2]:
            cx, cy = x + dx, y + dy
            while cx <= most_x and cy <= most_y:
                if (cx, cy) in index:
                    around[i][dx, dy] = len(ends), index[cx, cy]
                    around[index[cx, cy]][-dx, -dy] = len(ends), i
                    ends.append((i, index[cx, cy]))
                    break
                cx, cy = cx + dx, cy + dy
    at = [[] for _ in islands]
    for link, (a, b) in enumerate(ends):
        at[a].append(link)
        at[b].append(link)
    crossing = [[] for _ in ends]
    for first, (a, b) in enumerate(ends):
        # A link across, from the left end to the right, and a link down cross if they meet
        # between their ends. They can't meet at an end: there lies an island.
        if islands[a][1] != islands[b][1]:
            continue
        y, x0, x1 = islands[a][1], islands[a][0], islands[b][0]
        for second, (c, d) in enumerate(ends):
            x, y0, y1 = islands[c][0], islands[c][1], islands[d][1]
            if islands[c][0] == islands[d][0] and x0 < x < x1 and y0 < y < y1:
                crossing[first].append(second)
                crossing[second].append(first)
    return Net(
        islands, tuple(n for _, _, n in islands), tuple(ends), tuple(map(tuple, at)),
        tuple(map(tuple, crossing)), tuple(around),
    )


def count_bridges(net, counts, island):
    """Returns how many bridges end at an island."""
    return sum(counts[link] for link in net.at[island])


def is_connected(net, counts):
    """Tells whether the bridges join all islands into one group."""
    seen, todo = {0}, [0]
    while todo:
        for link in net.at[todo.pop()]:
            if counts[link]:
                other = net.ends[link][0] if net.ends[link][1] in seen else net.ends[link][1]
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
    return len(seen) == len(net.need)


def is_valid(net, counts):
    """Tells whether bridges obey the rules, though some islands may still need more:
    one to two bridges at a link, no island over its number, and no bridges that cross."""
    return (
        len(counts) == len(net.ends)
        and all(isinstance(count, int) and 0 <= count <= 2 for count in counts)
        and all(count_bridges(net, counts, i) <= n for i, n in enumerate(net.need))
        and not any(counts[link] and counts[other] for link in range(len(counts)) for other in net.crossing[link])
    )


def propagate(net, dom, touched=None):
    """Narrows what each link can still be, by the rules, and returns False if there is no way out.

    dom holds the possible numbers of bridges of each link. touched are the links that changed
    since the last call, or None for all. Two rules do it: an island's bridges add up to its number,
    so each link has at least what the others can't give and at most what they leave; and a link
    that has a bridge for sure leaves none for the links that cross it.
    """
    pending = set()
    for link in range(len(dom)) if touched is None else touched:
        pending.update(net.ends[link])
        if LOW[dom[link]] > 0:
            for other in net.crossing[link]:
                if dom[other] & 6:
                    dom[other] &= 1
                    if not dom[other]:
                        return False
                    pending.update(net.ends[other])
    while pending:
        island = pending.pop()
        need, links = net.need[island], net.at[island]
        low = sum(LOW[dom[link]] for link in links)
        high = sum(HIGH[dom[link]] for link in links)
        if low > need or high < need:
            return False
        for link in links:
            old = dom[link]
            least = max(LOW[old], need - (high - HIGH[old]))
            most = min(HIGH[old], need - (low - LOW[old]))
            if least > 2 or most < 0:
                return False
            new = old & ((1 << (most + 1)) - 1) & ~((1 << least) - 1)
            if not new:
                return False
            if new != old:
                dom[link] = new
                pending.update(net.ends[link])
                if LOW[new] > 0 and LOW[old] == 0:
                    for other in net.crossing[link]:
                        if dom[other] & 6:
                            dom[other] &= 1
                            if not dom[other]:
                                return False
                            pending.update(net.ends[other])
    return True


def can_connect(net, dom):
    """Tells whether the links that may still have a bridge join all islands into one group."""
    seen, todo = {0}, [0]
    while todo:
        for link in net.at[todo.pop()]:
            if HIGH[dom[link]]:
                a, b = net.ends[link]
                other = b if a in seen else a
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
    return len(seen) == len(net.need)


def find_undecided(dom):
    """Returns the links that can still be more than one number of bridges."""
    return [link for link, bits in enumerate(dom) if bits & (bits - 1)]


def search_solutions(net, dom, found, limit, touched=None):
    """Adds the solutions that fit dom to the list found, until it has limit of them.

    This is a search: it picks a link that is not decided, tries each number of bridges for it, and
    narrows the others by the rules after each try.
    """
    if not propagate(net, dom, touched) or not can_connect(net, dom):
        return
    undecided = find_undecided(dom)
    if not undecided:
        found.append(tuple(LOW[bits] for bits in dom))
        return
    link = undecided[0]
    for count in range(3):
        if dom[link] >> count & 1:
            child = list(dom)
            child[link] = 1 << count
            search_solutions(net, child, found, limit, [link])
            if len(found) >= limit:
                return


def find_solutions(net, limit=2):
    """Returns up to limit solutions of a net, each as the number of bridges of every link."""
    found = []
    search_solutions(net, [ALL] * len(net.ends), found, limit)
    return found


def probe_links(net, dom, stats):
    """Tries each number of bridges of each undecided link on its own, and takes out those after
    which the rules find no way out. Returns False if that leaves a link with none, and True otherwise.

    Each number taken out counts as a deep step in stats.
    """
    for link in find_undecided(dom):
        for count in range(3):
            if dom[link] >> count & 1 and dom[link] & (dom[link] - 1):
                child = list(dom)
                child[link] = 1 << count
                if not propagate(net, child, [link]) or not can_connect(net, child):
                    stats.deep += 1
                    dom[link] &= ~(1 << count)
                    if not propagate(net, dom, [link]):
                        return False
    return True


def reduce_by_logic(net, dom, stats, deep=True):
    """Narrows dom by the rules and, with deep, by trying one link at a time. Returns False if
    there is no way out."""
    while True:
        before = list(dom)
        if not propagate(net, dom) or not can_connect(net, dom):
            return False
        if deep and not probe_links(net, dom, stats):
            return False
        if dom == before:
            return True


def rate_level(net, dom=None, stats=None):
    """Solves a net the way a player could, and returns the Rating: the solution (or None), how many
    deep steps it took and how many guesses.

    The rules narrow the links first. What they can't decide, the deep steps decide: try a number
    of bridges for one link, and if the rules then find no way out, it can't be. When even that
    stops, a guess is needed: it tries the numbers of one link in turn, which counts as one guess for
    each number tried.
    """
    stats = stats or SimpleNamespace(deep=0, guesses=0)
    dom = [ALL] * len(net.ends) if dom is None else dom
    if reduce_by_logic(net, dom, stats):
        undecided = find_undecided(dom)
        if not undecided:
            return Rating(tuple(LOW[bits] for bits in dom), stats.deep, stats.guesses)
        link = undecided[0]
        for count in range(3):
            if dom[link] >> count & 1:
                stats.guesses += 1
                child = list(dom)
                child[link] = 1 << count
                rating = rate_level(net, child, stats)
                if rating.solution:
                    return rating
    return Rating(None, stats.deep, stats.guesses)


def find_hint(net, counts, solution, proved):
    """Returns the bridge to add or remove, as the pair (link, 1 or -1), or None if counts is the solution.

    A bridge that is too many comes first, because the solution is unique and so it can't be
    right. Then comes a bridge that the rules prove from the bridges so far, and if the rules need
    more than that, one from the solution. proved is what the rules prove without any bridges.
    """
    wrong = [link for link, count in enumerate(counts) if count > solution[link]]
    if wrong:
        wrong.sort(key=lambda link: HIGH[proved[link]] >= counts[link])
        return wrong[0], -1
    dom = [ALL & ~((1 << count) - 1) for count in counts]
    stats = SimpleNamespace(deep=0, guesses=0)
    for deep in (False, True):
        if not reduce_by_logic(net, dom, stats, deep):
            break
        for link, bits in enumerate(dom):
            if LOW[bits] > counts[link]:
                return link, 1
    for link, count in enumerate(counts):
        if solution[link] > count:
            return link, 1
    return None


class Game:
    """The rules: the islands of a level, the bridges built so far and the moves made."""

    def __init__(self, level=1, levels=None):
        self.levels = levels or read_levels()
        self.start(level)

    def start(self, level=None):
        """Starts a level, or the current one again."""
        if level is not None:
            self.level = level
        self.islands, self.width, self.height, self.fewest, self.key = self.levels[self.level - 1]
        self.net = make_net(self.islands)
        self.counts = (0,) * len(self.net.ends)
        self.history = []
        self.moves = 0
        self.hinted = set()
        self.solution = None
        self.proved = None

    def get_board(self):
        """Returns how far the level has come, in lists and numbers that JSON can save."""
        return {
            "start": self.key,
            "counts": list(self.counts),
            "history": [list(counts) for counts in self.history],
            "moves": self.moves,
            "hinted": [list(counts) for counts in self.hinted],
        }

    def resume(self, board):
        """Goes on with the level where a board from get_board() left it. Returns whether it could.

        A board from another level, or from this one before levels.txt changed, doesn't fit.
        """
        try:
            counts = tuple(board["counts"])
            history = [tuple(position) for position in board["history"]]
            hinted = {tuple(position) for position in board["hinted"]}
            moves = board["moves"]
            fits = type(moves) is int and moves >= 0 and board["start"] == self.key and all(
                is_valid(self.net, position) for position in [counts, *history, *hinted]
            )
        except (KeyError, TypeError, ValueError, OverflowError):
            return False
        if not fits:
            return False
        self.counts, self.history, self.hinted, self.moves = counts, history, hinted, moves
        return True

    @property
    def won(self):
        return (
            all(count_bridges(self.net, self.counts, i) == n for i, n in enumerate(self.net.need))
            and is_connected(self.net, self.counts)
        )

    @property
    def apart(self):
        """True if every island has its bridges, but they are not one group."""
        full = all(count_bridges(self.net, self.counts, i) == n for i, n in enumerate(self.net.need))
        return full and not is_connected(self.net, self.counts)

    @property
    def limits(self):
        """The most moves for three stars and for two."""
        return [math.ceil(factor * self.fewest) for factor in STAR_LIMITS]

    @property
    def stars(self):
        return max(1, 3 - sum(self.moves > limit for limit in self.limits) - len(self.hinted))

    def is_done(self, island):
        """Tells whether an island has as many bridges as its number."""
        return count_bridges(self.net, self.counts, island) == self.net.need[island]

    def get_block(self, link):
        """Returns why a bridge can't be added to a link: "full" or "crossed", or None if it can."""
        a, b = self.net.ends[link]
        if self.counts[link] == 2:
            return None
        if self.is_done(a) or self.is_done(b):
            return "full"
        if any(self.counts[other] for other in self.net.crossing[link]):
            return "crossed"
        return None

    def build(self, link):
        """Adds a bridge to a link: one, then two, and with two the next one removes them.

        Returns the number of bridges now, or None if the rules don't allow it.
        """
        if self.get_block(link):
            return None
        return self.set_count(link, (self.counts[link] + 1) % 3)

    def erase(self, link):
        """Removes the bridges of a link. Returns False if there were none."""
        if not self.counts[link]:
            return False
        self.set_count(link, 0)
        return True

    def set_count(self, link, count):
        self.history.append(self.counts)
        self.counts = self.counts[:link] + (count,) + self.counts[link + 1:]
        self.moves += 1
        return count

    def undo(self):
        """Takes back the last move, which still counts."""
        if self.history and not self.won:
            self.counts = self.history.pop()

    def get_solution(self):
        """Returns the one solution of the level."""
        if self.solution is None:
            self.solution = find_solutions(self.net, 1)[0]
            stats = SimpleNamespace(deep=0, guesses=0)
            self.proved = [ALL] * len(self.net.ends)
            reduce_by_logic(self.net, self.proved, stats)
        return self.solution

    def hint(self):
        """Returns a bridge to add or remove, as the pair (link, 1 or -1), or None. It costs a star."""
        if self.won:
            return None
        hint = find_hint(self.net, self.counts, self.get_solution(), self.proved)
        if hint:
            # Asking again about the same position is free.
            self.hinted.add(self.counts)
        return hint

    def next_level(self):
        """Starts the next level if this one is cleared. After the last level comes the first."""
        if self.won:
            self.start(self.level % len(self.levels) + 1)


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
        root.title("Bridges")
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

        self.family = family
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

    def place_islands(self):
        """Works out the size of a cell for this level and where the middle of each island goes."""
        g = self.game
        self.cell = min(BOARD_WIDTH / g.width, GRID_HEIGHT / g.height, CELL_MOST)
        left, top, right, _ = self.card_box
        x0 = (left + right) / 2 - g.width * self.cell * self.u / 2
        y0 = top + self.scale(INSET) + (GRID_HEIGHT - g.height * self.cell) * self.u / 2
        self.origin = (x0, y0)
        self.places = [
            (x0 + (x + 0.5) * self.cell * self.u, y0 + (y + 0.5) * self.cell * self.u) for x, y, _ in g.islands
        ]
        pixels = max(8, round(0.5 * self.cell * self.u))
        self.fonts["number"] = tkfont.Font(root=self.root, family=self.family, size=-pixels, weight="bold")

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
        """Forgets what was going on with the board before: another level or another try starts."""
        self.drag = None
        self.press = None
        self.hover = None
        self.hint = None
        self.place_islands()
        self.message = TIPS["drag"] if self.game.level == 1 else TIPS["double"] if self.game.level == 2 else ""

    def open_level(self, level=None):
        """Shows a level, or the current one from its start."""
        if level is None or level in range(1, len(self.game.levels) + 1):
            self.game.start(level)
            self.save_board()
            self.reset_board()
            self.draw_static()
            self.draw()

    def get_island(self, x, y):
        """Returns the number of the island at a point of the window, or None."""
        reach = 0.5 * self.cell * self.u
        for index, (cx, cy) in enumerate(self.places):
            if math.hypot(x - cx, y - cy) <= reach:
                return index
        return None

    def get_link(self, x, y):
        """Returns the number of the link whose bridge is at a point of the window, or None."""
        reach = 0.22 * self.cell * self.u
        for link, (a, b) in enumerate(self.game.net.ends):
            if self.game.counts[link]:
                (x0, y0), (x1, y1) = self.places[a], self.places[b]
                if min(x0, x1) - reach <= x <= max(x0, x1) + reach and min(y0, y1) - reach <= y <= max(y0, y1) + reach:
                    return link
        return None

    def get_target(self, source, x, y):
        """Returns the link toward which a drag from an island points, or None.

        It points to the neighbor in the direction in which the pointer went farthest from the island,
        once the pointer is far enough from it.
        """
        cx, cy = self.places[source]
        dx, dy = x - cx, y - cy
        if max(abs(dx), abs(dy)) < 0.5 * self.cell * self.u:
            return None
        direction = (1 if dx > 0 else -1, 0) if abs(dx) > abs(dy) else (0, 1 if dy > 0 else -1)
        found = self.game.net.around[source].get(direction)
        return found[0] if found else None

    def on_move(self, event):
        g = self.game
        island = None if g.won else self.get_island(event.x, event.y)
        link = None if g.won or island is not None else self.get_link(event.x, event.y)
        on_switch = "switch" in self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if island is not None or link is not None or on_switch else "")
        if (island, link) != self.hover:
            self.hover = (island, link)
            self.draw_board()

    def cancel_erase(self):
        """Takes back the question of the E key: anything but a second E cancels it."""
        if self.message == TIPS["erase"]:
            self.message = ""
            self.draw_numbers()

    def on_press(self, event):
        g = self.game
        self.cancel_erase()
        self.drag = self.press = None
        if "switch" in self.canvas.gettags("current"):
            # The switch takes the click: it is not a click on the board as well.
            self.toggle_theme()
        elif g.won:
            self.next_level()
        else:
            island = self.get_island(event.x, event.y)
            if island is not None:
                self.drag = SimpleNamespace(source=island, link=None)
            else:
                self.press = self.get_link(event.x, event.y)

    def on_drag(self, event):
        if self.drag is not None:
            link = self.get_target(self.drag.source, event.x, event.y)
            if link != self.drag.link:
                self.drag.link = link
                self.draw_board()

    def on_release(self, event):
        drag, press = self.drag, self.press
        self.drag = self.press = None
        if drag is not None:
            # The pointer may have moved on since the last drag event.
            link = self.get_target(drag.source, event.x, event.y)
            if link is not None:
                self.build(link)
        elif press is not None and self.get_link(event.x, event.y) == press:
            self.erase(press)
        self.draw_board()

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
            if key in ("space", "return"):
                self.next_level()
        elif key in ("u", "backspace"):
            g.undo()
            self.save_board()
            self.hint, self.message = None, ""
            self.draw()
        elif key == "h":
            self.show_hint()

    def next_level(self):
        self.game.next_level()
        self.open_level(self.game.level)

    def show_hint(self):
        """Marks the bridge to build or to remove next."""
        hint = self.game.hint()
        self.save_board()
        self.hint = hint
        self.message = "" if hint is None else TIPS["add" if hint[1] > 0 else "remove"]
        self.draw()

    def build(self, link):
        """Handles a drag toward a link: one bridge more, or the bridges removed after two."""
        g = self.game
        self.hint, self.message = None, ""
        block = g.get_block(link)
        if block:
            self.message = TIPS[block]
            self.draw_numbers()
        else:
            g.build(link)
            self.after_move()

    def erase(self, link):
        """Handles a click on a bridge: it goes."""
        self.hint, self.message = None, ""
        if self.game.erase(link):
            self.after_move()

    def after_move(self):
        """Saves the move, and the stars if the level is cleared."""
        g = self.game
        self.save_board()
        if g.won:
            best = dict(self.progress.get("stars", {}))
            level = str(g.level)
            best[level] = max(g.stars, best.get(level, 0))
            self.remember(stars=best)
        elif g.apart:
            self.message = TIPS["apart"]
        self.draw()

    def draw_static(self):
        """Draws what changes only with the theme or the level: the board, the cards and the labels."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        c.delete("all")

        # The board: a card with a dot on each cell of the grid.
        x0, y0, x1, y1 = self.card_box
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(16), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(16), fill=k["board"], outline=k["frame"], width=max(1, s(1.5)))
        g = self.game
        ox, oy = self.origin
        step = self.cell * self.u
        for row in range(g.height):
            for column in range(g.width):
                x, y = ox + (column + 0.5) * step, oy + (row + 0.5) * step
                c.create_oval(x - s(2), y - s(2), x + s(2), y + s(2), fill=k["dot"], outline="")

        x, y = self.title_xy
        c.create_text(x, y - s(2), text="ISLAND", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="BRIDGES", fill=k["accent"], font=f["title"], anchor="nw")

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
        """Draws what changes as the game goes on: the bridges, the numbers and the messages."""
        self.draw_board()
        self.draw_numbers()

    def draw_bridge(self, link, count, color, edge, width):
        """Draws one or two bridges between the two islands of a link. width is a share of a cell."""
        c, u = self.canvas, self.u
        (x0, y0), (x1, y1) = (self.places[end] for end in self.game.net.ends[link])
        # Two bridges run side by side, to the left and right of the line, or above and below it.
        side = 0.11 * self.cell * u
        offsets = (0,) if count == 1 else (-side, side)
        for offset in offsets:
            dx, dy = (0, offset) if y0 == y1 else (offset, 0)
            line = (x0 + dx, y0 + dy, x1 + dx, y1 + dy)
            c.create_line(*line, fill=edge, width=width * u * self.cell + 3 * u, capstyle=tk.ROUND, tags="board")
            c.create_line(*line, fill=color, width=width * u * self.cell, capstyle=tk.ROUND, tags="board")

    def draw_board(self):
        """Draws the bridges and the islands."""
        c, g, k, u = self.canvas, self.game, self.colors, self.u
        c.delete("board")
        c.delete("overlay")
        hover_island, hover_link = self.hover or (None, None)
        for link, count in enumerate(g.counts):
            if count:
                self.draw_bridge(link, count, k["plank"], k["plank_edge"], 0.13 if count == 1 else 0.075)
        marked = set()
        if self.hint:
            link, change = self.hint
            marked.update(g.net.ends[link])
            self.draw_bridge(link, g.counts[link] + max(change, 0), k["accent"], k["plank_edge"], 0.1)
        if hover_link is not None:
            count = g.counts[hover_link]
            color = mix_color(k["plank"], k["accent"], 0.6)
            self.draw_bridge(hover_link, count, color, k["plank_edge"], 0.13 if count == 1 else 0.075)
        # While dragging, a dashed line shows where the bridge goes.
        target = None
        if self.drag is not None and self.drag.link is not None:
            a, b = g.net.ends[self.drag.link]
            target = b if a == self.drag.source else a
            (x0, y0), (x1, y1) = self.places[a], self.places[b]
            c.create_line(
                x0, y0, x1, y1, fill=k["accent"], width=3 * u, dash=(round(7 * u), round(7 * u)),
                capstyle=tk.ROUND, tags="board",
            )
        radius = 0.38 * self.cell * u
        for index, ((x, y), (_, _, need)) in enumerate(zip(self.places, g.islands)):
            fill, ring, number = (
                (k["done"], k["done_ring"], k["done_number"]) if g.is_done(index)
                else (k["island"], k["ring"], k["number"])
            )
            active = index in marked or index == target or (self.drag and self.drag.source == index)
            if active or index == hover_island:
                ring = k["accent"]
            width = (3.5 if active else 2.5) * u
            c.create_oval(x - radius, y - radius, x + radius, y + radius, fill=fill, outline=ring, width=width, tags="board")
            c.create_text(x, y, text=str(need), fill=number, font=self.fonts["number"], tags="board")
        if g.won:
            self.draw_overlay()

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
        c.tag_raise("overlay")

    def draw_overlay(self):
        """Draws a card in the middle of the board when a level is cleared."""
        c, g, k, f, s = self.canvas, self.game, self.colors, self.fonts, self.scale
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
    keys = ["h", "t", "u", "r", "e", "t", "right", "left", "h"]

    def point(index, other=None):
        """Returns the middle of an island, or a point beside it toward another island."""
        x, y = app.places[index]
        if other is None:
            return SimpleNamespace(x=x, y=y)
        ox, oy = app.places[other]
        reach = 0.7 * app.cell * app.u
        if abs(ox - x) > abs(oy - y):
            return SimpleNamespace(x=x + math.copysign(reach, ox - x), y=y)
        return SimpleNamespace(x=x, y=y + math.copysign(reach, oy - y))

    def press(count=0):
        if count < 300:
            if count % 60 == 0:
                # Levels from the whole game, so that every size of board is drawn.
                app.open_level(1 + count * len(app.game.levels) // 300)
            hint = app.game.hint()
            if hint and hint[1] > 0:
                a, b = app.game.net.ends[hint[0]]
                end = point(a, b)
                app.on_press(point(a))
                app.on_move(end)
                app.on_drag(end)
                app.on_release(end)
            elif hint:
                a, b = app.game.net.ends[hint[0]]
                (x0, y0), (x1, y1) = app.places[a], app.places[b]
                middle = SimpleNamespace(x=(x0 + x1) / 2, y=(y0 + y1) / 2)
                app.on_press(middle)
                app.on_release(middle)
            elif app.game.won:
                app.on_press(SimpleNamespace(x=0, y=0))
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
