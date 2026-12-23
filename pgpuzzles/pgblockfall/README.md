# pgblockfall: Blockfall, a falling-block puzzle game in Python

One of the ten games of [pgpuzzles](../../README.md).

Shapes of four blocks fall into a well 12 cells wide and 22 high. Move and turn them so they
fill whole rows. A full row flashes, disappears and scores points. Every 10 rows the level goes
up and the shapes fall faster. The game ends when the stack reaches the top.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python -m pgpuzzles.pgblockfall
```

Run it in the top folder of the repository, or start the game from the launcher of pgpuzzles,
`python -m pgpuzzles`. Once pgpuzzles is installed, `pgblockfall` starts it from any folder.

| Key | Action |
|---|---|
| Left / Right | move |
| Down | soft drop (1 point a row) |
| Up or X | turn right |
| Z or Ctrl | turn left |
| Space | hard drop (2 points a row) |
| C or Shift | hold the piece for later |
| P | pause |
| G | show or hide where the piece will land |
| T | switch between the light and dark theme |
| R | restart |
| Esc | quit |

Clearing 1, 2, 3 or 4 rows at once scores 100, 300, 500 or 800 points, times the level.

A piece that can't fall locks after half a second, so you can slide or turn it at the last moment.
Each move or turn that works while it rests starts the half second again, up to 15 times for each
piece. The 15 come back each time the piece falls to a lower row than before. A hard drop locks the piece at once. A piece that you slide off an edge falls again.

The game keeps your best score, which shows under the score, the theme and the landing guide
(G) in the file `.blockfall.json` in your home folder, and reads them at the next start. Delete the
file to forget them. Without a file the landing guide is off, and the game starts in the theme
Windows uses for apps, and in the dark theme on other systems. Press T, or click the Dark mode
switch, to change it. The window sizes itself to the screen.

## Windows executable

Puzzles.exe, the executable of pgpuzzles, holds all ten games and runs on Windows without Python:
see [its README](../../README.md#windows-executable). `Puzzles.exe pgblockfall` starts this game
without the launcher.

## Screenshots

<img src="../../screenshots/pgblockfall-dark.png" alt="Blockfall in the dark theme" width="49%"> <img src="../../screenshots/pgblockfall-light.png" alt="Blockfall in the light theme" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window. The `Game` is given the time in milliseconds (`update(now)`), so the lock delay is
tested without waiting:

```
python -m unittest pgpuzzles.pgblockfall.test_pgblockfall
```

## License

GPL-3: see [LICENSE](../../LICENSE).
