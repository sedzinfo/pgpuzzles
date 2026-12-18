"""Arrow Untangle: a puzzle game of tangled arrows, written with Python and tkinter.

Click an arrow to slide it off the board the way its head points. It leaves only if nothing
stands in its way; if something does, it bumps into it and you lose a life.

Run it with `python arrowuntangle.py`. It needs only the Python standard library.
With `--smoke-test` it plays by itself for a few seconds and closes, as the build workflow runs it.
"""

import ctypes
import math
import random
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from types import SimpleNamespace

DIRECTIONS = [(1, 0), (-1, 0), (0, 1), (0, -1)]
LIVES = 3
SMALLEST, LARGEST = 5, 14

# The layout in pixels at 100% size. The window scales it to suit the screen.
BOARD = 600
INSET = 18
PAD = 22
GAP = 20
SIDE = 200
DESIGN_HEIGHT = 2 * PAD + BOARD + 2 * INSET

# Animations: arrows leave at OUT_SPEED cells a second; a blocked arrow moves to what stops it
# and back at BUMP_SPEED cells a second.
OUT_SPEED = 26
BUMP_SPEED = 18
FRAME_MS = 15

THEMES = {
    "dark": {
        "page": "#1b1e28",
        "card": "#252a36",
        "shadow": "#13151c",
        "frame": "#4f5870",
        "board": "#0f1118",
        "dot": "#2c3140",
        "line": "#323848",
        "keycap": "#343a49",
        "keyedge": "#1e222c",
        "track": "#3a4052",
        "knob": "#1b1e28",
        "text": "#eceef4",
        "muted": "#8a91a6",
        "ink": "#d9dde8",
        "accent": "#f5c542",
        "error": "#ff6b5e",
    },
    "light": {
        "page": "#dfe3ec",
        "card": "#f7f8fb",
        "shadow": "#c6ccd9",
        "frame": "#8590a6",
        "board": "#ffffff",
        "dot": "#d5dae4",
        "line": "#e3e6ee",
        "keycap": "#e4e8f0",
        "keyedge": "#c9cfdb",
        "track": "#c3c9d6",
        "knob": "#ffffff",
        "text": "#1c2030",
        "muted": "#5f677c",
        "ink": "#1c2030",
        "accent": "#d9480f",
        "error": "#e03131",
    },
}

CONTROLS = [
    (["Click"], "Free an arrow"),
    (["H"], "Hint"),
    (["R"], "Restart level"),
    (["T"], "Theme"),
    (["Esc"], "Quit"),
]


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


def get_level_settings(level):
    """Returns the board size and the longest arrow of a level."""
    size = min(SMALLEST + level - 1, LARGEST)
    max_length = min(level + 2, 2 * size)
    return size, max_length


def trace_ray(cell, direction, size):
    """Returns the cells from the one after cell to the edge of the board, in a straight line."""
    (x, y), (dx, dy) = cell, direction
    cells = []
    x, y = x + dx, y + dy
    while 0 <= x < size and 0 <= y < size:
        cells.append((x, y))
        x, y = x + dx, y + dy
    return cells


class Arrow:
    """An arrow: its cells from the tail to the head; the head points the way of its last step."""

    def __init__(self, cells):
        self.cells = list(cells)
        (hx, hy), (nx, ny) = self.cells[-1], self.cells[-2]
        self.direction = (hx - nx, hy - ny)

    @property
    def head(self):
        return self.cells[-1]


def try_arrow(size, max_length, occupied, empty, rng):
    """Returns a random arrow on empty cells whose way out is clear, or None if the try fails."""
    head = rng.choice(empty)
    dx, dy = rng.choice(DIRECTIONS)
    ray = trace_ray(head, (dx, dy), size)
    if any(cell in occupied for cell in ray):
        return None
    neck = (head[0] - dx, head[1] - dy)
    if not (0 <= neck[0] < size and 0 <= neck[1] < size) or neck in occupied:
        return None
    # Walk back from the head to the tail, through empty cells and never across the way out.
    body = [head, neck]
    blocked = occupied | set(ray) | set(body)
    walk = (-dx, -dy)
    target = rng.randint(2, max_length)
    while len(body) < target:
        x, y = body[-1]
        turns = [(walk[1], walk[0]), (-walk[1], -walk[0])]
        rng.shuffle(turns)
        options = [walk] + turns if rng.random() < 0.55 else turns + [walk]
        for step in options:
            cell = (x + step[0], y + step[1])
            if 0 <= cell[0] < size and 0 <= cell[1] < size and cell not in blocked:
                body.append(cell)
                blocked.add(cell)
                walk = step
                break
        else:
            break
    return Arrow(reversed(body))


def generate_arrows(size, max_length, rng, choices=24, misses=None):
    """Fills a board with arrows that can all be freed, and returns them in the order placed.

    An arrow is placed only where its way out is clear of the arrows already there, so freeing
    them from the last placed to the first always works. Later arrows may lie across the way of
    earlier ones: that is the tangle. Of choices tries, the arrow kept is the one that blocks the
    most arrows still free, then the longest. Filling stops after misses tries in a row fail.
    """
    all_cells = [(x, y) for y in range(size) for x in range(size)]
    misses = misses or 4 * size * size
    occupied = set()
    arrows = []
    # The way out of every arrow that nothing blocks yet.
    open_rays = []
    missed = 0
    while missed < misses:
        empty = [cell for cell in all_cells if cell not in occupied]
        if len(empty) < 2:
            break
        best, best_score = None, None
        for _ in range(choices):
            arrow = try_arrow(size, max_length, occupied, empty, rng)
            if arrow is None:
                continue
            cells = set(arrow.cells)
            score = (sum(1 for ray in open_rays if ray & cells), len(arrow.cells))
            if best is None or score > best_score:
                best, best_score = arrow, score
        if best is None:
            missed += choices
            continue
        missed = 0
        cells = set(best.cells)
        open_rays = [ray for ray in open_rays if not ray & cells]
        open_rays.append(set(trace_ray(best.head, best.direction, size)))
        arrows.append(best)
        occupied.update(cells)
    fill_gaps(arrows, size, max_length, occupied, rng)
    return arrows


def fill_gaps(arrows, size, max_length, occupied, rng):
    """Grows the tails of arrows into the empty cells next to them, where that keeps the order.

    A tail may grow into a cell that lies on the way out of the arrow itself or of an arrow placed
    later only if it would block nothing that has to leave first, so those cells are left alone.
    """
    rays = [set(trace_ray(arrow.head, arrow.direction, size)) for arrow in arrows]
    later = [set()] * len(arrows)
    for i in range(len(arrows) - 2, -1, -1):
        later[i] = later[i + 1] | rays[i + 1]
    grew = True
    while grew:
        grew = False
        order = list(range(len(arrows)))
        rng.shuffle(order)
        for i in order:
            arrow = arrows[i]
            if len(arrow.cells) >= max_length:
                continue
            x, y = arrow.cells[0]
            steps = list(DIRECTIONS)
            rng.shuffle(steps)
            for dx, dy in steps:
                cell = (x + dx, y + dy)
                if (
                    0 <= cell[0] < size and 0 <= cell[1] < size
                    and cell not in occupied and cell not in rays[i] and cell not in later[i]
                ):
                    arrow.cells.insert(0, cell)
                    occupied.add(cell)
                    grew = True
                    break


class Game:
    """The rules: the arrows on the board, the lives left and the level."""

    def __init__(self, level=1, seed=0):
        self.seed = seed
        self.start(level)

    def start(self, level=None):
        """Starts a level, or the current one again. The same level always has the same arrows."""
        if level is not None:
            self.level = level
        self.size, max_length = get_level_settings(self.level)
        rng = random.Random(f"{self.seed}:{self.level}")
        self.arrows = dict(enumerate(generate_arrows(self.size, max_length, rng)))
        self.total = len(self.arrows)
        self.occupied = {cell: index for index, arrow in self.arrows.items() for cell in arrow.cells}
        self.lives = LIVES
        self.hints = 0

    @property
    def won(self):
        return not self.arrows

    @property
    def over(self):
        return self.lives <= 0

    def arrow_at(self, cell):
        """Returns the index of the arrow on a cell, or None."""
        return self.occupied.get(cell)

    def ray(self, index):
        """Returns the cells between the head of an arrow and the edge of the board."""
        arrow = self.arrows[index]
        return trace_ray(arrow.head, arrow.direction, self.size)

    def blocker(self, index):
        """Returns how many cells an arrow can move and the arrow in its way, or None if it is free."""
        for distance, cell in enumerate(self.ray(index)):
            other = self.occupied.get(cell)
            if other is not None:
                return distance, other
        return None

    def free_arrows(self):
        """Returns the indexes of the arrows that can leave now."""
        return [index for index in self.arrows if self.blocker(index) is None]

    def tap(self, index):
        """Frees an arrow, or costs a life if it is blocked. Returns what happened, or None."""
        if self.won or self.over or index not in self.arrows:
            return None
        arrow = self.arrows[index]
        hit = self.blocker(index)
        if hit is None:
            ray = self.ray(index)
            del self.arrows[index]
            for cell in arrow.cells:
                del self.occupied[cell]
            return SimpleNamespace(free=True, arrow=arrow, ray=ray)
        distance, other = hit
        self.lives -= 1
        ray = self.ray(index)[:distance + 1]
        return SimpleNamespace(free=False, arrow=arrow, ray=ray, distance=distance, blocker=other)

    def hint(self):
        """Returns the index of an arrow that can leave now, or None."""
        free = self.free_arrows()
        if not free or self.over:
            return None
        self.hints += 1
        return max(free)

    def next_level(self):
        if self.won:
            self.start(self.level + 1)


def point_at(path, position):
    """Returns the point a fraction of the way along a path of cells, in cell units."""
    i = max(0, min(int(math.floor(position)), len(path) - 2))
    f = position - i
    (x0, y0), (x1, y1) = path[i], path[i + 1]
    return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f


def get_path_points(path, start, end):
    """Returns the points of a path between two positions along it, corners included."""
    points = [point_at(path, start)]
    for k in range(int(math.floor(start)) + 1, int(math.ceil(end))):
        if start < k < end:
            points.append(path[k])
    points.append(point_at(path, end))
    return points


def get_heading(path, position):
    """Returns the direction of the path at a position, as the step that leads to it."""
    i = max(0, min(int(math.ceil(position)) - 1, len(path) - 2))
    (x0, y0), (x1, y1) = path[i], path[i + 1]
    return x1 - x0, y1 - y0


class App:
    """The window: draws the game and passes the clicks and keys to it."""

    def __init__(self, root, theme=None):
        self.root = root
        self.game = Game()
        self.theme = theme or get_system_theme()
        self.animations = []
        self.animation_id = None
        self.hover = None
        self.hinted = None
        # Size the window to about two thirds of the screen height, never larger than fits.
        screen_height = root.winfo_screenheight()
        dpi = root.winfo_fpixels("1i") / 96 if sys.platform == "win32" else 1.0
        largest = (screen_height - 90 * dpi) / DESIGN_HEIGHT
        self.u = max(0.6, min(largest, max(dpi, 0.7 * screen_height / DESIGN_HEIGHT)))
        self.make_layout()
        self.make_fonts()
        root.title("Arrow Untangle")
        root.resizable(False, False)
        left = (root.winfo_screenwidth() - self.width) // 2
        top = max(0, (screen_height - self.height - round(80 * dpi)) // 2)
        root.geometry(f"+{left}+{top}")
        self.canvas = tk.Canvas(
            root, width=self.width, height=self.height, highlightthickness=0, borderwidth=0
        )
        self.canvas.pack()
        self.canvas.tag_bind("switch", "<Button-1>", lambda event: self.toggle_theme())
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_move)
        root.bind("<Key>", self.on_key)
        self.apply_theme()

    def scale(self, value):
        """Returns a length of the layout at 100% size in pixels of this window."""
        return round(value * self.u)

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        s = self.scale
        pad, gap, side = s(PAD), s(GAP), s(SIDE)
        self.inset = s(INSET)
        self.board_px = s(BOARD)
        self.card_box = (
            pad + side + gap, pad,
            pad + side + gap + self.board_px + 2 * self.inset, pad + self.board_px + 2 * self.inset,
        )
        self.board_x = self.card_box[0] + self.inset
        self.board_y = self.card_box[1] + self.inset
        bottom = self.card_box[3]
        left = pad
        self.width = self.card_box[2] + pad
        self.height = bottom + pad
        self.title_xy = (left, pad)
        self.level_box = (left, pad + s(86), left + side, pad + s(246))
        self.lives_box = (left, pad + s(262), left + side, pad + s(338))
        self.keys_box = (left, pad + s(354), left + side, pad + s(566))
        self.switch_box = (left, bottom - s(54), left + side, bottom)
        self.set_cell()

    def set_cell(self):
        self.cell = self.board_px / self.game.size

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
            "heart": font(26),
            "body": font(13),
            "small": font(12),
            "key": font(11, "bold"),
            "overlay": font(26, "bold"),
        }

    def apply_theme(self):
        self.colors = THEMES[self.theme]
        self.root.configure(bg=self.colors["page"])
        self.canvas.configure(bg=self.colors["page"])
        set_title_bar(self.root, self.theme == "dark")
        self.draw_static()
        self.draw()

    def toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        self.apply_theme()

    def get_cell(self, x, y):
        """Returns the cell of the board under a point of the window, or None."""
        col = math.floor((x - self.board_x) / self.cell)
        row = math.floor((y - self.board_y) / self.cell)
        if 0 <= col < self.game.size and 0 <= row < self.game.size:
            return col, row
        return None

    def on_move(self, event):
        cell = self.get_cell(event.x, event.y)
        hover = None if cell is None else self.game.arrow_at(cell)
        if self.game.won or self.game.over:
            hover = None
        on_switch = "switch" in self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if hover is not None or on_switch else "")
        if hover != self.hover:
            self.hover = hover
            self.draw()

    def on_click(self, event):
        g = self.game
        if "switch" in self.canvas.gettags("current"):
            return
        if g.over:
            self.restart()
        elif g.won:
            if not self.animations:
                self.next_level()
        else:
            cell = self.get_cell(event.x, event.y)
            if cell is not None and g.arrow_at(cell) is not None:
                self.tap(g.arrow_at(cell))

    def on_key(self, event):
        g = self.game
        key = event.keysym.lower()
        if key == "escape":
            self.root.destroy()
        elif key == "t":
            self.toggle_theme()
        elif key == "r":
            self.restart()
        elif key in ("space", "return"):
            if g.over:
                self.restart()
            elif g.won and not self.animations:
                self.next_level()
        elif key == "h":
            self.hinted = g.hint()
            self.draw()

    def tap(self, index):
        result = self.game.tap(index)
        if result is None:
            return
        if index == self.hinted:
            self.hinted = None
        path = result.arrow.cells + result.ray
        length = len(result.arrow.cells)
        if result.free:
            # Cells past the edge, so that the whole arrow can slide out.
            hx, hy = path[-1]
            dx, dy = result.arrow.direction
            path += [(hx + dx * k, hy + dy * k) for k in range(1, length + 2)]
            # The arrow fades into the edge of the board, stopping short of its border by half a line.
            margin = (0.6 * self.inset - self.get_line_width() / 2) / self.cell
            limit = length - 1 + len(result.ray) + 0.5 + margin
            distance = limit
        else:
            limit = None
            distance = result.distance + 0.3
        self.animations.append({
            "index": index, "free": result.free, "path": path, "length": length,
            "limit": limit, "distance": distance, "start": time.perf_counter(),
            "blocker": getattr(result, "blocker", None),
        })
        self.hover = None
        self.animate()

    def restart(self):
        self.game.start()
        self.reset_board()

    def next_level(self):
        self.game.next_level()
        self.reset_board()

    def reset_board(self):
        self.animations = []
        self.hinted = None
        self.hover = None
        self.set_cell()
        self.draw_static()
        self.draw()

    def get_offset(self, animation, now):
        """Returns how far an animated arrow has moved, or None when its animation is over."""
        elapsed = now - animation["start"]
        if animation["free"]:
            offset = elapsed * OUT_SPEED
            return offset if offset < animation["distance"] else None
        # A blocked arrow goes forward to what stops it and comes back.
        travel = max(animation["distance"], 0.3)
        half = travel / BUMP_SPEED + 0.05
        if elapsed >= 2 * half:
            return None
        return travel * (1 - abs(elapsed - half) / half)

    def animate(self):
        if self.animation_id is not None:
            self.root.after_cancel(self.animation_id)
            self.animation_id = None
        now = time.perf_counter()
        self.animations = [a for a in self.animations if self.get_offset(a, now) is not None]
        self.draw(now)
        if self.animations:
            self.animation_id = self.root.after(FRAME_MS, self.animate)

    def draw_static(self):
        """Draws what changes only with the theme or the level: the board, the cards and labels."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        c.delete("all")

        # The board: a card with a dot in the middle of each cell.
        x0, y0, x1, y1 = self.card_box
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(16), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(16), fill=k["board"], outline=k["frame"], width=max(1, s(1.5)))
        radius = max(1.5, min(self.cell * 0.06, s(4)))
        for row in range(self.game.size):
            for col in range(self.game.size):
                x, y = self.to_xy(col, row)
                c.create_oval(x - radius, y - radius, x + radius, y + radius, fill=k["dot"], outline="")

        x, y = self.title_xy
        c.create_text(x, y - s(2), text="ARROW", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="UNTANGLE", fill=k["accent"], font=f["title"], anchor="nw")

        for box, label in (
            (self.level_box, "LEVEL"),
            (self.lives_box, "LIVES"),
            (self.keys_box, "CONTROLS"),
        ):
            self.draw_card(box)
            c.create_text(
                box[0] + s(16), box[1] + s(16), text=label, fill=k["muted"], font=f["label"], anchor="nw"
            )

        x0, y0, x1, y1 = self.level_box
        c.create_line(x0 + s(16), y0 + s(90), x1 - s(16), y0 + s(90), fill=k["line"], width=max(1, s(1)))
        c.create_text(x0 + s(16), y0 + s(104), text="ARROWS LEFT", fill=k["muted"], font=f["label"], anchor="nw")

        # The keys, drawn as keycaps.
        x0, y0, x1, y1 = self.keys_box
        y = y0 + s(56)
        for keys, action in CONTROLS:
            x = x0 + s(16)
            for key in keys:
                width = max(s(22), f["key"].measure(key) + s(12))
                create_round_rect(c, x, y - s(9), x + width, y + s(13), s(5), fill=k["keyedge"], outline="")
                create_round_rect(c, x, y - s(11), x + width, y + s(11), s(5), fill=k["keycap"], outline="")
                c.create_text(x + width / 2, y, text=key, fill=k["text"], font=f["key"])
            c.create_text(x0 + s(76), y, text=action, fill=k["muted"], font=f["small"], anchor="w")
            y += s(34)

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
        c.tag_bind("switch", "<Enter>", lambda event: self.canvas.configure(cursor="hand2"))
        c.tag_bind("switch", "<Leave>", lambda event: self.canvas.configure(cursor=""))

    def draw_card(self, box, tags=()):
        """Draws a card: a rounded panel with a soft shadow below it."""
        x0, y0, x1, y1 = box
        s = self.scale
        create_round_rect(self.canvas, x0, y0 + s(3), x1, y1 + s(3), s(12), fill=self.colors["shadow"], outline="", tags=tags)
        create_round_rect(self.canvas, x0, y0, x1, y1, s(12), fill=self.colors["card"], outline="", tags=tags)

    def to_xy(self, col, row):
        """Returns the point of the window at the middle of a cell, which may be fractional."""
        return self.board_x + (col + 0.5) * self.cell, self.board_y + (row + 0.5) * self.cell

    def get_arrow_size(self):
        """Returns the size of an arrowhead in pixels: a cell, but not too big on small boards."""
        return min(self.cell, self.scale(64))

    def get_line_width(self):
        return max(2, self.get_arrow_size() * 0.24)

    def draw_arrow(self, path, start, length, color, limit=None):
        """Draws an arrow that has moved start cells along path; nothing past limit is drawn."""
        end = start + length - 1
        if limit is not None and start >= limit:
            return
        head_shown = limit is None or end + 0.45 <= limit
        line_end = end - 0.1 if head_shown else min(end, limit)
        size = self.get_arrow_size()
        points = [self.to_xy(x, y) for x, y in get_path_points(path, start, max(start, line_end))]
        self.canvas.create_line(
            *[v for point in points for v in point], fill=color, width=self.get_line_width(),
            capstyle=tk.ROUND, joinstyle=tk.ROUND, tags="dynamic",
        )
        if head_shown:
            hx, hy = self.to_xy(*point_at(path, end))
            dx, dy = get_heading(path, end)
            tip = 0.42 * size
            back = 0.14 * size
            half = 0.3 * size
            self.canvas.create_polygon(
                hx + dx * tip, hy + dy * tip,
                hx - dx * back - dy * half, hy - dy * back + dx * half,
                hx - dx * back + dy * half, hy - dy * back - dx * half,
                fill=color, outline=color, width=max(1, size * 0.05), joinstyle=tk.ROUND, tags="dynamic",
            )

    def draw(self, now=None):
        """Draws what changes as the game goes on: the arrows, the numbers and the messages."""
        c, g, k, f, s = self.canvas, self.game, self.colors, self.fonts, self.scale
        c.delete("dynamic")
        now = now or time.perf_counter()
        bumping = {a["index"] for a in self.animations if not a["free"]}
        struck = {a["blocker"] for a in self.animations if not a["free"]}
        dim = g.over or (g.won and not self.animations)
        for index, arrow in g.arrows.items():
            if index in bumping:
                continue
            color = k["ink"]
            if index == self.hinted:
                color = k["accent"]
            elif index in struck:
                color = mix_color(k["ink"], k["error"], 0.6)
            elif index == self.hover:
                color = mix_color(k["ink"], k["accent"], 0.6)
            if dim:
                color = mix_color(color, k["board"], 0.75)
            self.draw_arrow(arrow.cells, 0, len(arrow.cells), color)
        for animation in self.animations:
            offset = self.get_offset(animation, now)
            if offset is None:
                continue
            color = k["ink"] if animation["free"] else k["error"]
            self.draw_arrow(animation["path"], offset, animation["length"], color, animation["limit"])

        # The numbers of the side cards.
        x0, y0, x1, y1 = self.level_box
        c.create_text(x0 + s(16), y0 + s(36), text=str(g.level), fill=k["text"], font=f["big"], anchor="nw", tags="dynamic")
        c.create_text(
            x1 - s(16), y0 + s(42), text=f"{g.size} × {g.size}", fill=k["muted"], font=f["small"],
            anchor="ne", tags="dynamic",
        )
        c.create_text(
            x0 + s(16), y0 + s(124), text=f"{len(g.arrows)} / {g.total}", fill=k["text"], font=f["value"],
            anchor="nw", tags="dynamic",
        )
        x0, y0, x1, y1 = self.lives_box
        for life in range(LIVES):
            color = k["error"] if life < g.lives else k["track"]
            c.create_text(
                x0 + s(16) + life * s(34), y0 + s(50), text="♥", fill=color, font=f["heart"],
                anchor="w", tags="dynamic",
            )

        if g.over:
            self.draw_overlay("Out of lives", f"Level {g.level}", "Click or press R to try again")
        elif g.won and not self.animations:
            self.draw_overlay(f"Level {g.level} cleared", self.get_praise(), "Click for the next level")

    def get_praise(self):
        g = self.game
        if g.lives == LIVES and g.hints == 0:
            return "Perfect"
        return f"{g.lives} {'life' if g.lives == 1 else 'lives'} left"

    def draw_overlay(self, title, line, hint):
        """Draws a card in the middle of the board, for a cleared level or the end of a game."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        cx = self.board_x + self.board_px // 2
        cy = self.board_y + self.board_px // 2
        half_w = s(150)
        half_h = s(66)
        create_round_rect(
            c, cx - half_w, cy - half_h + s(4), cx + half_w, cy + half_h + s(4), s(14),
            fill=k["shadow"], outline="", tags="dynamic",
        )
        create_round_rect(
            c, cx - half_w, cy - half_h, cx + half_w, cy + half_h, s(14),
            fill=k["card"], outline=k["frame"], width=max(1, s(1.5)), tags="dynamic",
        )
        top = cy - half_h
        c.create_text(cx, top + s(34), text=title, fill=k["text"], font=f["overlay"], tags="dynamic")
        c.create_text(cx, top + s(72), text=line, fill=k["accent"], font=f["value"], tags="dynamic")
        c.create_text(cx, cy + half_h - s(22), text=hint, fill=k["muted"], font=f["small"], tags="dynamic")


def run_smoke_test(root, app):
    """Clicks and presses keys by itself for a few seconds, then closes; returns the errors met."""
    errors = []

    def report(kind, error, trace):
        errors.append(error)
        root.destroy()

    root.report_callback_exception = report
    keys = ["h", "t", "space", "h", "r", "t"]

    def press(count=0):
        if count < 400:
            size = app.game.size
            col, row = (count * 7) % size, (count * 3) % size
            x, y = app.to_xy(col, row)
            app.on_move(SimpleNamespace(x=x, y=y))
            app.on_click(SimpleNamespace(x=x, y=y))
            if count % 37 == 0:
                app.on_key(SimpleNamespace(keysym=keys[(count // 37) % len(keys)]))
            root.after(10, press, count + 1)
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
        app = App(root)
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
