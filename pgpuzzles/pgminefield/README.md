# pgminefield: Minefield, a logic game of hidden mines in Python

Mines hide under some cells of a grid. Click a cell to open it: it shows how many of the 8 cells
around it hold a mine, and a 0 opens the cells around it too. Right click, or press F with the
mouse over the cell, to put a flag where you are sure of a mine. Open every cell without a mine to
clear the level: the mines you didn't flag then get their flags.

Every level can be solved by logic alone, without ever having to guess. Each level starts with a
safe opening, the same for every player, and a solver that makes only sure deductions clears it
from there.

There are 100 levels, each at least as hard as the one before. They grow from a 5 × 5 grid with 3
mines to a 22 × 14 grid with 74 mines. The first levels need one number at a time. Later ones
need two numbers together, then groups of numbers, and a few the count of mines left.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python pgminefield.py
```

| Key | Action |
|---|---|
| Click | open a cell |
| Right click, or F with the mouse over a cell | put a flag on a cell, or take it off |
| H | mark a cell that logic proves safe or a mine now, and the numbers that prove it |
| R | restart the level |
| Left / Right | go to the level before or after this one |
| Space or Enter | go to the next level when this one is cleared |
| T | switch between the light and dark theme |
| E | erase your stars and start again from level 1 (press it twice) |
| Esc | quit |

A cell with a flag can't be opened: take the flag off first. Flags are for you only. The game
doesn't check them, and the hint doesn't trust them.

**Mines.** A mine you open costs a life, and it stays shown on the grid. You have three lives. When
they are gone, the level starts again. There is no undo: opening a cell can't be taken back, and
levels never need a guess, so a mine means a mistake.

**Hint.** H marks one cell that logic proves safe (a check mark) or a mine (a flag), and rings the
numbers that prove it. When the count of mines left is what proves it, that count lights up. The
message under the grid says how many numbers it takes. Asking again about the same cell is free.

**Stars.** A level starts with three stars. One goes out with your first mine, one more with your
second, and one for each hint. The last star always stays. Flags never cost a star. The number
under MINES LEFT is the mines minus your flags and the mines you hit.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

The game saves where you are in the file `.minefield.json` in your home folder: the level and its
cells as you left them, your best stars and the theme. The next time you start it, you go on from
there. To start again from level 1 without your stars, press E twice; the theme stays.

## Windows executable

Every push builds Minefield.exe, which runs on Windows without Python. The GitHub Actions
workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
Minefield-windows on the run's page under Actions. Download it while signed in to GitHub: it
comes as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --add-data "levels.txt;." --name Minefield pgminefield.py
```

The executable is written to dist/Minefield.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Minefield in the dark theme: a large grid in play, with open numbers, flags, a mine that was hit, and a hint that marks a safe cell and the two numbers that prove it" width="49%"> <img src="screenshots/light.png" alt="Minefield in the light theme, with a hint that marks a safe cell with a check mark and rings the number that proves it" width="49%">

## Development

The rules and the solver are in the `Game` and `Solver` classes and the window in `App`, so the
rules can be tested without a window:

```
python -m unittest
```

The tests also check every level: each must be cleared by logic alone from its opening, the
solver must never claim a wrong cell, and the difficulty must never fall from one level to the next.

The levels are in [levels.txt](levels.txt), one on each line. The top of the file explains how to
read them. [make_levels.py](make_levels.py) makes this file in about two minutes:

```
nice -n 10 python make_levels.py
```

For each level it deals 40 random boards of the size and density the level aims for, with a
fixed `SEED`. A board that the solver can't clear is mended: a mine moves to another cell, and
the move stays if fewer safe cells are left closed. `MENDS` sets how often it tries. Then it picks
one board for each level, and sorts the levels by difficulty. `SMALLEST` and `LARGEST` set the
size and density of the first and the last level, and `WORKERS` how many processes it uses.

The solver makes the easiest deduction it can, and never guesses:

1. **single**: one number is enough, as it has all its mines, or as many closed cells as mines left;
2. **pair**: the closed cells of one number lie inside those of another, so the difference decides;
3. **group**: numbers that touch each other, by trying every way of placing the mines on them;
4. **count**: the same, and with the count of mines left on the whole board.

A group that has too many ways to place the mines (`MOST_NODES`) is left alone, so such a board is
never a level. The difficulty of a board is the sum of the costs of its deductions (`COSTS`: 1, 3,
8 and 15). The second number of a level is how many of its deductions need several numbers at once.
This is an estimate, not something measured with players.

## License

GPL-3: see [LICENSE](LICENSE).
