# pglaser: Laser, a puzzle game of mirrors and beams in Python

A laser sends a beam across a grid. Click a mirror to turn it between / and \: the beam reflects
off the mirrors and stops at walls and at the edge. Light every target to clear the level.

There are 100 levels, each at least as hard as the one before. They start with one mirror on a
small grid and end with a 9 × 7 grid and 13 mirrors that turn. Every level has exactly one
solution, and five things make them trickier, one at a time:

- **Fixed mirrors**, from level 6: bolts show that they cannot turn.
- **Dark cells**, from level 16: no beam may reach them.
- **Splitters**, from level 28: the beam goes on and is also reflected. A click turns them.
- **A second laser**, from level 44: every laser sends a beam of its own.
- **Colored beams**, from level 62: a red, green or blue target needs a beam of its color.
  A target without a color takes any beam.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python pglaser.py
```

| Key | Action |
|---|---|
| Click | turn a mirror or splitter |
| U or Backspace | take back a click |
| H | mark a mirror that is turned the wrong way |
| R | restart the level |
| Left / Right | go to the level before or after this one |
| Space or Enter | go to the next level when this one is cleared |
| L | write a letter on colored lasers and targets, if some colors are hard to tell apart |
| T | switch between the light and dark theme |
| E | erase your stars and start again from level 1 (press it twice) |
| Esc | quit |

A level starts with three stars. One goes out when you make more than 1.2 times the fewest
clicks possible, one more at 1.6 times, and one for each hint. Asking again about the same position is free. The last star always stays. The
number after the slash is how many clicks you can make before the next star goes out. Clicks that
you take back still count.

The hint marks one mirror that must be turned. It prefers a mirror that a beam reaches. If a beam
reaches a dark cell, the cell turns red and the level is not cleared until the beam is gone.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

The game saves where you are in the file `.laser.json` in your home folder: the level and its
mirrors as you left them, your best stars, the theme and the letters. The next time you start it,
you go on from there. To start again from level 1 without your stars, press E twice; the theme
and the letters stay.

## Windows executable

Every push builds Laser.exe, which runs on Windows without Python. The GitHub Actions workflow
[build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
Laser-windows on the run's page under Actions. Download it while signed in to GitHub: it comes
as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --add-data "levels.txt;." --name Laser pglaser.py
```

The executable is written to dist/Laser.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Laser in the dark theme: red and blue beams glow across a grid with mirrors, a splitter, walls and dark cells, and a hint marks one mirror" width="49%"> <img src="screenshots/light.png" alt="Laser in the light theme: the same level with solid beams, one of them reaching a dark cell that turns red" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest
```

The tests cover the reflections, splitters, colors and beams that go around in a loop, check the
solver against trying every setting, and check every level in levels.txt.

The levels are in [levels.txt](levels.txt), one on each line. The top of the file explains how to
read them. [make_levels.py](make_levels.py) makes this file in under a minute:

```
nice -n 10 python make_levels.py
```

`build()` makes a board that is already solved: it sends each beam across the grid, puts mirrors
where the beam turns and a target where it ends, and then adds dark cells, decoy mirrors and walls
where no beam goes. `make_board()` turns some of the mirrors the wrong way. It keeps the board only
if `solve()` finds exactly one way to clear it. Then `pick_boards()` takes a board for every
level, as close as possible to the difficulty the level aims for and never easier than the level
before. `HARDEST` and `POWER` set how fast that rises, `NEW_TWISTS` where each twist begins, and
`WORKERS` how many processes run.

`solve()` is a search that turns a mirror only when a beam reaches it. It counts every way that
clears the board, and a mirror that no beam reaches counts twice, so a level with one way has
no useless mirror. The fewest clicks are exact: they are the mirrors that are not turned as in
that one solution. The difficulty is the number of settings the solver tries. It is a measure of
the board, not of what a player finds hard: it is an estimate until it is checked by playing.

## License

GPL-3: see [LICENSE](LICENSE).
