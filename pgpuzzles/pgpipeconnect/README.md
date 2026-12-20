# pgpipeconnect: Pipe Connect, a puzzle game of colored pipes in Python

The board holds two dots of each color. Drag from a dot to the other dot of its color to connect
them with a pipe. Pipes can't cross. A level is cleared when every two dots are connected and the
pipes fill the whole board.

There are 100 levels. The boards grow from 5 × 5 to 12 × 12 cells, and no level is easier than the
one before. Every level has exactly one solution, which you can find by thinking ahead.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python pgpipeconnect.py
```

| Key | Action |
|---|---|
| Drag | draw a pipe from a dot, or go on from any cell of a pipe |
| Click on a dot | remove its pipe |
| U or Backspace | take back a move |
| H | draw a pipe of the solution |
| R | restart the level |
| Left / Right | go to the level before or after this one |
| Space or Enter | go to the next level when this one is cleared |
| L | write a letter on each dot, if some colors are hard to tell apart |
| T | switch between the light and dark theme |
| Esc | quit |

You can draw through other pipes: they are cut there. If you turn back before you let go, they
come back.

A level starts with three stars. One goes out when you make more than 1.5 moves for each pipe, one
more at 2.5 moves, and one for each color that H draws. The last star always stays. The number
after the slash is how many moves you can make before the next star goes out. Changing the same
pipe several times in a row is one move. Moves that you take back still count.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

The game remembers the level, your best stars, the theme and the letters in the file
`.pipeconnect.json` in your home folder. Delete that file to start from the beginning.

## Windows executable

Every push builds PipeConnect.exe, which runs on Windows without Python. The GitHub Actions
workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
PipeConnect-windows on the run's page under Actions. Download it while signed in to GitHub: it
comes as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --add-data "levels.txt;." --name PipeConnect pgpipeconnect.py
```

The executable is written to dist/PipeConnect.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Pipe Connect in the dark theme: ten of twelve colors are connected on the board of the last level, and an orange pipe is being drawn" width="49%"> <img src="screenshots/light.png" alt="Pipe Connect in the light theme: a smaller board with letters on the dots and four of seven colors connected" width="49%">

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

It makes random boards: the pipes start as the rows of the board, and then take over parts of each
other again and again. It keeps the boards that have only one solution and measures how hard each
one is. Then it picks a board for every level, as close as possible to the difficulty the level
aims for. `HARDEST` sets the aim of the last level, `LAST_LEVELS` how fast the boards grow, and
`KINDS` how many pipes they have.

`compute_difficulty()` lets a careful player solve a board, who looks at the borders between the
cells: does a pipe cross this one or not? The player fills in what follows from the rules. When
nothing does, the player tries out a border and follows it until something turns out wrong. The
difficulty is how many borders the player fills in for these tries, with the shortest try each
time. This is an estimate, not something measured with players.

A board that is solved in this way has only one solution, because every step was the only one
possible. The tests check this again with a different method, which counts all solutions.

## License

GPL-3: see [LICENSE](LICENSE).
