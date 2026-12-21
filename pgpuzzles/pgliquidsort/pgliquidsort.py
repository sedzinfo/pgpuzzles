"""Liquid Sort: a puzzle game of colored liquids in tubes, written with Python and tkinter.

Click a tube and then another one to pour the color on top of the first into the second. A color
goes only onto itself or into an empty tube. A level is cleared when every tube holds one color.

Run it with `python pgliquidsort.py`. It needs only the Python standard library, and levels.txt in
the same folder. With `--smoke-test` it plays by itself for a few seconds and closes, as the build
workflow runs it.
"""

import ctypes
import functools
import heapq
import itertools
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
PROGRESS_FILE = Path.home() / ".liquidsort.json"

# A tube is a string with one letter for each layer of color, from the bottom up, such as "rby".
# It has room for LAYERS layers, and a row of the board has room for ROW tubes.
LAYERS = 4
ROW = 7

# A level gives three stars. One goes out when the pours exceed the fewest possible by each of
# these factors, and one for each hint. The last star always stays.
STAR_LIMITS = (1.2, 1.6)

# The layout in pixels at 100% size. The window scales it to suit the screen.
BOARD_WIDTH, BOARD_HEIGHT = 660, 600
INSET = 18
PAD = 22
GAP = 20
SIDE = 200
DESIGN_HEIGHT = 2 * PAD + BOARD_HEIGHT + 2 * INSET

# A tube in the same pixels: its width and depth inside, the height of a layer and the thickness
# of the glass. PITCH is the distance between tubes, LIFT how far a selected tube is raised.
TUBE_WIDTH = 48
TUBE_DEPTH = 206
LAYER = 44
GLASS = 4
PITCH = 92
LIFT = 16

# Animations, in seconds: a tube moves to another one in MOVE_TIME, each layer flows in FLOW_TIME,
# and the events of a single tube take EVENT_TIMES.
MOVE_TIME = 0.2
FLOW_TIME = 0.15
EVENT_TIMES = {"lift": 0.08, "drop": 0.1, "shake": 0.35, "cork": 0.25, "reveal": 0.3, "open": 0.6}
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
        "glass": "#1a1e29",
        "rim": "#8f98b0",
        "shine": "#333a4c",
        "hidden": "#394052",
        "mark": "#b4bccf",
        "cork": "#c69c6d",
        "cloth": "#4c566e",
        "fold": "#3d465b",
        "stem": "#3f7d3a",
        "leaves": ("#58a34c", "#74c063"),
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
        "glass": "#f0f3f8",
        "rim": "#79839a",
        "shine": "#ffffff",
        "hidden": "#b3bac9",
        "mark": "#ffffff",
        "cork": "#b98a58",
        "cloth": "#9aa4ba",
        "fold": "#838ea6",
        "stem": "#3f7d3a",
        "leaves": ("#4e9a43", "#6db65c"),
    },
}

# The colors of the liquids: red, orange, yellow, lime, green, teal, sky, blue, purple, magenta,
# pink and brown.
LIQUIDS = {
    "r": "#e02424",
    "o": "#f28a0c",
    "y": "#ffe75c",
    "l": "#7bd92e",
    "g": "#12763a",
    "t": "#14b392",
    "s": "#70dcff",
    "b": "#2350ea",
    "p": "#9b63ff",
    "m": "#e322a4",
    "k": "#f2a5d8",
    "n": "#754a42",
}

TIPS = {
    "pour": "Click a tube, then the tube to pour it into.",
    "hidden": "A ? hides a color until nothing lies on top of it.",
    "wrap": "A wrapped tube opens when you finish the color of its ribbon.",
    "vines": "Vines wither when you finish a tube right beside them.",
    "stuck": "No pours left: undo with U or restart with R.",
    "lost": "No way out found from here: undo with U.",
    "erase": "Press E again to erase your stars and start again from level 1.",
}

CONTROLS = [
    (["Click"], "Pour"),
    (["U"], "Undo"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["←", "→"], "Other level"),
    (["L"], "Letters"),
    (["T"], "Theme"),
    (["E"], "Erase progress"),
    (["Esc"], "Quit"),
]

# What keeps a tube closed. A "wrap" opens when one of its keys, a color, is finished, and "vines"
# when one of their keys, the numbers of the tubes beside them, is finished.
Lock = namedtuple("Lock", "kind keys")
Level = namedtuple("Level", "tubes hidden locks fewest")
Step = namedtuple("Step", "tubes closed count parent pour")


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
def count_run(tube):
    """Returns how many layers on top of a tube have the same color. They move together."""
    return len(tube) - len(tube.rstrip(tube[-1:]))


@functools.lru_cache(maxsize=None)
def count_runs(tube):
    """Returns how many runs of one color a tube holds."""
    return sum(1 for _ in itertools.groupby(tube))


def is_finished(tube):
    """Tells whether a tube is full of one color."""
    return count_run(tube) == LAYERS


def get_rows(count):
    """Returns the numbers of the tubes in each row of a board with this many tubes."""
    if count <= ROW:
        return [range(count)]
    return [range((count + 1) // 2), range((count + 1) // 2, count)]


def get_beside(index, count):
    """Returns the numbers of the tubes right beside a tube."""
    row = next(row for row in get_rows(count) if index in row)
    return frozenset(place for place in (index - 1, index + 1) if place in row)


def read_level(line):
    """Returns a level from its line in levels.txt. The top of that file explains the format."""
    fewest, _, *words = line.split()
    tubes, hidden, locks = [], [], {}
    for index, word in enumerate(words):
        word, _, ribbon = word.partition("=")
        if ribbon:
            locks[index] = Lock("wrap", frozenset(ribbon))
        elif word.endswith("*"):
            locks[index] = Lock("vines", get_beside(index, len(words)))
        layers = word.strip("*-")
        tubes.append(layers.lower())
        hidden.append(sum(map(str.isupper, layers)))
    return Level(tuple(tubes), tuple(hidden), locks, int(fewest))


def read_levels(path=LEVELS_FILE):
    """Returns the levels of a file: one on each line, except for the lines that start with a #."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [read_level(line) for line in lines if line and not line.startswith("#")]


def find_closed(tubes, locks):
    """Returns the numbers of the tubes that are still closed."""
    finished = {key for index, tube in enumerate(tubes) if is_finished(tube) for key in (index, tube[0])}
    return frozenset(index for index, lock in locks.items() if lock.keys.isdisjoint(finished))


def has_vines(closed, locks):
    """Tells whether vines keep one of the closed tubes closed."""
    return any(locks[index].kind == "vines" for index in closed)


def find_pours(tubes, closed, moves=True):
    """Returns the possible pours, as pairs of the numbers of the two tubes.

    Without moves, those that only move all of a color to an empty tube are left out.
    """
    targets = [(index, tube) for index, tube in enumerate(tubes) if len(tube) < LAYERS and index not in closed]
    pours = []
    for source, tube in enumerate(tubes):
        if tube and source not in closed and not is_finished(tube):
            for target, other in targets:
                if other:
                    if other[-1] == tube[-1] and target != source:
                        pours.append((source, target))
                elif moves or count_run(tube) < len(tube):
                    pours.append((source, target))
    return pours


def pour_liquid(tubes, source, target):
    """Returns the tubes after a pour: as much of the color on top goes over as there is room for."""
    count = min(count_run(tubes[source]), LAYERS - len(tubes[target]))
    result = list(tubes)
    result[target] += result[source][-count:]
    result[source] = result[source][:-count]
    return tuple(result)


def fits_start(tubes, start):
    """Tells whether tubes can be a position of the level that starts with start: as many tubes,
    none over full, and the same liquids."""
    return (
        len(tubes) == len(start)
        and all(isinstance(tube, str) and len(tube) <= LAYERS for tube in tubes)
        and sorted("".join(tubes)) == sorted("".join(start))
    )


def make_key(tubes, closed, locks):
    """Returns what matters of a position. The order of the tubes doesn't, except beside vines."""
    beside = {place for index in closed if locks[index].kind == "vines" for place in locks[index].keys}
    others = sorted(tube for index, tube in enumerate(tubes) if index not in beside)
    return closed, tuple(tubes[place] for place in sorted(beside)), tuple(others)


def solve(tubes, locks, known=None, weight=1.5, most=5000):
    """Returns pours that finish every tube, or None if there are none.

    This is an A* search. It goes on from the position with the lowest sum of the pours so far and
    weight times the pours still needed, which are at least the runs that are too many, because a
    pour joins two runs at most. A weight of 1 finds the fewest pours, and more weight finds some
    sooner. The search gives up after most positions.

    known is a dictionary of positions and whether they can be solved. The search adds to it, and
    the pours it returns end at a position that can be.
    """
    known = {} if known is None else known
    colors = len(set("".join(tubes)))
    closed = find_closed(tubes, locks)
    start = make_key(tubes, closed, locks)
    steps = {start: Step(tubes, closed, 0, None, None)}
    heap = [(0, 0, start)]
    while heap and len(steps) < most:
        key = heapq.heappop(heap)[-1]
        step = steps[key]
        if known.get(key) or sum(map(count_runs, step.tubes)) == colors:
            pours = []
            while step.parent is not None:
                known[key] = True
                pours.append(step.pour)
                key = step.parent
                step = steps[key]
            known[key] = True
            return pours[::-1]
        vines = has_vines(step.closed, locks)
        for pour in find_pours(step.tubes, step.closed, moves=vines):
            tubes = pour_liquid(step.tubes, *pour)
            finishes = is_finished(tubes[pour[1]])
            closed = find_closed(tubes, locks) if finishes else step.closed
            child = make_key(tubes, closed, locks)
            count = step.count + 1
            if known.get(child) is not False and (child not in steps or count < steps[child].count):
                steps[child] = Step(tubes, closed, count, key, pour)
                needed = sum(map(count_runs, tubes)) - colors
                # Of positions that look equally good, the newest comes first.
                heapq.heappush(heap, (count + weight * needed, -len(steps), child))
            if finishes and not vines:
                # Finishing a tube is never a mistake, so the other pours don't matter. Beside
                # vines it does matter which tube is finished.
                break
    if heap:
        known[start] = False
    else:
        known.update(dict.fromkeys(steps, False))
    return None


class Game:
    """The rules: the tubes of a level, what is still hidden or closed, and the pours made."""

    def __init__(self, level=1, levels=None):
        self.levels = levels or read_levels()
        self.start(level)

    def start(self, level=None):
        """Starts a level, or the current one again."""
        if level is not None:
            self.level = level
        self.tubes, hidden, self.locks, self.fewest = self.levels[self.level - 1]
        self.hidden = list(hidden)
        self.history = []
        self.pours = 0
        self.hinted = set()
        self.plan = []

    def get_board(self):
        """Returns how far the level has come, in lists and numbers that JSON can save."""
        return {
            "start": list(self.levels[self.level - 1].tubes),
            "tubes": list(self.tubes),
            "hidden": list(self.hidden),
            "history": [list(tubes) for tubes in self.history],
            "pours": self.pours,
            "hinted": [list(tubes) for tubes in self.hinted],
        }

    def resume(self, board):
        """Goes on with the level where a board from get_board() left it. Returns whether it could.

        A board from another level, or from this one before levels.txt changed, doesn't fit.
        """
        start = self.levels[self.level - 1].tubes
        try:
            tubes = tuple(board["tubes"])
            history = [tuple(position) for position in board["history"]]
            hinted = {tuple(position) for position in board["hinted"]}
            hidden = [int(count) for count in board["hidden"]]
            pours = int(board["pours"])
            fits = (
                tuple(board["start"]) == start
                and all(fits_start(position, start) for position in [tubes, *history, *hinted])
                and len(hidden) == len(tubes)
                and all(0 <= count <= len(tube) for count, tube in zip(hidden, tubes))
            )
        except (KeyError, TypeError, ValueError):
            return False
        if not fits:
            return False
        self.tubes, self.hidden, self.history, self.pours, self.hinted = tubes, hidden, history, pours, hinted
        self.plan = []
        return True

    @property
    def closed(self):
        return find_closed(self.tubes, self.locks)

    @property
    def won(self):
        return all(not tube or is_finished(tube) for tube in self.tubes)

    @property
    def stuck(self):
        vines = has_vines(self.closed, self.locks)
        return not self.won and not find_pours(self.tubes, self.closed, moves=vines)

    @property
    def limits(self):
        """The most pours for three stars and for two."""
        return [math.ceil(factor * self.fewest) for factor in STAR_LIMITS]

    @property
    def stars(self):
        return max(1, 3 - sum(self.pours > limit for limit in self.limits) - len(self.hinted))

    def get_twists(self, level):
        """Returns what makes a level special: "hidden" layers, a "wrap" or "vines"."""
        _, hidden, locks, _ = self.levels[level - 1]
        return {lock.kind for lock in locks.values()} | ({"hidden"} if any(hidden) else set())

    def get_news(self):
        """Returns the twists of this level that no level before it has."""
        return self.get_twists(self.level).difference(*map(self.get_twists, range(1, self.level)))

    def can_select(self, index):
        """Tells whether there is something to pour out of a tube."""
        tube = self.tubes[index]
        return bool(tube) and not is_finished(tube) and index not in self.closed

    def pour(self, source, target):
        """Pours one tube into another. Returns what happened, or None if the rules don't allow it."""
        closed = self.closed
        if (source, target) not in find_pours(self.tubes, closed):
            return None
        before = self.tubes
        self.history.append(before)
        self.tubes = pour_liquid(before, source, target)
        self.pours += 1
        self.plan = self.plan[1:] if self.plan[:1] == [(source, target)] else []
        # All of the color that is on top now shows.
        tube, hidden = self.tubes[source], self.hidden[source]
        self.hidden[source] = min(hidden, len(tube) - count_run(tube))
        return SimpleNamespace(
            source=source, target=target, before=before[source], after=self.tubes[target],
            count=len(before[source]) - len(tube), hidden=hidden, revealed=self.hidden[source] < hidden,
            finished=is_finished(self.tubes[target]), opened=closed - self.closed,
        )

    def undo(self):
        """Takes back the last pour, which still counts. Colors that showed stay visible."""
        if self.history and not self.won:
            self.tubes = self.history.pop()
            self.plan = []

    def hint(self):
        """Returns a pour on the way to the end, or None if there is no way. It costs a star."""
        if not self.plan:
            self.plan = solve(self.tubes, self.locks) or []
        if not self.plan:
            return None
        # Asking again about the same position is free.
        self.hinted.add(self.tubes)
        return self.plan[0]

    def next_level(self):
        """Starts the next level if this one is cleared. After the last level comes the first."""
        if self.won:
            self.start(self.level % len(self.levels) + 1)


def ease(amount):
    """Returns an amount from 0 to 1 that starts and ends slowly, for movements."""
    amount = min(max(amount, 0), 1)
    return amount * amount * (3 - 2 * amount)


def get_outline(width, depth):
    """Returns the outline of a tube with its mouth at height 0, from one end of the lip to the other."""
    radius = width / 2
    arc = [math.pi * i / 18 for i in range(19)]
    bottom = [(-radius * math.cos(a), depth - radius + radius * math.sin(a)) for a in arc]
    return [(-radius, 0)] + bottom + [(radius, 0)]


def turn_points(points, angle):
    """Returns points turned clockwise around (0, 0)."""
    sin, cos = math.sin(angle), math.cos(angle)
    return [(x * cos - y * sin, x * sin + y * cos) for x, y in points]


def clip_below(points, level):
    """Returns the part of a shape that lies below a height. Heights count down from the top."""
    result = []
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        if y0 >= level:
            result.append((x0, y0))
        if (y0 >= level) != (y1 >= level):
            result.append((x0 + (x1 - x0) * (level - y0) / (y1 - y0), level))
    return result


def compute_area(points):
    """Returns the area of a shape."""
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))) / 2


def bisect(low, high, is_low):
    """Returns the value between low and high where is_low() changes from true to false."""
    for _ in range(20):
        middle = (low + high) / 2
        if is_low(middle):
            low = middle
        else:
            high = middle
    return high


INSIDE = get_outline(TUBE_WIDTH, TUBE_DEPTH)


def get_level_height(layers):
    """Returns how high this many layers stand in an upright tube, from its mouth down."""
    return TUBE_DEPTH - layers * LAYER


@functools.lru_cache(maxsize=1000)
def get_surface(layers, angle):
    """Returns how high this many layers stand in a tilted tube, from the lower end of its lip down."""
    if angle == 0:
        return get_level_height(layers)
    area = compute_area(clip_below(INSIDE, get_level_height(layers)))
    points = turn_points([(x - TUBE_WIDTH / 2, y) for x, y in INSIDE], angle)
    highest, lowest = min(y for _, y in points), max(y for _, y in points)
    return bisect(highest, lowest, lambda level: compute_area(clip_below(points, level)) > area)


@functools.lru_cache(maxsize=None)
def get_tilt(layers):
    """Returns the angle at which this many layers reach the lip of a tube, so that they flow out."""
    return bisect(0, math.pi / 2, lambda angle: get_surface(layers, angle) > 0)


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
        root.title("Liquid Sort")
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
            "mark": font(20, "bold"),
            "overlay": font(26, "bold"),
        }

    def place_tubes(self):
        """Works out where the middle of the mouth of each tube goes."""
        rows = get_rows(len(self.game.tubes))
        tops = [(BOARD_HEIGHT - TUBE_DEPTH) / 2] if len(rows) == 1 else [54, 328]
        left, top, right, _ = self.card_box
        self.places = [
            ((left + right) / 2 + (index - (row[0] + row[-1]) / 2) * PITCH * self.u, top + self.scale(INSET + height))
            for row, height in zip(rows, tops) for index in row
        ]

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
        """Forgets what was going on with the tubes before: another level or another try starts."""
        self.pours = []
        self.events = {}
        self.drawn = set()
        self.selected = None
        self.goal = None
        self.hover = None
        self.place_tubes()
        news = sorted(self.game.get_news())
        self.message = TIPS["pour"] if self.game.level == 1 else TIPS[news[0]] if news else ""

    def open_level(self, level=None):
        """Shows a level, or the current one from its start."""
        if level is None or level in range(1, len(self.game.levels) + 1):
            self.game.start(level)
            self.save_board()
            self.reset_board()
            self.draw_static()
            self.draw()

    def get_tube(self, x, y):
        """Returns the number of the tube at a point of the window, or None."""
        for index, (left, top) in enumerate(self.places):
            if abs(x - left) <= self.u * PITCH / 2 and -self.u * 2 * LIFT <= y - top <= self.u * (TUBE_DEPTH + LIFT):
                return index
        return None

    def on_move(self, event):
        hover = None if self.game.won else self.get_tube(event.x, event.y)
        on_switch = "switch" in self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if hover is not None or on_switch else "")
        if hover != self.hover:
            changed = {self.hover, hover} - {None}
            self.hover = hover
            self.redraw(changed)

    def cancel_erase(self):
        """Takes back the question whether to erase the progress."""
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
            self.choose(self.get_tube(event.x, event.y))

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
        elif key == "l":
            self.letters = not self.letters
            self.remember(letters=self.letters)
            self.draw()
        elif key == "e":
            # The first E asks, under the tubes. Another E while the question shows erases.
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
            self.pours, self.events, self.selected, self.goal, self.message = [], {}, None, None, ""
            self.draw()
        elif key == "h":
            self.show_hint()

    def next_level(self):
        if not self.pours and not self.events:
            self.game.next_level()
            self.open_level(self.game.level)

    def show_hint(self):
        """Raises the tube to pour next and marks the one to pour it into."""
        pour = self.game.hint()
        self.save_board()
        self.message = "" if pour else TIPS["lost"]
        self.select(pour[0] if pour else None)
        self.goal = pour[1] if pour else None
        self.draw()

    def choose(self, index):
        """Handles a click on a tube, or beside the tubes if index is None."""
        g, source = self.game, self.selected
        self.message = ""
        if None not in (source, index) and source != index and self.pour(source, index):
            return
        if index is None or index == source:
            self.select(None)
        elif g.can_select(index):
            self.select(index)
        else:
            # There is nothing to pour out of this tube: say why if it is closed.
            self.select(None)
            if index in g.closed:
                self.message = TIPS[g.locks[index].kind]
            self.events["shake", index] = time.perf_counter()
        self.draw_numbers()
        self.animate()

    def select(self, index):
        """Raises a tube to pour it next, and puts down the one that was raised before."""
        now = time.perf_counter()
        self.clear_goal()
        if index == self.selected:
            return
        if self.selected is not None:
            self.events["drop", self.selected] = now
        if index is not None:
            self.settle(index)
            self.events["lift", index] = now
        self.selected = index

    def clear_goal(self):
        """Removes the mark that a hint put on the tube to pour into."""
        if self.goal is not None:
            self.drawn.add(self.goal)
            self.goal = None

    def settle(self, *indexes):
        """Ends the pours and other events of some tubes at once, because they are needed again."""
        ended = [pour for pour in self.pours if {pour.source, pour.target} & set(indexes)]
        tubes = set(indexes).union(*({pour.source, pour.target} for pour in ended))
        self.pours = [pour for pour in self.pours if pour not in ended]
        self.events = {event: start for event, start in self.events.items() if event[1] not in tubes}

    def pour(self, source, target):
        """Pours one tube into another and starts the animation. Returns whether the rules allow it."""
        pour = self.game.pour(source, target)
        if pour is None:
            return False
        self.save_board()
        self.settle(source, target)
        self.clear_goal()
        self.selected = None
        pour.start = time.perf_counter()
        pour.flow_start = pour.start + MOVE_TIME
        pour.flow_end = pour.flow_start + pour.count * FLOW_TIME
        pour.end = pour.flow_end + MOVE_TIME
        # The tube tilts from the side it comes from, unless the board ends there.
        x0, x1 = self.places[source][0], self.places[target][0]
        left, _, right, _ = self.card_box
        pour.side = 1 if x0 > x1 or (x0 == x1 and x1 < (left + right) / 2) else -1
        if not left < x1 + pour.side * TUBE_DEPTH * self.u < right:
            pour.side = -pour.side
        self.pours.append(pour)
        if pour.finished:
            self.events["cork", target] = pour.flow_end
        if pour.revealed:
            self.events["reveal", source] = pour.flow_end
        for index in pour.opened:
            self.events["open", index] = pour.flow_end
        if self.game.won:
            best = dict(self.progress.get("stars", {}))
            level = str(self.game.level)
            best[level] = max(self.game.stars, best.get(level, 0))
            self.remember(stars=best)
        elif self.game.stuck:
            self.message = TIPS["stuck"]
        self.draw_numbers()
        self.animate()
        return True

    def animate(self):
        """Draws the tubes that move or change, again and again until none does."""
        if self.animation_id is not None:
            self.root.after_cancel(self.animation_id)
            self.animation_id = None
        now = time.perf_counter()
        self.pours = [pour for pour in self.pours if now < pour.end]
        self.events = {event: start for event, start in self.events.items() if now < start + EVENT_TIMES[event[0]]}
        moving = {index for _, index in self.events}.union(*({pour.source, pour.target} for pour in self.pours))
        # The tubes that moved a moment ago are drawn once more, at rest.
        self.redraw(moving | self.drawn, now)
        self.drawn = moving
        if moving:
            self.animation_id = self.root.after(FRAME_MS, self.animate)
        elif self.game.won:
            self.draw_overlay()

    def get_progress(self, event, index, now):
        """Returns how far an event of a tube is, from 0 to 1. It is 1 if there is no such event."""
        start = self.events.get((event, index))
        return 1 if start is None else min(max((now - start) / EVENT_TIMES[event], 0), 1)

    def get_look(self, index, now):
        """Returns where a tube is, how far it tilts and what is in it at this moment.

        x and y are the point of its mouth around which it turns, which is pivot away from the
        middle. stream is the color that falls into it and the height from which it falls.
        """
        g, u = self.game, self.u
        x, y = self.places[index]
        raised = self.get_progress("lift", index, now) if index == self.selected else 1 - self.get_progress("drop", index, now)
        shake = self.get_progress("shake", index, now)
        look = SimpleNamespace(
            x=x + 5 * u * math.sin(6 * math.pi * shake) * (1 - shake), y=y - LIFT * u * raised, pivot=0, angle=0,
            liquid=g.tubes[index], layers=len(g.tubes[index]), hidden=g.hidden[index], stream=None,
        )
        for pour in self.pours:
            if index not in (pour.source, pour.target):
                continue
            poured = min(max((now - pour.flow_start) / FLOW_TIME, 0), pour.count)
            left = round(len(pour.before) - poured, 2)
            tilt = get_tilt(left)
            # The lip stays above the other tube, the higher the less this tube tilts.
            lip_x, lip_y = self.places[pour.target]
            lip_y -= u * max(12, 0.7 * TUBE_WIDTH / math.tan(tilt))
            if index == pour.target:
                look.liquid, look.layers = pour.after, len(pour.after) - pour.count + poured
                if pour.flow_start <= now < pour.flow_end:
                    look.stream = pour.after[-1], lip_y
            else:
                back = ease((now - pour.flow_end) / MOVE_TIME)
                out = ease((now - pour.start) / MOVE_TIME) - back
                look.pivot = -pour.side * TUBE_WIDTH / 2
                look.angle = -pour.side * round(tilt * out, 3)
                home_x, home_y = x + look.pivot * u, y - LIFT * u * (1 - back)
                look.x, look.y = home_x + (lip_x - home_x) * out, home_y + (lip_y - home_y) * out
                look.liquid, look.layers = pour.before, left
                if now < pour.flow_end:
                    look.hidden = pour.hidden
        return look

    def redraw(self, indexes, now=None):
        """Draws some tubes again. Those that are poured out come last, so they are in front."""
        now = now or time.perf_counter()
        sources = {pour.source for pour in self.pours}
        for index in sorted(indexes, key=lambda index: (index in sources, index)):
            self.draw_tube(index, now)
        self.canvas.tag_raise("overlay")

    def draw_tube(self, index, now):
        """Draws a tube: the glass, the liquid in it and what covers it."""
        c, g, k, u = self.canvas, self.game, self.colors, self.u
        tag = f"tube{index}"
        c.delete(tag)
        look = self.get_look(index, now)
        lock = g.locks.get(index)
        # How much of the cloth or the vines is still there.
        cover = 0 if lock is None else 1 if index in g.closed else 1 - self.get_progress("open", index, now)

        def to_window(points):
            """Returns points of the upright tube as points of the window."""
            turned = turn_points([(x - look.pivot, y) for x, y in points], look.angle)
            return [(look.x + x * u, look.y + y * u) for x, y in turned]

        inside = to_window(INSIDE)
        shine = to_window([(-0.34 * TUBE_WIDTH, 16), (-0.34 * TUBE_WIDTH, TUBE_DEPTH - 0.7 * TUBE_WIDTH)])
        c.create_polygon(inside, fill=k["glass"], outline="", tags=tag)
        c.create_line(shine, fill=k["shine"], width=4 * u, capstyle=tk.ROUND, tags=tag)
        if look.stream:
            color, height = look.stream
            surface = look.y + get_level_height(look.layers) * u
            c.create_line(look.x, height, look.x, surface + 2, fill=LIQUIDS[color], width=7 * u, tags=tag)

        # From the top down: each color is drawn down to the bottom, and the next one over it.
        revealed = self.get_progress("reveal", index, now)
        top = len(look.liquid)
        while top:
            hides = top <= look.hidden
            color = k["hidden"] if hides else LIQUIDS[look.liquid[top - 1]]
            if not hides and top == len(look.liquid):
                color = mix_color(k["hidden"], color, revealed)
            color = mix_color(color, k["board"], 0.45 * cover)
            surface = look.y + get_surface(round(min(top, look.layers), 2), abs(look.angle)) * u
            body = clip_below(inside, surface)
            if len(body) > 2:
                c.create_polygon(body, fill=color, outline="", tags=tag)
            light = clip_below(shine, surface)
            if light:
                c.create_line(light, fill=mix_color(color, "#ffffff", 0.35), width=4 * u, tags=tag)
            top -= look.hidden if hides else count_run(look.liquid[look.hidden:top])
        for layer, letter in enumerate(look.liquid):
            hides = layer < look.hidden
            if (hides or self.letters) and layer + 0.5 < look.layers:
                [(x, y)] = to_window([(0, get_level_height(layer + 0.5))])
                color = k["mark"] if hides else get_text_color(LIQUIDS[letter])
                c.create_text(x, y, text="?" if hides else letter.upper(), fill=color, font=self.fonts["mark"], tags=tag)

        if is_finished(g.tubes[index]):
            self.draw_cork(look, self.get_progress("cork", index, now), tag)
        marked = index in (self.selected, self.goal)
        rim = k["accent"] if marked else mix_color(k["rim"], k["accent"], 0.5 if index == self.hover else 0)
        rim = mix_color(rim, k["board"], 0.3 * cover)
        outline = to_window(get_outline(TUBE_WIDTH + GLASS, TUBE_DEPTH + GLASS / 2))
        # A wider line below in a fainter color makes the edge look smooth.
        c.create_line(outline, fill=mix_color(rim, k["board"], 0.6), width=GLASS * u + 1.5, tags=tag)
        c.create_line(outline, fill=rim, width=GLASS * u, tags=tag)
        lip = to_window([(-TUBE_WIDTH / 2 - 5, 0), (TUBE_WIDTH / 2 + 5, 0)])
        c.create_line(lip, fill=rim, width=7 * u, capstyle=tk.ROUND, tags=tag)
        if cover and lock.kind == "wrap":
            self.draw_cloth(look, min(lock.keys), cover, tag)
        elif cover:
            self.draw_vines(look, cover, tag)

    def draw_cork(self, look, amount, tag):
        """Draws the cork of a finished tube, which drops into place as amount goes from 0 to 1."""
        if amount > 0:
            u, half = self.u, TUBE_WIDTH / 2
            y = look.y - 30 * u * (1 - ease(amount))
            points = [(1 - half, -13), (half - 1, -13), (half - 4, 12), (4 - half, 12)]
            self.canvas.create_polygon(
                [(look.x + px * u, y + py * u) for px, py in points],
                fill=self.colors["cork"], outline=self.colors["cork"], width=3 * u, joinstyle=tk.ROUND, tags=tag,
            )

    def draw_cloth(self, look, color, cover, tag):
        """Draws the cloth around a wrapped tube. It falls down as cover goes from 1 to 0."""
        c, k, u = self.canvas, self.colors, self.u
        half = TUBE_WIDTH / 2 + GLASS + 4
        depth = TUBE_DEPTH + GLASS + 4
        height = 10 + (1 - cover) * depth

        def to_window(points):
            return [(look.x + x * u, look.y + y * u) for x, y in points]

        cloth = clip_below(get_outline(2 * half, depth), height)
        if len(cloth) < 3:
            return
        c.create_polygon(to_window(cloth), fill=k["cloth"], outline=k["cloth"], width=2 * u, tags=tag)
        for x, bottom in ((-0.55, 0.88), (-0.12, 0.97), (0.36, 0.94)):
            if height + 8 < bottom * depth:
                fold = to_window([(x * half, height + 8), (x * half, bottom * depth)])
                c.create_line(fold, fill=k["fold"], width=3 * u, capstyle=tk.ROUND, tags=tag)
        if cover == 1:
            # The ribbon shows the color that opens the tube, with a bow in the middle.
            ribbon, y = LIQUIDS[color], 0.46 * TUBE_DEPTH
            dark = mix_color(ribbon, "#000000", 0.25)
            c.create_rectangle(to_window([(-half - 1, y - 12), (half + 1, y + 12)]), fill=ribbon, outline="", tags=tag)
            for side in (-1, 1):
                bow = to_window([(0, y), (side * 21, y - 15), (side * 21, y + 15)])
                c.create_polygon(bow, fill=ribbon, outline=dark, width=2 * u, joinstyle=tk.ROUND, tags=tag)
            c.create_oval(to_window([(-7, y - 7), (7, y + 7)]), fill=ribbon, outline=dark, width=2 * u, tags=tag)
            if self.letters:
                [(x, y)] = to_window([(0, y + 34)])
                c.create_text(x, y, text=color.upper(), fill=k["text"], font=self.fonts["mark"], tags=tag)

    def draw_vines(self, look, cover, tag):
        """Draws the vines around a tube. They shrink as cover goes from 1 to 0."""
        c, k, u = self.canvas, self.colors, self.u
        half, depth = TUBE_WIDTH / 2 + GLASS, TUBE_DEPTH + GLASS + 6

        def get_point(side, part):
            """Returns a point of one of the two vines, part of the way up the tube."""
            x = side * half * math.cos(2.5 * math.pi * part)
            return look.x + x * u, look.y + (depth - part * (depth + 4)) * u

        for side in (-1, 1):
            stem = [get_point(side, cover * i / 24) for i in range(25)]
            c.create_line(stem, fill=k["stem"], width=4 * u, smooth=True, capstyle=tk.ROUND, tags=tag)
        for i in range(15):
            part = (i + 0.5) / 15
            if part < cover:
                side = 1 if i % 2 else -1
                x, y = get_point(side, part)
                angle = math.pi * (0.5 - side * 0.32 + 0.21 * (i % 3 - 1))
                self.draw_leaf(x, y, angle, 19 * u, k["leaves"][i // 2 % 2], tag)

    def draw_leaf(self, x, y, angle, size, color, tag):
        """Draws a leaf that grows out of a point. An angle of 0 points to the right, and more of it turns up."""
        shape = [(0, 0), (0.45, 0.36), (1.15, 0), (0.45, -0.36)]
        points = [(x + px * size, y + py * size) for px, py in turn_points(shape, -angle)]
        self.canvas.create_polygon(points, fill=color, outline=self.colors["stem"], width=1, smooth=True, tags=tag)
        self.canvas.create_line(
            points[0], ((points[0][0] + points[2][0]) / 2, (points[0][1] + points[2][1]) / 2),
            fill=self.colors["stem"], tags=tag,
        )

    def draw_static(self):
        """Draws what changes only with the theme or the level: the board, the cards and the labels."""
        c, k, f, s, u = self.canvas, self.colors, self.fonts, self.scale, self.u
        c.delete("all")

        # The board: a card with a shelf under each row of tubes.
        x0, y0, x1, y1 = self.card_box
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(16), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(16), fill=k["board"], outline=k["frame"], width=max(1, s(1.5)))
        for row in get_rows(len(self.places)):
            (left, y), (right, _) = self.places[row[0]], self.places[row[-1]]
            y += (TUBE_DEPTH + GLASS + 4) * u
            c.create_line(
                left - 0.45 * PITCH * u, y, right + 0.45 * PITCH * u, y,
                fill=k["line"], width=6 * u, capstyle=tk.ROUND,
            )

        x, y = self.title_xy
        c.create_text(x, y - s(2), text="LIQUID", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="SORT", fill=k["accent"], font=f["title"], anchor="nw")

        for box, label in ((self.level_box, "LEVEL"), (self.keys_box, "CONTROLS")):
            self.draw_card(box)
            c.create_text(
                box[0] + s(16), box[1] + s(16), text=label, fill=k["muted"], font=f["label"], anchor="nw"
            )

        x0, y0, x1, y1 = self.level_box
        c.create_line(x0 + s(16), y0 + s(90), x1 - s(16), y0 + s(90), fill=k["line"], width=max(1, s(1)))
        c.create_text(x0 + s(16), y0 + s(104), text="POURS", fill=k["muted"], font=f["label"], anchor="nw")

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
        """Draws what changes as the game goes on: the tubes, the numbers and the messages."""
        self.canvas.delete("overlay")
        self.redraw(range(len(self.places)))
        self.draw_numbers()
        self.animate()

    def draw_stars(self, x, y, radius, count, tag):
        """Draws three stars next to each other, with their middle at x. The first count are lit."""
        for star in range(3):
            color = self.colors["accent"] if star < count else self.colors["track"]
            create_star(self.canvas, x + (star - 1) * 2.4 * radius, y, radius, color, tags=tag)

    def draw_numbers(self):
        """Draws the numbers of the side cards and the message under the tubes."""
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
        # After the slash: the most pours for the stars that are still lit. The last one always stays.
        limit = next((f" / {limit}" for limit in g.limits if g.pours <= limit and g.stars > 1), "")
        c.create_text(
            x0 + s(16), y0 + s(124), text=f"{g.pours}{limit}", fill=k["text"], font=f["value"],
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
    keys = ["h", "t", "l", "u", "r", "e", "t", "right", "left", "l"]

    def press(count=0):
        if count < 300:
            if count % 60 == 0:
                # Levels from the whole game, so that everything that can cover a tube is drawn.
                app.open_level(1 + count * len(app.game.levels) // 300)
            pour = app.game.hint()
            for index in pour or ():
                x, y = app.places[index]
                app.on_move(SimpleNamespace(x=x, y=y + 10))
                app.on_click(SimpleNamespace(x=x, y=y + 10))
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
