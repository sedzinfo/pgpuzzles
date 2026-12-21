# pgslideout: Slide Out, a puzzle game of sliding blocks in Python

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
python pgslideout.py
```

| Key | Action |
|---|---|
| Drag | slide a block along its length |
| Click | choose a block, then slide it with the arrow keys, one cell for each press |
| U or Backspace | take back a move |
| H | show the next move |
| R | restart the level |
| Left / Right | go to the level before or after this one, when no block is chosen (Page Up and Page Down always do) |
| Space or Enter | go to the next level when this one is cleared |
| T | switch between the light and dark theme |
| E | erase your stars and start again from level 1 (press it twice) |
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

The game saves where you are in the file `.slideout.json` in your home folder: the level and its
blocks as you left them, your best stars and the theme. The next time you start it, you go on from
there. To start again from level 1 without your stars, press E twice; the theme stays.

## Windows executable

Every push builds SlideOut.exe, which runs on Windows without Python. The GitHub Actions
workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
SlideOut-windows on the run's page under Actions. Download it while signed in to GitHub: it
comes as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --add-data "levels.txt;." --name SlideOut pgslideout.py
```

The executable is written to dist/SlideOut.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Slide Out in the dark theme: a 7 × 7 board with the red key block, and a hint that shows in dashed lines where to slide it" width="49%"> <img src="screenshots/light.png" alt="Slide Out in the light theme: a 6 × 6 board with a gray wall, and a chosen blue block with a dark outline" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest
```

The tests check the rules, the solver, the progress file and every level in levels.txt: that it
can be solved in its stated fewest moves, and that the difficulty never falls.

The levels are in [levels.txt](levels.txt), one on each line. The top of the file explains how to
read them. [make_levels.py](make_levels.py) makes this file in about 20 minutes, with a fixed
`SEED`, so that it gives the same levels every time:

```
nice -n 10 python make_levels.py
```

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

GPL-3: see [LICENSE](LICENSE).
