"""Puzzles: the launcher of pgpuzzles, a window with a card for each of its games.

Click a card, or choose one with the arrow keys and press Enter, and the game opens in a window of its
own. Each game runs as a program of its own, so the launcher stays open. A game that is open already
does not open a second time, because two copies would save over each other's progress. The cards show
how far each game is that saves it in your home folder: the level and the stars, the level of a game
without a last level, or the best score.

Run it with `python -m pgpuzzles` in the top folder of the repository. `python -m pgpuzzles pgbridges`
starts one game without the launcher, which is how the launcher starts them. With `--smoke-test` it
moves over the cards, starts a game that plays by itself, waits for it to close, and closes, as the
build workflow runs it.
"""

import os
import subprocess
import sys
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

from pgpuzzles.helpers import create_star, get_key, load_progress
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
from pgpuzzles.window import GAP, PAD, Window, catch_errors, run_game

PROGRESS_FILE = Path.home() / ".pgpuzzles.json"

# The name of a game is its folder; the title is the title of its window.
Game = namedtuple("Game", "name title line module")

# How far a game is: its level, the stars of all its levels and its best score. None is what it doesn't keep.
Place = namedtuple("Place", "level stars best")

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
GRID_WIDTH = COLUMNS * CARD_WIDTH + (COLUMNS - 1) * CARD_GAP
GRID_HEIGHT = ROWS * CARD_HEIGHT + (ROWS - 1) * CARD_GAP
DESIGN_HEIGHT = 2 * PAD + GRID_HEIGHT

# How often the launcher looks whether the games it started are still open, in milliseconds.
CHECK_MS = 1000

TIPS = {
    "choose": "Click a game to play it, or choose one with the arrow keys and press Enter.",
    "start": "{} is starting. It opens in a window of its own.",
    "open": "{} is open already.",
    "failed": "{} could not start: {}",
}

# The rows of the Controls card. window.py adds the rows of T and Esc after them.
CONTROLS = [
    (["Click"], "Play"),
    (["←", "↑", "↓", "→"], "Choose"),
    (["Enter"], "Play"),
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


COUNT_LIMIT = 10**9


def is_count(value):
    """Tells whether a value is a whole number from 1 to 999,999,999 (a True or a False is not one).

    A bigger number can only come from a file that was edited: its text would not fit on a card.
    """
    return type(value) is int and 0 < value < COUNT_LIMIT


def get_progress(game, levels):
    """Returns how far a game is, as the game saved it, or None.

    The answer is a Place: the level, the stars and the best score, and None for what the game does
    not keep. levels is how many levels the game has, or 0 if it has no fixed number: then any level
    above 0 is fine, and there are no stars. A game that keeps no progress, a game that has not been
    played yet, and a file that can't be read, give None.
    """
    path = getattr(game.module, "PROGRESS_FILE", None)
    if path is None:
        return None
    progress = load_progress(path)
    level = progress.get("level")
    if not (level in range(1, levels + 1) if levels else is_count(level)):
        level = None
    stars = None
    if level is not None and levels:
        # Only the stars of levels the game has count: a file can hold others.
        found = progress.get("stars", {}).items()
        stars = sum(count for key, count in found if int(key) in range(1, levels + 1))
    best = progress.get("best")
    if not is_count(best):
        best = None
    if level is None and best is None:
        return None
    return Place(level, stars, best)


class App(Window):
    """The window: draws a card for each game and starts the game that is chosen."""

    TITLE = "Puzzles"
    SIDE = 230
    FONTS = {"name": (20, "bold")}

    def __init__(self, root, progress_file=None):
        super().__init__(root, progress_file)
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
        self.open_window(2 * PAD + self.SIDE + GAP + GRID_WIDTH, DESIGN_HEIGHT)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_move)
        root.bind("<Key>", self.on_key)
        # Back from a game, the cards show how far it got.
        root.bind("<FocusIn>", self.on_focus)
        self.apply_theme()

    def make_layout(self):
        """Works out the size of the window and where each part goes."""
        s = self.scale
        left, pad = s(PAD), s(PAD)
        right = left + s(self.SIDE)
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

    def read_progress(self):
        """Reads again how far each game is, as the games saved it."""
        self.places = {game.name: get_progress(game, self.levels.get(game.name, 0)) for game in GAMES}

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
        if self.handle_key(key):
            return
        if key in ("return", "space"):
            if self.selected is not None:
                self.start_game(GAMES[self.selected])
        elif key in ("left", "right", "up", "down"):
            step = {"left": -1, "right": 1, "up": -COLUMNS, "down": COLUMNS}[key]
            if self.selected is None:
                self.selected = 0
            elif 0 <= self.selected + step < len(GAMES):
                self.selected += step
            self.draw()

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
        self.draw_controls(CONTROLS, 52, 28, 124)
        self.draw_theme_switch()

    def draw_place(self, game, place, x, top, middle):
        """Draws how far a game is, at the right end of its card: the level, then the stars or the best score.

        A game without a score has the level on the first line and the stars on the second. A game without
        a level has its best score on the first line.
        """
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        lines = []
        if place.level is not None:
            of = f" of {self.levels[game.name]}" if game.name in self.levels else ""
            lines.append(f"Level {place.level}{of}")
        if place.best is not None:
            lines.append(f"Best {place.best:,}")
        for y, text in zip((top, middle), lines):
            c.create_text(x, y, text=text, fill=k["muted"], font=f["small"], anchor="e", tags="cards")
        if place.stars is not None:
            count = c.create_text(
                x, middle, text=str(place.stars), fill=k["text"], font=f["small"], anchor="e", tags="cards"
            )
            create_star(c, c.bbox(count)[0] - s(11), middle, s(7), k["accent"], tags="cards")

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
                self.draw_place(game, place, x1 - s(18), top, middle)
        x, y = self.message_xy
        c.create_text(
            x, y, text=self.message, fill=k["muted"], font=f["small"], anchor="nw", width=s(self.SIDE - 8), tags="cards"
        )


def run_smoke_test(root, app):
    """Moves over the cards, changes the theme, then starts a game that plays by itself and waits for it.

    Returns the errors met, which the launcher's exit code reports.
    """
    def give_up():
        for process in app.running.values():
            process.kill()
        errors.append(TimeoutError("the game that the launcher started did not close"))
        root.destroy()

    errors = catch_errors(root, give_up, 120000)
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

    root.after(500, press)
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
    run_game(App, run_smoke_test, PROGRESS_FILE)


if __name__ == "__main__":
    main()
