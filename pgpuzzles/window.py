"""The window code that the games of pgpuzzles and the launcher share.

A game's App is a subclass of Window (a window with a theme and no levels) or of GameWindow (a window
with levels, stars and saved progress). A game sets a few class constants, such as THEMES and TITLE, and
keeps an __init__ that calls the methods here in order: it builds the window with open_window(), binds
its mouse and keys, and draws. A fix in this file reaches every game.

It needs only the Python standard library and pgpuzzles/helpers.py.
"""

import json
import sys
import tkinter as tk
import tkinter.font as tkfont

from pgpuzzles.helpers import (
    create_round_rect, create_star, enable_dpi_awareness, get_monitor, get_system_theme, load_progress,
    pick_font_family, set_text_scaling, set_title_bar,
)

# The layout in pixels at 100% size that all the games share: the space around the window, between
# the side column and the board, and around the board inside its card.
PAD = 22
GAP = 20
INSET = 18

# The colors that the games and the launcher have in common: "frame" is the line around the board and
# "board" the color under it. A game spreads them into its own colors, as in
# {**BASE_THEMES["dark"], "dot": "#2c3140"}, and writes only the colors that are its own, or that
# differ here, such as the sea that is the board of Bridges.
BASE_THEMES = {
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
        "frame": "#4f5870",
        "board": "#0f1118",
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
        "frame": "#8590a6",
        "board": "#ffffff",
    },
}

# The fonts of every window, as (size, weight) at 100% size. A game adds its own in FONTS.
BASE_FONTS = {
    "title": (26, "bold"),
    "label": (11, "bold"),
    "big": (30, "bold"),
    "value": (22, "bold"),
    "body": (13, "normal"),
    "small": (12, "normal"),
    "key": (11, "bold"),
    "overlay": (26, "bold"),
}

# The question of the E key, under the board. Each game lists it in its TIPS as "erase", with the other
# messages that it shows there.
ERASE_TIP = "Press E again to erase all your progress and start again from level 1."

# Keys that only change how the next key is read: a Shift before E does not take the question back.
MODIFIER_KEYS = ("shift", "control", "alt", "caps")


class Window:
    """A window with a canvas, a theme that the player can switch, and a file for what it remembers."""

    # What a game sets: its colors, the title of its window, how much of the screen height the
    # window takes, and the width of the side column. Colors and fonts of its own go in THEMES and FONTS.
    THEMES = BASE_THEMES
    TITLE = ""
    SCREEN_SHARE = 0.7
    SIDE = 200
    FONTS = {}

    # The rows of the Controls card that every window has, for the keys that handle_key() reads. They
    # follow the rows of the game.
    SHARED_CONTROLS = [(["T"], "Theme"), (["Esc"], "Quit")]

    # Where the cards of the side column end, at 100% size: the level card at LEVEL_BOTTOM, and the keys
    # card from KEYS_TOP to KEYS_BOTTOM. They are measured from the top of the window.
    LEVEL_BOTTOM = 246
    KEYS_TOP = 262
    KEYS_BOTTOM = 566

    def __init__(self, root, progress_file=None, theme=None):
        """Reads what was remembered. The theme is the remembered one, else theme, else the system's."""
        self.root = root
        self.progress_file = progress_file
        self.progress = load_progress(progress_file) if progress_file else {}
        remembered = self.progress.get("theme")
        # A theme in the file that is not a name, such as a list, is left out as an unknown name is.
        if isinstance(remembered, str) and remembered in self.THEMES:
            self.theme = remembered
        elif theme in self.THEMES:
            self.theme = theme
        else:
            self.theme = get_system_theme()

    def open_window(self, design_width, design_height):
        """Sizes the window to the screen and makes the canvas.

        The design size is the one of the layout at 100% size. The window takes about SCREEN_SHARE of the
        screen height, never more than fits. It calls make_layout() and make_fonts() on the way, which a
        game defines, so that they can use self.u and self.family. self.canvas exists afterwards.
        """
        root = self.root
        screen_left, screen_top, screen_width, screen_height = get_monitor(root)
        dpi = root.winfo_fpixels("1i") / 96 if sys.platform == "win32" else 1.0
        largest = min(
            (screen_height - 90 * dpi) / design_height, (screen_width - 40 * dpi) / design_width
        )
        self.u = max(0.6, min(largest, max(dpi, self.SCREEN_SHARE * screen_height / design_height)))
        self.family = pick_font_family(root)
        set_text_scaling(root, self.family)
        self.make_layout()
        self.make_fonts()
        root.title(self.TITLE)
        root.resizable(False, False)
        left = screen_left + max(0, (screen_width - self.width) // 2)
        top = screen_top + max(0, (screen_height - self.height - round(80 * dpi)) // 2)
        root.geometry(f"+{left}+{top}")
        self.canvas = tk.Canvas(
            root, width=self.width, height=self.height, highlightthickness=0, borderwidth=0
        )
        self.canvas.pack()
        self.canvas.bind("<Destroy>", lambda event: self.cancel_timers())

    def cancel_timers(self):
        """Cancels everything planned with after(), such as the next frame of an animation.

        It runs when the window closes. Tk keeps the timers of a closed window, and prints "invalid command
        name" when their time comes, if the process still runs then, as it does in the tests. It cancels
        every timer of its Tk: each game, and the launcher, has a process of its own with one window.
        """
        tk_app = self.root.tk
        for timer in tk_app.splitlist(tk_app.call("after", "info")):
            # Not after_cancel(): it also deletes the function, and the window that made it can't close then.
            tk_app.call("after", "cancel", timer)

    def get_design_size(self, board_width, board_height):
        """Returns the design width and height of a window with the side column left of the board card."""
        return (
            2 * PAD + self.SIDE + GAP + board_width + 2 * INSET,
            2 * PAD + board_height + 2 * INSET,
        )

    def make_layout(self):
        """Works out the size of the window and where each part goes. A game defines it."""
        raise NotImplementedError

    def make_side_layout(self, board_width, board_height):
        """Sets the boxes of a window with the side column on the left and the board card on the right.

        It sets card_box, width, height, title_xy, level_box, keys_box and switch_box, from the size of
        the board at 100% size and the class constants SIDE, LEVEL_BOTTOM, KEYS_TOP and KEYS_BOTTOM.
        """
        s = self.scale
        left, pad = s(PAD), s(PAD)
        right = left + s(self.SIDE)
        board_left = right + s(GAP)
        self.card_box = (
            board_left, pad, board_left + s(board_width + 2 * INSET), pad + s(board_height + 2 * INSET)
        )
        bottom = self.card_box[3]
        self.width = self.card_box[2] + pad
        self.height = bottom + pad
        self.title_xy = (left, pad)
        self.level_box = (left, pad + s(86), right, pad + s(self.LEVEL_BOTTOM))
        self.keys_box = (left, pad + s(self.KEYS_TOP), right, pad + s(self.KEYS_BOTTOM))
        self.switch_box = (left, bottom - s(54), right, bottom)

    def scale(self, value):
        """Returns a length of the layout at 100% size in pixels of this window."""
        return round(value * self.u)

    def make_font(self, size, weight="normal"):
        """Returns a font of the family of the window, with a size at 100% size."""
        # A negative size is in pixels, so text scales with the rest of the window.
        return tkfont.Font(root=self.root, family=self.family, size=-self.scale(size), weight=weight)

    def make_fonts(self):
        """Makes self.fonts: BASE_FONTS and the FONTS of the game."""
        self.fonts = {name: self.make_font(*spec) for name, spec in {**BASE_FONTS, **self.FONTS}.items()}

    def remember(self, **values):
        """Keeps values for the next time the game starts. A file that can't be written is no error."""
        self.progress.update(values)
        if self.progress_file is not None:
            try:
                self.progress_file.write_text(json.dumps(self.progress), encoding="utf-8")
            except OSError:
                pass

    def apply_theme(self):
        """Takes the colors of the theme, and draws everything again."""
        self.colors = self.THEMES[self.theme]
        self.root.configure(bg=self.colors["page"])
        self.canvas.configure(bg=self.colors["page"])
        set_title_bar(self.root, self.theme == "dark")
        self.draw_static()
        self.draw()

    def toggle_theme(self):
        """Switches between the dark and the light theme, and remembers the choice."""
        self.theme = "light" if self.theme == "dark" else "dark"
        self.remember(theme=self.theme)
        self.apply_theme()

    def handle_key(self, key):
        """Does what the keys of every window do. Returns whether it used the key."""
        if key == "escape":
            self.root.destroy()
        elif key == "t":
            self.toggle_theme()
        else:
            return False
        return True

    def draw_card(self, box, tags=(), outline=""):
        """Draws a card: a rounded panel with a soft shadow below it, and a border if outline is a color."""
        x0, y0, x1, y1 = box
        s = self.scale
        create_round_rect(
            self.canvas, x0, y0 + s(3), x1, y1 + s(3), s(12), fill=self.colors["shadow"], outline="", tags=tags
        )
        border = {"width": max(1, s(2))} if outline else {}
        create_round_rect(
            self.canvas, x0, y0, x1, y1, s(12), fill=self.colors["card"], outline=outline, tags=tags, **border
        )

    def draw_theme_switch(self):
        """Draws the Dark mode switch in switch_box. The whole card has the tag "switch"."""
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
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

    def get_key_font(self, key):
        """Returns the font for the name of a key in the Controls card. A game can choose another."""
        return self.fonts["key"]

    def draw_controls(self, rows, top, step, label_x):
        """Draws the keys of each row of rows as keycaps in keys_box, with the action after them.

        rows is the CONTROLS of the game: a list of (keys, action). The rows of SHARED_CONTROLS follow
        them. top is where the first row lies below the top of the card, step the distance between rows
        and label_x where the actions start, all in pixels at 100% size.
        """
        c, k, f, s = self.canvas, self.colors, self.fonts, self.scale
        x0, y0, x1, y1 = self.keys_box
        y = y0 + s(top)
        for keys, action in [*rows, *self.SHARED_CONTROLS]:
            x = x0 + s(16)
            for key in keys:
                font = self.get_key_font(key)
                width = max(s(22), font.measure(key) + s(12))
                create_round_rect(c, x, y - s(9), x + width, y + s(13), s(5), fill=k["keyedge"], outline="")
                create_round_rect(c, x, y - s(11), x + width, y + s(11), s(5), fill=k["keycap"], outline="")
                c.create_text(x + width / 2, y, text=key, fill=k["text"], font=font)
                x += width + s(4)
            c.create_text(x0 + s(label_x), y, text=action, fill=k["muted"], font=f["small"], anchor="w")
            y += s(step)


class GameWindow(Window):
    """A window of a game with levels: the level and the board of each level, and the best stars, are saved.

    progress["level"] is the level the player is at, progress["stars"] the best stars by level, and
    progress["boards"] how far each unfinished level has come, by level. The launcher reads only "level"
    and "stars". The game calls save_board() after every change of the board, and open_level() to move.
    The game of a GameWindow needs start(level), levels, level, won and stars. It also has get_board() and
    resume() to save and go on from a board, but a game without them saves only the level.
    """

    # The rows of the Controls card that every game with levels has. E erases the progress.
    SHARED_CONTROLS = [(["T"], "Theme"), (["E"], "Erase progress"), (["Esc"], "Quit")]

    def __init__(self, root, game, progress_file=None, theme=None):
        """Reads what was remembered, and goes on with the level the player was at, and its board."""
        super().__init__(root, progress_file, theme)
        self.game = game
        level = self.progress.get("level")
        # An old file has one board, of its level: it is read as the board of that level, once.
        old_board = self.progress.pop("board", None)
        if level in range(1, len(game.levels) + 1):
            if old_board is not None:
                boards = self.get_boards()
                boards.setdefault(str(level), old_board)
                self.progress["boards"] = boards
            game.start(level)
            self.resume_board()

    def get_boards(self):
        """Returns the saved boards by level, as a dictionary that can be changed. A damaged one is empty."""
        boards = self.progress.get("boards")
        return boards if isinstance(boards, dict) else {}

    def resume_board(self):
        """Goes on with the saved board of the level of the game, if the game can and the board fits."""
        board = self.get_boards().get(str(self.game.level))
        resume = getattr(self.game, "resume", None)
        if board is not None and resume is not None and resume(board) and self.game.won:
            # A board that was cleared is not worth going back to: the level starts again.
            self.game.start()

    def save_board(self):
        """Keeps the level and how far it has come, to go on from there the next time.

        A level that is cleared keeps no board, so that it starts again when the player goes back to it.
        A game that can't give its board keeps only the level.
        """
        g = self.game
        if not hasattr(g, "get_board"):
            self.remember(level=g.level)
            return
        boards = self.get_boards()
        if g.won:
            boards.pop(str(g.level), None)
        else:
            boards[str(g.level)] = g.get_board()
        self.remember(level=g.level, boards=boards)

    def remember_stars(self):
        """Keeps the stars of the level that was just cleared, if they are the best so far."""
        best = dict(self.progress.get("stars", {}))
        level = str(self.game.level)
        best[level] = max(self.game.stars, best.get(level, 0))
        self.remember(stars=best)

    def open_level(self, level=None, fresh=False):
        """Shows a level, with the board it had when the player left it, if it has one that fits.

        Without a level, or with fresh=True, the level starts from the beginning and its saved board is
        dropped: this is how R restarts a level. A level that is not there is ignored. A game must call
        save_board() after each change of its board, so that the board it leaves is the one saved.
        """
        levels = range(1, len(self.game.levels) + 1)
        if level is None:
            level, fresh = self.game.level, True
        elif level not in levels:
            return
        self.game.start(level)
        if fresh:
            self.get_boards().pop(str(level), None)
        else:
            self.resume_board()
        self.remember(level=level)
        self.reset_board()
        self.draw_static()
        self.draw()

    def erase_progress(self):
        """Forgets the best stars and all saved boards, and starts again from the first level.

        The theme and the other settings of the game stay.
        """
        self.progress.pop("stars", None)
        self.progress.pop("boards", None)
        self.open_level(1, fresh=True)

    def is_asking_erase(self):
        """Returns whether the question to erase the progress shows."""
        return self.message == ERASE_TIP

    def ask_erase(self):
        """Shows the question to erase the progress, under the board."""
        self.message = ERASE_TIP
        self.draw_numbers()

    def cancel_erase(self):
        """Takes back the question whether to erase the progress."""
        if self.is_asking_erase():
            self.message = ""
            self.draw_numbers()

    def handle_key(self, key):
        """Does what the keys of every game do: Esc, T, R and E. Returns whether it used the key."""
        # Any key but a second E, or a modifier on its way to E, takes the question back.
        if key != "e" and not key.startswith(MODIFIER_KEYS):
            self.cancel_erase()
        if super().handle_key(key):
            return True
        if key == "e":
            # The first E asks. Another E while the question shows erases.
            if self.is_asking_erase():
                self.erase_progress()
            else:
                self.ask_erase()
        elif key == "r":
            self.open_level()
        else:
            return False
        return True

    def draw_stars(self, x, y, radius, count, tag):
        """Draws three stars next to each other, with their middle at x. The first count are lit."""
        for star in range(3):
            color = self.colors["accent"] if star < count else self.colors["track"]
            create_star(self.canvas, x + (star - 1) * 2.4 * radius, y, radius, color, tags=tag)

    def get_overlay_center(self):
        """Returns the point where the card of a cleared level goes: the middle of the board card."""
        x0, y0, x1, y1 = self.card_box
        return (x0 + x1) // 2, (y0 + y1) // 2

    def draw_overlay(self):
        """Draws a card in the middle of the board when a level is cleared."""
        c, g, k, f, s = self.canvas, self.game, self.colors, self.fonts, self.scale
        c.delete("overlay")
        cx, cy = self.get_overlay_center()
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


def catch_errors(root, give_up=None, wait_ms=30000):
    """Starts the error report of a smoke test and returns the list of errors that it fills.

    An error in a callback of Tk is added to the list and closes the window. After wait_ms milliseconds
    give_up() runs, or the window closes if there is no give_up: a smoke test must not hang.
    """
    errors = []

    def report(kind, error, trace):
        errors.append(error)
        root.destroy()

    root.report_callback_exception = report
    root.after(wait_ms, give_up or root.destroy)
    return errors


def run_game(app_class, run_smoke_test, progress_file=None):
    """Runs a game: opens its window and waits until it closes. This is the main() of a game.

    The build workflow starts the .exe with --smoke-test: the game plays by itself, with no progress
    file, and any error makes the exit code 1. A game that has no progress file passes None, and its App
    takes the theme as its second argument, which stays None.
    """
    smoke_test = "--smoke-test" in sys.argv
    enable_dpi_awareness()
    try:
        root = tk.Tk()
        app = app_class(root, None if smoke_test else progress_file)
        errors = run_smoke_test(root, app) if smoke_test else []
        root.mainloop()
    except Exception:
        if smoke_test:
            sys.exit(1)
        raise
    if errors:
        sys.exit(1)
