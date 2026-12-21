# pgslidetiles: Slide Tiles, a sliding tile puzzle in Python

Numbered tiles lie in a square frame with one gap. Click a tile in the row or column of the gap
to slide it, and the tiles between, into the gap. Put the tiles in order, 1 first and the gap in
the last place, to clear the level.

There are 100 levels, each at least as hard as the one before. The first 40 have 8 tiles in a
frame of 3 by 3, the others 15 tiles in a frame of 4 by 4. A level needs from 3 moves at first to
44 at the end, at the least.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python pgslidetiles.py
```

| Key | Action |
|---|---|
| Click | slide the tile, and the tiles between it and the gap, into the gap |
| Arrow keys | slide the tile beside the gap in the direction of the arrow |
| U or Backspace | take back a click |
| H | mark the tile to slide next |
| R | restart the level |
| Page Up / Page Down | go to the level before or after this one |
| Space or Enter | go to the next level when this one is cleared |
| T | switch between the light and dark theme |
| E | erase your stars and start again from level 1 (press it twice) |
| Esc | quit |

Every level can be solved, and the same level always has the same tiles. A tile with a small dot
is in its place.

A click that slides several tiles counts one move for each tile, the same as if you had slid them
one after the other with the arrow keys. A level starts with three stars. One goes out when you
make more than 1.2 times the fewest moves possible, one more at 1.6 times, and one for each hint.
The last star always stays. The number after the slash is how many moves you can make before the
next star goes out. Moves that you take back still count.

H also works in the middle of a level: it marks the next tile on the way to the end, from where you
are. Asking again about the same position is free.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

The game saves where you are in the file `.slidetiles.json` in your home folder: the level and its
tiles as you left them, your best stars and the theme. The next time you start it, you go on from
there. To start again from level 1 without your stars, press E twice; the theme stays.

## Windows executable

Every push builds SlideTiles.exe, which runs on Windows without Python. The GitHub Actions
workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
SlideTiles-windows on the run's page under Actions. Download it while signed in to GitHub: it
comes as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --add-data "levels.txt;." --name SlideTiles pgslidetiles.py
```

The executable is written to dist/SlideTiles.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Slide Tiles in the dark theme: a frame of 4 by 4 tiles in a wash of colors from teal to pink, with the gap in the second row and the next tile to slide marked in orange" width="49%"> <img src="screenshots/light.png" alt="Slide Tiles in the light theme: the same kind of frame in deeper colors, with a small dot on the tiles that are in their place" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest
```

The tests take about half a minute. They check the rules, the parity rule for positions that can be
solved, the solver against a plain breadth-first search, the speed of the hint, and every level in
levels.txt.

The levels are in [levels.txt](levels.txt), one on each line. The top of the file explains how to
read them. [make_levels.py](make_levels.py) makes this file in about three minutes, with at most
`WORKERS` processes:

```
nice -n 10 python make_levels.py
```

Each level aims for a number of fewest moves, which rises from one level to the next: from 3 to 22
over the 3 by 3 levels, and from 23 to 44 over the 4 by 4 levels. The difficulty is this number.
It is exact, not an estimate, but it is not how hard a level feels: a board of 4 by 4 with few
moves left can be easier than one of 3 by 3.

- A board of 3 by 3 has 181,440 positions that can be solved. A breadth-first search from the end
  gives the fewest moves of all of them, and each level takes one at random with the number it aims
  for.
- A board of 4 by 4 is scrambled at random until `solve()` finds that it needs just as many moves as
  the level aims for. `solve()` is an IDA* search. Its estimate of the moves still needed is the
  Manhattan distance of the tiles from their places plus two for each linear conflict, which never
  is more than the truth, so the search finds the fewest moves. The tests check it against a
  breadth-first search on boards of 2 by 2 and 3 by 3, and solve the 4 by 4 levels again.

Each level also keeps one way to clear it in the fewest moves. The hint uses it: while you are on
that way, it takes the next tile from there. Once you leave it, the hint looks for a short way back
to it, which is at hand when you are a few moves away. If you are further away, it searches for a
way to the end for at most 0.4 seconds, and `solve()` finds the fewest moves at once on a board of
3 by 3. The hint is then not always the shortest way. The tests time it on the hardest level, from
positions near the way and far from it.

The repository [8-puzzle-problem-python](https://github.com/sedzinfo/8-puzzle-problem-python), by
the same author (GPL-3), has breadth-first, depth-first and A* solvers for the puzzle of 3 by 3 and
a window for it. Slide Tiles takes from it the way a position is a tuple with a gap that tiles
swap with, and the breadth-first search over all positions of 3 by 3. The search for larger
boards, the hint and the game window are new. Nothing in that repository was changed.

The themes, the Dark mode switch and the other helpers of the window are copies of those in the
other games of the author, such as pgliquidsort.

## License

GPL-3: see [LICENSE](LICENSE).
