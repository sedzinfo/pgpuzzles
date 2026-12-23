# pglaser: Laser, a puzzle game of mirrors and beams in Python

One of the ten games of [pgpuzzles](../../README.md).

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
python -m pgpuzzles.pglaser
```

Run it in the top folder of the repository, or start the game from the launcher of pgpuzzles,
`python -m pgpuzzles`. Once pgpuzzles is installed, `pglaser` starts it from any folder.

| Key | Action |
|---|---|
| Click | turn a mirror or splitter |
| U or Backspace | take back a click |
| H | mark a mirror that is turned the wrong way |
| R | restart the level at once |
| Left / Right | go to the level before or after this one; each level keeps its mirrors as you left them |
| Space or Enter | go to the next level when this one is cleared |
| L | write a letter on colored lasers and targets, if some colors are hard to tell apart |
| T | switch between the light and dark theme |
| E | erase your stars and saved boards, and start again from level 1 (press it twice) |
| Esc | quit |

A level starts with three stars. One goes out when you make more than 1.2 times the fewest
clicks possible, one more at 1.6 times, and one for each hint. Asking again about the same position is free. The last star always stays. The
number after the slash is how many clicks you can make before the next star goes out. Clicks that
you take back still count.

The hint marks one mirror that must be turned. It prefers a mirror that a beam reaches. If a beam
reaches a dark cell, the cell turns red and the level is not cleared until the beam is gone.
While a mirror turns, the beams stay as they were; they move to their new places, and the targets
light up, when the turn ends. A target that a beam of the wrong color reaches stays dark and shows a
cross in the color of that beam.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

The game saves where you are in the file `.laser.json` in your home folder: the level, the
mirrors of every level that you left before it was cleared, your best stars, the theme and the
letters. The next time you start it, you go on from there. R starts the level again from its first
mirrors. A level that you clear starts again when you go back to it, to play it for more stars.
To start again from level 1 without your stars and your boards, press E twice; the theme and the
letters stay.

## Windows executable

Puzzles.exe, the executable of pgpuzzles, holds all ten games and runs on Windows without Python:
see [its README](../../README.md#windows-executable). `Puzzles.exe pglaser` starts this game
without the launcher.

## Screenshots

<img src="../../screenshots/pglaser-dark.png" alt="Laser in the dark theme: red and blue beams glow across a grid with mirrors, a splitter, walls and dark cells, and a hint marks one mirror" width="49%"> <img src="../../screenshots/pglaser-light.png" alt="Laser in the light theme: the same level with solid beams, one of them reaching a dark cell that turns red" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest pgpuzzles.pglaser.test_pglaser
```

The tests cover the reflections, splitters, colors and beams that go around in a loop, check the
solver against trying every setting, and check every level in levels.txt.

The levels are in [levels.txt](levels.txt), one on each line. The top of the file explains how to
read them. [make_levels.py](make_levels.py) makes this file in under a minute:

```
nice -n 10 python -m pgpuzzles.pglaser.make_levels
```

On Windows, `nice` does not exist: run `python -m pgpuzzles.pglaser.make_levels` without it.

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

GPL-3: see [LICENSE](../../LICENSE).
