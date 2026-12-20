# pgliquidsort: Liquid Sort, a puzzle game of colored liquids in Python

The tubes hold layers of colored liquid. Click a tube and then another one to pour the color on
top of the first into the second. A color goes only onto itself or into an empty tube. Sort the
liquids until every tube holds one color.

There are 100 levels, each harder than the one before. They start with 3 colors and go up to 12,
and three things make them trickier:

- **Hidden layers**, from level 5: a ? shows its color once nothing lies on top of it.
- **Wrapped tubes**, from level 9: they open when you finish the color of their ribbon.
- **Vines**, from level 13: they wither when you finish a tube right beside them.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python pgliquidsort.py
```

| Key | Action |
|---|---|
| Click | select a tube, then pour it into another one |
| U or Backspace | take back a pour |
| H | show the next pour |
| R | restart the level |
| Left / Right | go to the level before or after this one |
| Space or Enter | go to the next level when this one is cleared |
| L | write a letter on each color, if some are hard to tell apart |
| T | switch between the light and dark theme |
| E | erase your stars and start again from level 1 (press it twice) |
| Esc | quit |

Every level can be solved, and the same level always has the same tubes. H also works in the
middle of a level. If there is no way out from there, it says so: take back pours with U until H
shows one again.

A level starts with three stars. One goes out when you make more than 1.2 times the fewest pours
possible, one more at 1.6 times, and one for each hint. The last star always stays. The number
after the slash is how many pours you can make before the next star goes out. Pours that you take
back still count.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

The game saves where you are in the file `.liquidsort.json` in your home folder: the level and
its tubes as you left them, your best stars, the theme and the letters. The next time you start
it, you go on from there. To start again from level 1 without your stars, press E twice; the
theme and the letters stay.

## Windows executable

Every push builds LiquidSort.exe, which runs on Windows without Python. The GitHub Actions
workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
LiquidSort-windows on the run's page under Actions. Download it while signed in to GitHub: it
comes as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --add-data "levels.txt;." --name LiquidSort pgliquidsort.py
```

The executable is written to dist/LiquidSort.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Liquid Sort in the dark theme: a tube pours into another one, between tubes with hidden layers, a wrapped tube and two tubes with vines" width="49%"> <img src="screenshots/light.png" alt="Liquid Sort in the light theme, with a hint in orange, a wrapped tube and a finished tube with a cork" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest
```

The levels are in [levels.txt](levels.txt), one on each line. The top of the file explains how to
read them. [make_levels.py](make_levels.py) makes this file in a few minutes:

```
python make_levels.py
```

It deals 6,000 random boards, keeps those that can be solved and measures how hard each one is.
Then it picks a board for every level, as close as possible to the difficulty the level aims for.
`HARDEST` sets the aim of the last level, and `KINDS` which boards there are.

`compute_difficulty()` lets a player play a board 400 times who knows the rules but doesn't plan.
This player pours onto the same color if possible, and otherwise into an empty tube. After each
pour, `solve()` checks whether the level can still be solved. If not, the player takes the pour
back and tries another one. The difficulty is the number of pours taken back in a game, on
average: from 0 at level 1 to 20 at level 100. This is an estimate, not something measured with
players.

`solve()` is an A* search. It finds the hints while you play, and the fewest pours possible for
each level, which set the limits for the stars.

## License

GPL-3: see [LICENSE](LICENSE).
