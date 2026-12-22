"""Puzzles: the launcher of pgpuzzles, a window with a card for each of its games.

Click a card, or choose one with the arrow keys and press Enter, and the game opens in a window of its
own. Each game runs as a program of its own, so the launcher stays open. A game that is open already
does not open a second time, because two copies would save over each other's progress. The cards show
the level and the stars of each game that saves them in your home folder.

Run it with `python -m pgpuzzles` in the top folder of the repository. `python -m pgpuzzles pgbridges`
starts one game without the launcher, which is how the launcher starts them. With `--smoke-test` it
moves over the cards, starts a game that plays by itself, waits for it to close, and closes, as the
build workflow runs it.
"""

import json
import os
import subprocess
import sys
import tkinter as tk
import tkinter.font as tkfont
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.helpers import (
    create_round_rect, create_star, enable_dpi_awareness, get_key, get_monitor, get_system_theme,
    load_progress, pick_font_family, set_title_bar,
)
from pgpuzzles.pgarrowuntangle import pgarrowuntangle
from pgpuzzles.pgblockfall import pgblockfall
from pgpuzzles.pgbridges import pgbridges
from pgpuzzles.pglaser import pglaser
from pgpuzzles.pgliquidsort import pgliquidsort
from pgpuzzles.pgminefield import pgminefield
from pgpuzzles.pgnonogram import pgnonogram
from pgpuzzles.pgpipeconnect import pgpipeconnect
from pgpuzzles.pgslideout import pgslideout
from pgpuzzles.pgslidetiles import pgslidetiles

PROGRESS_FILE = Path.home() / ".pgpuzzles.json"

# The name of a game is its folder; the title is the title of its window.
Game = namedtuple("Game", "name title line module")

GAMES = [
    Game("pgarrowuntangle", "Arrow Untangle", "Slide every arrow off the board.", pgarrowuntangle),
    Game("pgblockfall", "Blockfall", "Fill whole rows with falling shapes.", pgblockfall),
    Game("pgbridges", "Bridges", "Join the islands with bridges.", pgbridges),
    Game("pglaser", "Laser", "Turn the mirrors to light every target.", pglaser),
    Game("pgliquidsort", "Liquid Sort", "Pour until every tube holds one color.", pgliquidsort),
    Game("pgminefield", "Minefield", "Open every cell without a mine.", pgminefield),
    Game("pgnonogram", "Nonogram", "Fill the cells to find the picture.", pgnonogram),
    Game("pgpipeconnect", "Pipe Connect", "Join the dots of each color with pipes.", pgpipeconnect),
    Game("pgslideout", "Slide Out", "Slide the blocks to let the key block out.", pgslideout),
    Game("pgslidetiles", "Slide Tiles", "Put the numbered tiles in order.", pgslidetiles),
]

# The layout in pixels at 100% size. The window scales it to suit the screen. The cards of the games
# lie in COLUMNS columns, row by row, beside the side panel.
COLUMNS = 2
ROWS = -(-len(GAMES) // COLUMNS)
CARD_WIDTH = 440
CARD_HEIGHT = 96
CARD_GAP = 14
PAD = 22
GAP = 20
SIDE = 230
GRID_WIDTH = COLUMNS * CARD_WIDTH + (COLUMNS - 1) * CARD_GAP
GRID_HEIGHT = ROWS * CARD_HEIGHT + (ROWS - 1) * CARD_GAP
DESIGN_HEIGHT = 2 * PAD + GRID_HEIGHT

# How often the launcher looks whether the games it started are still open, in milliseconds.
CHECK_MS = 1000

# The colors of most of the games, so that the launcher looks like them.
THEMES = {
    "dark": {
        "page": "#1b1e28",
        "card": "#252a36",
        "shadow": "#13151c",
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
        "line": "#e3e6ee",
        "keycap": "#e4e8f0",
        "keyedge": "#c9cfdb",
        "track": "#c3c9d6",
        "knob": "#ffffff",
        "text": "#1c2030",
        "muted": "#5f677c",
        "accent": "#d9480f",
    },
}

TIPS = {
    "choose": "Click a game to play it, or choose one with the arrow keys and press Enter.",
    "start": "{} is starting. It opens in a window of its own.",
    "open": "{} is open already.",
    "failed": "{} could not start: {}",
}

CONTROLS = [
    (["Click"], "Play"),
    (["←", "↑", "↓", "→"], "Choose"),
    (["Enter"], "Play"),
    (["T"], "Theme"),
    (["Esc"], "Quit"),
]


def find_game(name):
    """Returns the game with this name, or None."""
    return next((game for game in GAMES if game.name == name), None)


def get_command(name, smoke_test=False):
    """Returns the command that starts a game as a program of its own: this program, with the game's name."""
    if getattr(sys, "frozen", False):
        command = [sys.executable, name]
    else:
        command = [sys.executable, "-m", "pgpuzzles", name]
    return command + (["--smoke-test"] if smoke_test else [])


def get_environment():
    """Returns the environment for a game that the launcher starts.

    The executable unpacks itself into a folder of its own each time it starts. A copy that it starts
    would use the launcher's folder, which goes when the launcher closes, so it is told to unpack its own.
    """
    environment = dict(os.environ)
    if getattr(sys, "frozen", False):
        environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return environment


def get_folder():
    """Returns the folder a game that the launcher starts runs in: the one that holds pgpuzzles.

    The executable has its own folder: the game keeps the launcher's, as the launcher's own folder goes
    when it closes, and Windows can't remove a folder that a program runs in.
    """
    if getattr(sys, "frozen", False):
        return None
    return Path(__file__).resolve().parent.parent


def get_progress(game, levels):
    """Returns the level a game is at and the stars it has, as the game saved them, or None.

    levels is how many levels the game has. Games that keep no progress, and games that have not been
    played yet, give None.
    """
    path = getattr(game.module, "PROGRESS_FILE", None)
    if path is None:
        return None
    progress = load_progress(path)
    level = progress.get("level")
    if level not in range(1, levels + 1):
        return None
    return level, sum(progress.get("stars", {}).values())


class App:
    """The window: draws a card for each game and starts the game that is chosen."""

    def __init__(self, root, progress_file=None):
        self.root = root
        self.progress_file = progress_file
        self.progress = load_progress(progress_file) if progress_file else {}
        theme = self.progress.get("theme")
        self.theme = theme if theme in THEMES else get_system_theme()
        self.smoke_test = False
        # The games this launcher started, by name, and how those that closed ended.
        self.running = {}
        self.exit_codes = {}
        self.check_id = None
        self.selected = None
        self.message = TIPS["choose"]
        self.levels = {
            game.name: len(game.module.read_levels()) for game in GAMES if hasattr(game.module, "read_levels")
        }
        self.read_progress()
        # Size the window to about two thirds of the screen height, never larger than fits.
        screen_left, screen_top, screen_width, screen_height = get_monitor(root)
        dpi = root.winfo_fpixels("1i") / 96 if sys.platform == "win32" else 1.0
        design_width = 2 * PAD + SIDE + GAP + GRID_WIDTH
        largest = min(
            (screen_height - 90 * dpi) / DESIGN_HEIGHT, (screen_width - 40 * dpi) / design_width
        )
        self.u = max(0.6, min(largest, max(dpi, 0.7 * screen_height / DESIGN_HEIGHT)))
        self.make_layout()
        self.make_fonts()
        root.title("Puzzles")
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
        # Back from a game, the cards show how far it got.
        root.bind("<FocusIn>", self.on_focus)
        self.apply_theme()

    def scale(self, value):
        """Returns a length of the layout at 100% size in pixels of this window."""
        return round(value * self.u)

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        s = self.scale
        left, pad = s(PAD), s(PAD)
        right = left + s(SIDE)
        grid_left = right + s(GAP)
        self.card_boxes = []
        for index in range(len(GAMES)):
            row, column = divmod(index, COLUMNS)
            x0 = grid_left + s(column * (CARD_WIDTH + CARD_GAP))
            y0 = pad + s(row * (CARD_HEIGHT + CARD_GAP))
            self.card_boxes.append((x0, y0, x0 + s(CARD_WIDTH), y0 + s(CARD_HEIGHT)))
        bottom = pad + s(GRID_HEIGHT)
        self.width = grid_left + s(GRID_WIDTH) + pad
        self.height = bottom + pad
        self.title_xy = (left, pad)
        self.keys_box = (left, pad + s(86), right, pad + s(276))
        self.message_xy = (left + s(4), pad + s(296))
        self.switch_box = (left, bottom - s(54), right, bottom)

    def make_fonts(self):
        family = pick_font_family(self.root)

        def font(size, weight="normal"):
            # A negative size is in pixels, so text scales with the rest of the window.
            return tkfont.Font(root=self.root, family=family, size=-self.scale(size), weight=weight)

        self.fonts = {
            "title": font(26, "bold"),
            "label": font(11, "bold"),
            "name": font(20, "bold"),
            "body": font(13),
            "small": font(12),
            "key": font(11, "bold"),
        }

    def read_progress(self):
        """Reads again how far each game is, as the games saved it."""
        self.places = {game.name: get_progress(game, self.levels.get(game.name, 0)) for game in GAMES}

    def remember(self, **values):
        """Keeps values for the next time the launcher starts."""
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

    def get_card(self, x, y):
        """Returns the number of the card at a point of the window, or None."""
        for index, (x0, y0, x1, y1) in enumerate(self.card_boxes):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return index
        return None

    def is_open(self, game):
        """Tells whether a game that this launcher started is still open."""
        process = self.running.get(game.name)
        return process is not None and process.poll() is None

    def start_game(self, game):
        """Starts a game in a window of its own, unless it is open already."""
        if self.is_open(game):
            self.message = TIPS["open"].format(game.title)
        else:
            try:
                self.running[game.name] = subprocess.Popen(
                    get_command(game.name, self.smoke_test), cwd=get_folder(), env=get_environment()
                )
                self.exit_codes.pop(game.name, None)
                self.message = TIPS["start"].format(game.title)
            except OSError as error:
                self.message = TIPS["failed"].format(game.title, error)
            self.schedule_check()
        self.draw()

    def schedule_check(self):
        if self.check_id is None and self.running:
            self.check_id = self.root.after(CHECK_MS, self.check_games)

    def check_games(self):
        """Forgets the games that closed, and shows how far they got."""
        self.check_id = None
        closed = [name for name, process in self.running.items() if process.poll() is not None]
        for name in closed:
            self.exit_codes[name] = self.running.pop(name).returncode
        if closed:
            self.read_progress()
            self.draw()
        self.schedule_check()

    def on_focus(self, event):
        if event.widget is self.root:
            self.read_progress()
            self.draw()

    def on_move(self, event):
        index = self.get_card(event.x, event.y)
        on_switch = "switch" in self.canvas.gettags("current")
        self.canvas.configure(cursor="hand2" if index is not None or on_switch else "")
        if index is not None and index != self.selected:
            self.selected = index
            self.draw()

    def on_click(self, event):
        if "switch" in self.canvas.gettags("current"):
            self.toggle_theme()
            return
        index = self.get_card(event.x, event.y)
        if index is not None:
            self.selected = index
            self.start_game(GAMES[index])

    def on_key(self, event):
        key = get_key(event)
        if key == "escape":
            self.root.destroy()
        elif key == "t":
            self.toggle_theme()
        elif key in ("return", "space", "kp_enter"):
            if self.selected is not None:
                self.start_game(GAMES[self.selected])
        elif key in ("left", "right", "up", "down"):
            step = {"left": -1, "right": 1, "up": -COLUMNS, "down": COLUMNS}[key]
            if self.selected is None:
                self.selected = 0
            elif 0 <= self.selected + step < len(GAMES):
                self.selected += step
            self.draw()

    def draw_card(self, box, tags=(), outline=""):
        """Draws a card: a rounded panel with a soft shadow below it."""
        x0, y0, x1, y1 = box
        s = self.scale
        create_round_rect(self.canvas, x0, y0 + s(3), x1, y1 + s(3), s(12), fill=self.colors["shadow"], outline="", tags=tags)
        create_round_rect(
            self.canvas, x0, y0, x1, y1, s(12), fill=self.colors["card"], outline=outline,
            width=max(1, s(2)) if outline else 1, tags=tags,
        )

    def draw_static(self):
        """Draws what changes only with the theme: the title, the controls and the theme switch."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        c.delete("all")
        x, y = self.title_xy
        c.create_text(x, y - s(2), text="PG", fill=k["text"], font=f["title"], anchor="nw")
        c.create_text(x, y + s(32), text="PUZZLES", fill=k["accent"], font=f["title"], anchor="nw")

        x0, y0, x1, y1 = self.keys_box
        self.draw_card(self.keys_box)
        c.create_text(x0 + s(16), y0 + s(16), text="CONTROLS", fill=k["muted"], font=f["label"], anchor="nw")
        # The keys, drawn as keycaps.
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

    def draw(self):
        """Draws what changes as you choose and play: the cards of the games and the message."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        c.delete("cards")
        for index, (game, box) in enumerate(zip(GAMES, self.card_boxes)):
            x0, y0, x1, y1 = box
            chosen = index == self.selected
            self.draw_card(box, tags="cards", outline=k["accent"] if chosen else "")
            # The title and the level on the first line; what you do and the stars on the second.
            top, middle = y0 + s(32), y0 + s(66)
            name = c.create_text(x0 + s(18), top, text=game.title, fill=k["text"], font=f["name"], anchor="w", tags="cards")
            if self.is_open(game):
                c.create_text(
                    c.bbox(name)[2] + s(12), top, text="OPEN", fill=k["accent"], font=f["label"], anchor="w", tags="cards"
                )
            c.create_text(x0 + s(18), middle, text=game.line, fill=k["muted"], font=f["body"], anchor="w", tags="cards")
            place = self.places.get(game.name)
            if place is not None:
                level, stars = place
                c.create_text(
                    x1 - s(18), top, text=f"Level {level} of {self.levels[game.name]}",
                    fill=k["muted"], font=f["small"], anchor="e", tags="cards",
                )
                count = c.create_text(x1 - s(18), middle, text=str(stars), fill=k["text"], font=f["small"], anchor="e", tags="cards")
                create_star(c, c.bbox(count)[0] - s(11), middle, s(7), k["accent"], tags="cards")
        x, y = self.message_xy
        c.create_text(
            x, y, text=self.message, fill=k["muted"], font=f["small"], anchor="nw", width=s(SIDE - 8), tags="cards"
        )


def run_smoke_test(root, app):
    """Moves over the cards, changes the theme, then starts a game that plays by itself and waits for it.

    Returns the errors met, which the launcher's exit code reports.
    """
    errors = []

    def report(kind, error, trace):
        errors.append(error)
        root.destroy()

    root.report_callback_exception = report
    app.smoke_test = True
    keys = ["right", "down", "down", "left", "t", "up", "t", "down"]

    def press(count=0):
        if count < len(keys):
            x0, y0, x1, y1 = app.card_boxes[count * 3 % len(GAMES)]
            app.on_move(SimpleNamespace(x=(x0 + x1) / 2, y=(y0 + y1) / 2))
            app.on_key(SimpleNamespace(keysym=keys[count], keycode=0))
            root.after(100, press, count + 1)
        else:
            app.on_key(SimpleNamespace(keysym="Return", keycode=0))
            root.after(500, wait, GAMES[app.selected])

    def wait(game):
        if app.is_open(game):
            root.after(500, wait, game)
            return
        process = app.running.get(game.name)
        code = process.returncode if process is not None else app.exit_codes.get(game.name)
        if code != 0:
            errors.append(RuntimeError(f"{game.name} did not start, or ended with exit code {code}"))
        root.destroy()

    def give_up():
        for process in app.running.values():
            process.kill()
        errors.append(TimeoutError("the game that the launcher started did not close"))
        root.destroy()

    root.after(500, press)
    root.after(120000, give_up)
    return errors


def main():
    """Starts the launcher, or with the name of a game, that game alone."""
    names = [argument for argument in sys.argv[1:] if not argument.startswith("-")]
    if names:
        game = find_game(names[0])
        if game is None:
            sys.exit(f"There is no game called {names[0]}. The games: {', '.join(game.name for game in GAMES)}")
        game.module.main()
        return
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
