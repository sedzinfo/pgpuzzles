"""Blockfall: a falling-block puzzle game written with Python and tkinter.

Run it with `python pgblockfall.py`. It needs only the Python standard library.
With `--smoke-test` it plays by itself for a few seconds and closes, as the build workflow runs it.
"""

import ctypes
import random
import re
import subprocess
import sys
import tkinter as tk
import tkinter.font as tkfont
from types import SimpleNamespace

COLS, ROWS = 12, 22

# Each shape: the size of its square box and the cells it fills in that box.
SHAPES = {
    "I": (4, [(0, 1), (1, 1), (2, 1), (3, 1)]),
    "O": (2, [(0, 0), (1, 0), (0, 1), (1, 1)]),
    "T": (3, [(1, 0), (0, 1), (1, 1), (2, 1)]),
    "S": (3, [(1, 0), (2, 0), (0, 1), (1, 1)]),
    "Z": (3, [(0, 0), (1, 0), (1, 1), (2, 1)]),
    "J": (3, [(0, 0), (0, 1), (1, 1), (2, 1)]),
    "L": (3, [(2, 0), (0, 1), (1, 1), (2, 1)]),
}

LINE_POINTS = {1: 100, 2: 300, 3: 500, 4: 800}
KICKS = [(0, 0), (-1, 0), (1, 0), (-2, 0), (2, 0), (0, -1)]

# The layout in pixels at 100% size. The window scales it to suit the screen.
CELL = 30
PAD = 22
GAP = 20
SIDE = 180
FRAME = 4
DESIGN_HEIGHT = 2 * (PAD + FRAME) + ROWS * CELL

# Cleared rows flash and fade out in FLASH_STEPS steps of FLASH_MS milliseconds.
FLASH_STEPS = 6
FLASH_MS = 30

THEMES = {
    "dark": {
        "page": "#1b1e28",
        "card": "#252a36",
        "shadow": "#13151c",
        "frame": "#4f5870",
        "well": "#0b0d12",
        "grid": "#191c25",
        "line": "#323848",
        "keycap": "#343a49",
        "keyedge": "#1e222c",
        "track": "#3a4052",
        "knob": "#1b1e28",
        "text": "#eceef4",
        "muted": "#8a91a6",
        "accent": "#f5c542",
        "flash": "#fae2a0",
        "pieces": {
            "I": "#ff7a6b",
            "O": "#2ec4b6",
            "T": "#ffbf47",
            "S": "#a685f7",
            "Z": "#4ea8f5",
            "J": "#7bd36a",
            "L": "#f06aa8",
        },
    },
    "light": {
        "page": "#dfe3ec",
        "card": "#f7f8fb",
        "shadow": "#c6ccd9",
        "frame": "#8590a6",
        "well": "#ffffff",
        "grid": "#edf0f5",
        "line": "#e3e6ee",
        "keycap": "#e4e8f0",
        "keyedge": "#c9cfdb",
        "track": "#c3c9d6",
        "knob": "#ffffff",
        "text": "#1c2030",
        "muted": "#5f677c",
        "accent": "#d9480f",
        "flash": "#f4a37c",
        "pieces": {
            "I": "#ef5a4c",
            "O": "#14a394",
            "T": "#eea21c",
            "S": "#8760e6",
            "Z": "#2f8be0",
            "J": "#4fb341",
            "L": "#df4a8f",
        },
    },
}

CONTROLS = [
    (["←", "→"], "Move"),
    (["↑", "X"], "Turn right"),
    (["Z"], "Turn left"),
    (["↓"], "Soft drop"),
    (["Space"], "Hard drop"),
    (["C"], "Hold"),
    (["P"], "Pause"),
    (["G"], "Landing guide"),
    (["T"], "Theme"),
    (["R"], "Restart"),
    (["Esc"], "Quit"),
]
ARROWS = ("←", "→", "↑", "↓")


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
    """Returns the name of the key that was pressed, such as "p" or "left".

    Windows numbers the letter keys by their Latin letters in every keyboard layout, so P also works
    while the key types another letter, as with a Greek layout.
    """
    if sys.platform == "win32" and ord("A") <= event.keycode <= ord("Z"):
        return chr(event.keycode).lower()
    return event.keysym.lower()


class Piece:
    """A falling piece: its kind, its cells in its box and the position of the box."""

    def __init__(self, kind):
        self.kind = kind
        self.size, cells = SHAPES[kind]
        self.cells = list(cells)
        self.x = (COLS - self.size) // 2
        self.y = -1 if kind == "I" else 0

    def rotated(self, clockwise=True):
        """Returns the cells turned a quarter turn inside the box."""
        n = self.size
        if clockwise:
            return [(n - 1 - y, x) for x, y in self.cells]
        return [(y, n - 1 - x) for x, y in self.cells]


class Game:
    """The rules of the game, with no drawing, so they can be tested on their own."""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.reset()

    def reset(self):
        self.board = [[None] * COLS for _ in range(ROWS)]
        self.bag = []
        self.queue = [self.draw_kind() for _ in range(3)]
        self.score = 0
        self.lines = 0
        self.level = 1
        self.hold_kind = None
        self.can_hold = True
        self.over = False
        self.paused = False
        self.last_clear = None
        self.piece = None
        self.spawn()

    def draw_kind(self):
        """Deals shapes from a shuffled bag of all seven, so no shape is missing for long."""
        if not self.bag:
            self.bag = list(SHAPES)
            self.rng.shuffle(self.bag)
        return self.bag.pop()

    def spawn(self, kind=None):
        if kind is None:
            kind = self.queue.pop(0)
            self.queue.append(self.draw_kind())
        self.piece = Piece(kind)
        if not self.fits(self.piece.cells, self.piece.x, self.piece.y):
            self.over = True

    def fits(self, cells, px, py):
        for cx, cy in cells:
            x, y = px + cx, py + cy
            if x < 0 or x >= COLS or y >= ROWS:
                return False
            if y >= 0 and self.board[y][x] is not None:
                return False
        return True

    def move(self, dx, dy):
        p = self.piece
        if self.fits(p.cells, p.x + dx, p.y + dy):
            p.x += dx
            p.y += dy
            return True
        return False

    def rotate(self, clockwise=True):
        p = self.piece
        cells = p.rotated(clockwise)
        for dx, dy in KICKS:
            if self.fits(cells, p.x + dx, p.y + dy):
                p.cells = cells
                p.x += dx
                p.y += dy
                return True
        return False

    def soft_drop(self):
        if self.move(0, 1):
            self.score += 1
            return True
        self.lock()
        return False

    def hard_drop(self):
        rows = 0
        while self.move(0, 1):
            rows += 1
        self.score += 2 * rows
        self.lock()

    def tick(self):
        """Moves the piece down one row, or locks it when it can't go further."""
        if not self.move(0, 1):
            self.lock()

    def ghost_y(self):
        """Returns the row where the piece would land."""
        p = self.piece
        y = p.y
        while self.fits(p.cells, p.x, y + 1):
            y += 1
        return y

    def hold(self):
        if not self.can_hold:
            return
        kind = self.piece.kind
        if self.hold_kind is None:
            self.spawn()
        else:
            self.spawn(self.hold_kind)
        self.hold_kind = kind
        self.can_hold = False

    def lock(self):
        p = self.piece
        for cx, cy in p.cells:
            x, y = p.x + cx, p.y + cy
            if y < 0:
                self.over = True
                return
            self.board[y][x] = p.kind
        self.clear_lines()
        self.can_hold = True
        self.spawn()

    def clear_lines(self):
        full = [y for y, row in enumerate(self.board) if None not in row]
        if full:
            self.last_clear = (full, [row[:] for row in self.board])
            kept = [row for row in self.board if None in row]
            self.board = [[None] * COLS for _ in full] + kept
            self.score += LINE_POINTS[len(full)] * self.level
            self.lines += len(full)
            self.level = self.lines // 10 + 1
        return len(full)

    def take_last_clear(self):
        """Returns the rows cleared last and the board just before, once, so they can flash."""
        last_clear, self.last_clear = self.last_clear, None
        return last_clear

    def speed(self):
        """Returns the milliseconds between two steps down at the current level."""
        return max(80, 800 - (self.level - 1) * 70)


class App:
    """The window: draws the game and passes the keys to it."""

    def __init__(self, root, theme=None):
        self.root = root
        self.game = Game()
        self.theme = theme or get_system_theme()
        self.after_id = None
        self.flash = None
        self.flash_id = None
        self.shades = {}
        self.show_guide = False
        # Size the window to about two thirds of the screen height, never larger than fits.
        screen_left, screen_top, screen_width, screen_height = get_monitor(root)
        dpi = root.winfo_fpixels("1i") / 96 if sys.platform == "win32" else 1.0
        design_width = 2 * (PAD + SIDE + GAP + FRAME) + COLS * CELL
        largest = min(
            (screen_height - 90 * dpi) / DESIGN_HEIGHT, (screen_width - 40 * dpi) / design_width
        )
        self.u = max(0.6, min(largest, max(dpi, 0.65 * screen_height / DESIGN_HEIGHT)))
        self.make_layout()
        self.make_fonts()
        root.title("Blockfall")
        root.resizable(False, False)
        left = screen_left + max(0, (screen_width - self.width) // 2)
        top = screen_top + max(0, (screen_height - self.height - round(80 * dpi)) // 2)
        root.geometry(f"+{left}+{top}")
        self.canvas = tk.Canvas(
            root, width=self.width, height=self.height, highlightthickness=0, borderwidth=0
        )
        self.canvas.pack()
        self.canvas.tag_bind("switch", "<Button-1>", lambda event: self.toggle_theme())
        self.canvas.tag_bind("switch", "<Enter>", lambda event: self.canvas.configure(cursor="hand2"))
        self.canvas.tag_bind("switch", "<Leave>", lambda event: self.canvas.configure(cursor=""))
        root.bind("<Key>", self.on_key)
        self.apply_theme()
        self.schedule()

    def scale(self, value):
        """Returns a length of the layout at 100% size in pixels of this window."""
        return round(value * self.u)

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        s = self.scale
        pad, gap, side = s(PAD), s(GAP), s(SIDE)
        self.cell = s(CELL)
        self.frame = max(2, s(FRAME))
        self.board_x = pad + side + gap + self.frame
        self.board_y = pad + self.frame
        self.board_w = COLS * self.cell
        self.board_h = ROWS * self.cell
        bottom = self.board_y + self.board_h + self.frame
        left = pad
        right = self.board_x + self.board_w + self.frame + gap
        self.width = right + side + pad
        self.height = bottom + pad
        self.title_xy = (left, pad)
        self.hold_box = (left, pad + s(56), left + side, pad + s(200))
        self.keys_box = (left, pad + s(216), left + side, bottom)
        self.next_box = (right, pad, right + side, pad + s(300))
        self.stats_box = (right, pad + s(316), right + side, pad + s(598))
        self.switch_box = (right, bottom - s(54), right + side, bottom)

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
            "arrow": font(15, "bold"),
            "overlay": font(26, "bold"),
        }

    def apply_theme(self):
        self.colors = THEMES[self.theme]
        self.shades = {}
        self.root.configure(bg=self.colors["page"])
        self.canvas.configure(bg=self.colors["page"])
        set_title_bar(self.root, self.theme == "dark")
        self.draw_static()
        self.draw()

    def toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        self.apply_theme()

    def schedule(self):
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
        self.after_id = self.root.after(self.game.speed(), self.step)

    def step(self):
        self.after_id = None
        g = self.game
        if not g.over and not g.paused:
            g.tick()
            self.refresh()
        if not g.over:
            self.schedule()

    def on_key(self, event):
        g = self.game
        key = get_key(event)
        if key == "escape":
            self.root.destroy()
            return
        if key == "t":
            self.toggle_theme()
            return
        if key == "g":
            self.show_guide = not self.show_guide
            self.draw()
            return
        if key == "r":
            self.stop_flash()
            g.reset()
            self.draw()
            self.schedule()
            return
        if g.over:
            return
        if key == "p":
            g.paused = not g.paused
            self.draw()
            return
        if g.paused:
            return
        actions = {
            "left": lambda: g.move(-1, 0),
            "right": lambda: g.move(1, 0),
            "down": g.soft_drop,
            "up": lambda: g.rotate(True),
            "x": lambda: g.rotate(True),
            "z": lambda: g.rotate(False),
            "control_l": lambda: g.rotate(False),
            "control_r": lambda: g.rotate(False),
            "space": g.hard_drop,
            "c": g.hold,
            "shift_l": g.hold,
            "shift_r": g.hold,
        }
        action = actions.get(key)
        if action is None:
            return
        level = g.level
        action()
        self.refresh()
        if key in ("space", "c", "shift_l", "shift_r") or g.level != level:
            self.schedule()

    def refresh(self):
        """Starts the flash of the rows just cleared, if any, and redraws."""
        last_clear = self.game.take_last_clear()
        if last_clear is not None:
            rows, board = last_clear
            self.stop_flash()
            self.flash = {"rows": rows, "board": board, "step": 0}
            self.flash_id = self.root.after(FLASH_MS, self.advance_flash)
        self.draw()

    def advance_flash(self):
        self.flash["step"] += 1
        if self.flash["step"] > FLASH_STEPS:
            self.flash = None
            self.flash_id = None
        else:
            self.flash_id = self.root.after(FLASH_MS, self.advance_flash)
        self.draw()

    def stop_flash(self):
        if self.flash_id is not None:
            self.root.after_cancel(self.flash_id)
        self.flash = None
        self.flash_id = None

    def draw_static(self):
        """Draws what changes only with the theme: the well, the cards and their labels."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        c.delete("all")

        # The well stands out from the page: a shadow, a frame, and a grid inside.
        x0, y0 = self.board_x - self.frame, self.board_y - self.frame
        x1 = self.board_x + self.board_w + self.frame
        y1 = self.board_y + self.board_h + self.frame
        create_round_rect(c, x0, y0 + s(4), x1, y1 + s(4), s(10), fill=k["shadow"], outline="")
        create_round_rect(c, x0, y0, x1, y1, s(10), fill=k["frame"], outline="")
        c.create_rectangle(
            self.board_x, self.board_y, self.board_x + self.board_w, self.board_y + self.board_h,
            fill=k["well"], outline="",
        )
        for col in range(1, COLS):
            x = self.board_x + col * self.cell
            c.create_line(x, self.board_y, x, self.board_y + self.board_h, fill=k["grid"])
        for row in range(1, ROWS):
            y = self.board_y + row * self.cell
            c.create_line(self.board_x, y, self.board_x + self.board_w, y, fill=k["grid"])

        # Outside the board everything is gray, so that only the board draws the eye.
        x, y = self.title_xy
        c.create_text(x, y, text="BLOCKFALL", fill=k["text"], font=f["title"], anchor="nw")

        for box, label in (
            (self.hold_box, "HOLD"),
            (self.next_box, "NEXT"),
            (self.stats_box, "SCORE"),
            (self.keys_box, "CONTROLS"),
        ):
            self.draw_card(box)
            c.create_text(
                box[0] + s(16), box[1] + s(16), text=label, fill=k["muted"], font=f["label"], anchor="nw"
            )

        # The fixed parts of the score card.
        x0, y0, x1, y1 = self.stats_box
        inner0, inner1, middle = x0 + s(16), x1 - s(16), (x0 + x1) // 2
        for y in (y0 + s(108), y0 + s(200)):
            c.create_line(inner0, y, inner1, y, fill=k["line"], width=max(1, s(1)))
        for x, label in ((inner0, "LEVEL"), (middle + s(8), "LINES")):
            c.create_text(x, y0 + s(128), text=label, fill=k["muted"], font=f["label"], anchor="nw")
        c.create_text(inner0, y0 + s(220), text="NEXT LEVEL", fill=k["muted"], font=f["label"], anchor="nw")
        create_round_rect(c, inner0, y0 + s(246), inner1, y0 + s(254), s(4), fill=k["track"], outline="")

        # The keys, drawn as keycaps.
        x0, y0, x1, y1 = self.keys_box
        y = y0 + s(58)
        for keys, action in CONTROLS:
            x = x0 + s(16)
            for key in keys:
                font = f["arrow"] if key in ARROWS else f["key"]
                width = max(s(22), font.measure(key) + s(12))
                create_round_rect(c, x, y - s(9), x + width, y + s(13), s(5), fill=k["keyedge"], outline="")
                create_round_rect(c, x, y - s(11), x + width, y + s(11), s(5), fill=k["keycap"], outline="")
                c.create_text(x + width / 2, y, text=key, fill=k["text"], font=font)
                x += width + s(4)
            c.create_text(x0 + s(78), y, text=action, fill=k["muted"], font=f["small"], anchor="w")
            y += s(35)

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
        """Draws what changes as the game goes on: the blocks, the previews and the numbers."""
        c, g, k = self.canvas, self.game, self.colors
        c.delete("dynamic")
        dim = g.over or g.paused
        board = self.flash["board"] if self.flash else g.board
        for y, row in enumerate(board):
            for x, kind in enumerate(row):
                if kind is not None:
                    self.draw_block(
                        self.board_x + x * self.cell, self.board_y + y * self.cell, self.cell,
                        self.get_piece_color(kind, dim),
                    )
        if self.flash:
            color = mix_color(k["flash"], k["well"], self.flash["step"] / FLASH_STEPS)
            for y in self.flash["rows"]:
                top = self.board_y + y * self.cell
                c.create_rectangle(
                    self.board_x, top, self.board_x + self.board_w, top + self.cell,
                    fill=color, outline="", tags="dynamic",
                )
        if not g.over:
            p = g.piece
            color = self.get_piece_color(p.kind, dim)
            if self.show_guide and not dim and not self.flash:
                ghost = g.ghost_y()
                for cx, cy in p.cells:
                    if ghost + cy >= 0:
                        self.draw_ghost(
                            self.board_x + (p.x + cx) * self.cell, self.board_y + (ghost + cy) * self.cell, color
                        )
            for cx, cy in p.cells:
                if p.y + cy >= 0:
                    self.draw_block(
                        self.board_x + (p.x + cx) * self.cell, self.board_y + (p.y + cy) * self.cell,
                        self.cell, color,
                    )
        self.draw_side()
        if g.over:
            self.draw_overlay("Game over", f"Score {g.score:,}", "Press R to play again")
        elif g.paused:
            self.draw_overlay("Paused", None, "Press P to go on")

    def get_piece_color(self, kind, dim=False):
        color = self.colors["pieces"][kind]
        if dim:
            return mix_color(color, self.colors["well"], 0.6)
        return color

    def draw_block(self, x, y, size, color):
        """Draws one block, lit from the top left."""
        if color not in self.shades:
            self.shades[color] = (mix_color(color, "#ffffff", 0.3), mix_color(color, "#000000", 0.25))
        light, dark = self.shades[color]
        c = self.canvas
        x0, y0, x1, y1 = x + 1, y + 1, x + size - 1, y + size - 1
        b = max(2, round(size * 0.13))
        c.create_rectangle(x0, y0, x1, y1, fill=color, outline="", tags="dynamic")
        c.create_polygon(
            x0, y0, x1, y0, x1 - b, y0 + b, x0 + b, y0 + b, x0 + b, y1 - b, x0, y1,
            fill=light, outline="", tags="dynamic",
        )
        c.create_polygon(
            x1, y1, x0, y1, x0 + b, y1 - b, x1 - b, y1 - b, x1 - b, y0 + b, x1, y0,
            fill=dark, outline="", tags="dynamic",
        )

    def draw_ghost(self, x, y, color):
        """Draws one cell of the outline that shows where the piece will land."""
        k = self.colors
        width = max(1, self.scale(1.5))
        inset = 1 + width // 2
        self.canvas.create_rectangle(
            x + inset, y + inset, x + self.cell - inset, y + self.cell - inset,
            fill=mix_color(color, k["well"], 0.85), outline=mix_color(color, k["well"], 0.35),
            width=width, tags="dynamic",
        )

    def draw_preview(self, kind, center_x, center_y, size, faded=False):
        """Draws a piece in gray, centered on a point, as in the Next and Hold cards."""
        _, cells = SHAPES[kind]
        xs = [x for x, _ in cells]
        ys = [y for _, y in cells]
        left = center_x - (min(xs) + max(xs) + 1) * size // 2
        top = center_y - (min(ys) + max(ys) + 1) * size // 2
        color = self.colors["muted"]
        if faded:
            color = mix_color(color, self.colors["card"], 0.6)
        for x, y in cells:
            self.draw_block(left + x * size, top + y * size, size, color)

    def draw_side(self):
        """Draws the next pieces, the held piece and the numbers of the score card."""
        c, g, k, f, s = self.canvas, self.game, self.colors, self.fonts, self.scale
        x0, y0, x1, y1 = self.next_box
        for kind, (center, size) in zip(g.queue, ((92, 26), (178, 20), (246, 20))):
            self.draw_preview(kind, (x0 + x1) // 2, y0 + s(center), s(size))
        if g.hold_kind is not None:
            x0, y0, x1, y1 = self.hold_box
            self.draw_preview(g.hold_kind, (x0 + x1) // 2, y0 + s(84), s(26), faded=not g.can_hold)

        x0, y0, x1, y1 = self.stats_box
        inner0, inner1, middle = x0 + s(16), x1 - s(16), (x0 + x1) // 2
        score = f"{g.score:,}"
        font = f["big"] if f["big"].measure(score) <= inner1 - inner0 else f["value"]
        c.create_text(inner0, y0 + s(40), text=score, fill=k["text"], font=font, anchor="nw", tags="dynamic")
        for x, value in ((inner0, g.level), (middle + s(8), g.lines)):
            c.create_text(
                x, y0 + s(146), text=str(value), fill=k["text"], font=f["value"], anchor="nw", tags="dynamic"
            )
        progress = g.lines % 10
        c.create_text(
            inner1, y0 + s(220), text=f"{progress} / 10", fill=k["muted"], font=f["label"],
            anchor="ne", tags="dynamic",
        )
        if progress:
            end = inner0 + (inner1 - inner0) * progress // 10
            create_round_rect(
                c, inner0, y0 + s(246), end, y0 + s(254), s(4), fill=k["muted"], outline="", tags="dynamic"
            )

    def draw_overlay(self, title, line, hint):
        """Draws a card in the middle of the well, for a pause or the end of a game."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        cx = self.board_x + self.board_w // 2
        cy = self.board_y + self.board_h // 2
        half_w = min(s(115), self.board_w // 2 - s(12))
        half_h = s(66) if line else s(52)
        create_round_rect(
            c, cx - half_w, cy - half_h, cx + half_w, cy + half_h, s(14),
            fill=k["card"], outline=k["frame"], width=max(1, s(1.5)), tags="dynamic",
        )
        top = cy - half_h
        c.create_text(cx, top + s(34), text=title, fill=k["text"], font=f["overlay"], tags="dynamic")
        if line:
            c.create_text(cx, top + s(72), text=line, fill=k["accent"], font=f["value"], tags="dynamic")
        c.create_text(cx, cy + half_h - s(22), text=hint, fill=k["muted"], font=f["small"], tags="dynamic")


def run_smoke_test(root, app):
    """Presses keys by itself for a few seconds, then closes the window; returns the errors met."""
    errors = []

    def report(kind, error, trace):
        errors.append(error)
        root.destroy()

    root.report_callback_exception = report
    keys = ["Left", "Right", "Up", "x", "z", "Down", "c", "g", "t", "p", "p", "space", "r"]

    def press(count=0):
        if count < 240:
            app.on_key(SimpleNamespace(keysym=keys[count % len(keys)], keycode=0))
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
