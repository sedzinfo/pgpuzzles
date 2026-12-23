# pgslideout: Slide Out, a puzzle game of sliding blocks in Python

One of the ten games of [pgpuzzles](../../README.md).

Blocks 2 or 3 cells long lie on a board that has an exit in its right wall. Each block lies across
or up and down, and slides only along its length, as far as the free cells let it. Slide the
blocks out of the way until the red key block can leave through the exit. A move is one block
sliding any distance.

There are 100 levels, each at least as hard as the one before. The first can be solved in 2 moves
and the last needs 47, and two things make them trickier:

- **Walls**, from level 31: a gray wall cell never moves.
- **A larger board**, from level 56: 7 × 7 cells instead of 6 × 6. The last levels mix all three kinds of board.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python -m pgpuzzles.pgslideout
```

Run it in the top folder of the repository, or start the game from the launcher of pgpuzzles,
`python -m pgpuzzles`. Once pgpuzzles is installed, `pgslideout` starts it from any folder.

| Key | Action |
|---|---|
| Drag | slide a block along its length |
| Click | choose a block, then slide it with the arrow keys, one cell for each press |
| U or Backspace | take back a move |
| H | show the next move |
| R | restart the level at once |
| Left / Right | go to the level before or after this one, when no block is chosen (Page Up and Page Down always do); each level keeps its blocks as you left them |
| Space or Enter | go to the next level when this one is cleared |
| T | switch between the light and dark theme |
| E | erase your stars and saved boards, and start again from level 1 (press it twice) |
| Esc | quit |

A run of arrow keys that slides a block the same way counts as one move. Every level can be
solved, and the same level always has the same board. H also works in the middle of a level: it
solves the board as it is now.

A level starts with three stars. One goes out when you make more than 1.2 times the fewest moves
possible, one more at 1.6 times, and one for each hint. The last star always stays. The number
after the slash is how many moves you can make before the next star goes out. Moves that you take
back still count.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

The game saves where you are in the file `.slideout.json` in your home folder: the level, the
blocks of every level that you left before it was cleared, your best stars and the theme. The next
time you start it, you go on from there. R starts the level again from its first blocks. A level that
you clear starts again when you go back to it, to play it for more stars. To start again from level 1
without your stars and your boards, press E twice; the theme stays.

## Windows executable

Puzzles.exe, the executable of pgpuzzles, holds all ten games and runs on Windows without Python:
see [its README](../../README.md#windows-executable). `Puzzles.exe pgslideout` starts this game
without the launcher.

## Screenshots

<img src="../../screenshots/pgslideout-dark.png" alt="Slide Out in the dark theme: a 7 × 7 board with the red key block, and a hint that shows in dashed lines where to slide it" width="49%"> <img src="../../screenshots/pgslideout-light.png" alt="Slide Out in the light theme: a 6 × 6 board with a gray wall, and a chosen blue block with a dark outline" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest pgpuzzles.pgslideout.test_pgslideout
```

The tests check the rules, the solver, the progress file and every level in levels.txt: that it
can be solved in its stated fewest moves, and that the difficulty never falls.

The levels are in [levels.txt](levels.txt), one on each line. The top of the file explains how to
read them. [make_levels.py](make_levels.py) makes this file in about 20 minutes, with a fixed
`SEED`, so that it gives the same levels every time:

```
nice -n 10 python -m pgpuzzles.pgslideout.make_levels
```

On Windows, `nice` does not exist: run `python -m pgpuzzles.pgslideout.make_levels` without it.

It deals random boards of three kinds (6 × 6, 6 × 6 with a wall and 7 × 7) and improves each one
with small changes: a block put elsewhere, added, removed or slid. A change is kept if the board
does not get easier, and now and then even if it does, so that the search does not get stuck.
Every board it keeps is a candidate. Then it picks 100 candidates that lie as close as possible
to a curve from 2 moves up to the hardest board found, in order of difficulty. A set of blocks,
the same blocks on the same lines and the same walls wherever the blocks start, gives at most two
levels (`MOST_TIMES`), so the last levels are not one puzzle started from different places.
`WORKERS` sets how many processes search, and `RUNS` and `STEPS` how long.

`solve()` is a breadth-first search, so the moves it finds are the fewest possible. The same
search gives the hint while you play, and the fewest moves for each level, which set the limits
for the stars. A board that the search can't finish within `MOST_POSITIONS` positions is left
out, so a hint comes back at once.

The difficulty of a level is measured by the solver: first the fewest moves, and then, between
levels with the same fewest moves, the number of positions the search found before it reached the
exit (the second number in each line of levels.txt). Nothing is estimated and nothing is tested
with players. The hardest level has 47 moves, on a 7 × 7 board: that is what this search found,
not the most there can be.

## License

GPL-3: see [LICENSE](../../LICENSE).
