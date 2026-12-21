# pgnonogram: Nonogram, a picture logic puzzle in Python

The numbers beside each row and above each column give the lengths of the runs of filled cells in
that line, in order. A 3 1 means a run of three filled cells, then at least one empty cell, then a
run of one. Work out which cells are filled. When every line fits its numbers, the picture shows,
with its name, and the numbers of a line fade as soon as the line is right.

There are 46 levels, from 5 × 5 up to 15 × 15, each at least as hard as the one before. The pictures are
drawn for this game, on themes of Greece and the sea: an owl, an amphora, an olive branch, a caique,
a column, a lighthouse, an octopus, an anchor, the sun and more. Every level has one solution only,
and logic finds it, line by line, without guessing.

There are no lives: you can fill and mark as you like, and nothing tells you that a cell is wrong.
A hint costs a star, and so does it when it has to set a wrong cell right.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python pgnonogram.py
```

| Key | Action |
|---|---|
| Click | fill a cell, or take the fill back |
| Right click | mark a cell as empty, or take the mark back |
| Drag | fill or mark a whole run of cells in a row or a column |
| U or Backspace | take back the last stroke or hint |
| H | set one cell that logic decides now |
| R | restart the level |
| Left / Right | go to the level before or after this one |
| Space or Enter | go to the next level when this one is cleared |
| M | switch what the left button sets between fill and mark |
| T | switch between the light and dark theme |
| E | erase your stars and start again from level 1 (press it twice) |
| Esc | quit |

With one button only, press M, or click Fill or Mark under LEFT BUTTON, to choose what a click
sets. The right button, if there is one, sets the other.

A drag goes along the row or the column where it starts, and sets the cells there that are still
empty. A drag that starts on a cell that is already filled takes the fill back from the filled
cells it goes over. It leaves marked cells alone, and the other way round.

H sets one cell that one row or column decides at that moment, and rings it. It says which line
decides it. If you have a cell that is wrong, H sets that one right first.

A level starts with three stars. Each hint takes one out. The last star always stays. Mistakes
cost nothing, so a level can be cleared again and again without losing a star: only hints count.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

The game saves where you are in the file `.nonogram.json` in your home folder: the level and its
grid as you left it, your best stars and the theme. The next time you start it, you go on from
there. To start again from level 1 without your stars, press E twice; the theme stays.

## Windows executable

Every push builds Nonogram.exe, which runs on Windows without Python. The GitHub Actions
workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
Nonogram-windows on the run's page under Actions. Download it while signed in to GitHub: it
comes as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --add-data "levels.txt;." --name Nonogram pgnonogram.py
```

The executable is written to dist/Nonogram.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Nonogram in the dark theme: a 10 × 8 level with some cells filled in blue and others marked with a cross, and a hint ringed in yellow" width="49%"> <img src="screenshots/light.png" alt="Nonogram in the light theme: a 9 × 9 level with some cells filled in blue and others marked, and a hint ringed in orange" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest
```

The levels are in [levels.txt](levels.txt), one on each line. The top of the file explains how to
read them. The pictures are drawn as text in [make_levels.py](make_levels.py), # for a filled cell
and . for an empty one, and the script writes the file in a few seconds:

```
python make_levels.py
```

`solve_line()` is the line solver. For a row or a column it works out which cells are filled, or
empty, in every way the numbers fit around the cells that are known. `solve_grid()` goes over all
rows and columns with it, again and again, as a player does, without guessing. A picture is a level
only if this solves all of it: then logic is enough, and the solution is the only one. If a picture
is not solved, make_levels.py stops and names it, and a few cells of it have to change.

`compute_difficulty()` measures how hard a picture is as the work of that solver: 1 for each step
where a line gives something new, 2 more for a step that needs the empty cells that are known
already, and 5 for each pass over all the lines. The levels come in the order of that number, and
equally hard ones in the order of their size. This is an estimate, not something measured with
players.

The tests check every level: logic solves it, a second search that doesn't use the line solver
finds exactly one solution, the numbers match the picture, the difficulty never falls from one
level to the next, and the hints lead to the end.

## License

GPL-3: see [LICENSE](LICENSE).
