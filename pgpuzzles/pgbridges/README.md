# pgbridges: Bridges, a puzzle game of islands and bridges in Python

The islands are circles with a number from 1 to 8. Join them with bridges: straight lines, across or
up and down, between two islands that see each other. At most two bridges join the same two islands.
Bridges can't cross each other or pass over an island. Every island needs as many bridges as its
number, and all islands must end up in one group. An island turns green when it has its number.

There are 100 levels, each at least as hard as the one before. The boards grow from about 7 × 7 to
15 × 13 cells, and every board has exactly one solution.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python pgbridges.py
```

| Key | Action |
|---|---|
| Drag | from an island toward a neighbor: build a bridge to it. Drag again for a double bridge, and a third time to remove them |
| Click | on a bridge: remove it |
| U or Backspace | take back a move |
| H | show a bridge to build or to remove |
| R | restart the level |
| Left / Right | go to the level before or after this one |
| Space or Enter | go to the next level when this one is cleared |
| T | switch between the light and dark theme |
| E | erase your stars and start again from level 1 (press it twice) |
| Esc | quit |

An island that has its number takes no more bridges: remove one first. H shows the next bridge that
you can be sure of from the bridges so far, and if one of yours can't be right, it shows that one
to remove. H also works in the middle of a level.

A level starts with three stars. One goes out when you make more moves than 1.2 times the fewest
possible, rounded up, one more beyond 1.6 times, rounded up, and one for each hint. The last star
always stays. A move is a drag that builds a bridge, or a click or a third drag that removes the
bridges of a link, so a double bridge takes two moves to build and one to remove. Moves that you take
back still count: a mistake costs the moves that it takes to put right. The fewest moves are the
bridges of the solution. The number after the slash is how many moves you can make before the next
star goes out. Asking for a hint again in the same position is free.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

The game saves where you are in the file `.bridges.json` in your home folder: the level and its
bridges as you left them, your best stars and the theme. The next time you start it, you go on from
there. To start again from level 1 without your stars, press E twice; the theme stays.

## Windows executable

Every push builds Bridges.exe, which runs on Windows without Python. The GitHub Actions
workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
Bridges-windows on the run's page under Actions. Download it while signed in to GitHub: it
comes as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --add-data "levels.txt;." --name Bridges pgbridges.py
```

The executable is written to dist/Bridges.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Bridges in the dark theme: islands joined by bridges, finished islands in green, and a hint in orange between two islands that still need a bridge" width="49%"> <img src="screenshots/light.png" alt="Bridges in the light theme, with a dashed orange line while a bridge is being dragged between two islands" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest
```

The levels are in [levels.txt](levels.txt), one on each line. The top of the file explains how to
read them. [make_levels.py](make_levels.py) makes this file in 6 to 9 minutes, with 3 processes:

```
nice -n 10 python make_levels.py
```

For each level it grows 1,500 random boards of the size that the level aims for. A board starts as a
tree: new islands are put some cells away from an old one along a straight line, joined by a bridge,
single or double. Then bridges are added between islands that see each other. The numbers of the
islands are the bridges that end at them. `find_solutions()` checks that a board has exactly one
solution, as a search that narrows the possible bridges of every link by the rules. If there are
two, a few bridges are added until only one is left. The same `SEED` gives the same levels.

`rate_level()` solves a board the way a player could, and measures how hard it is. First it uses
the rules alone: an island's bridges add up to its number, and a link that has a bridge leaves none
for the links that cross it. Then comes a deep step: try one number of bridges for one link, and if
the rules then find no way out, or the islands could no longer be joined into one group, that
number is out. A guess is needed when even that stops: it tries the numbers of one link in turn.
The difficulty is the deep steps plus 5 for each guess, from 0 at level 1 to 27 at level 100. This
is an estimate, not something measured with players.

For each level, `pick_boards()` takes the board closest to the difficulty the level aims for, among
those that are not easier than the level before. `HARDEST` sets the aim of the last level.
Boards with few double bridges are the hardest ones.

## License

GPL-3: see [LICENSE](LICENSE).
