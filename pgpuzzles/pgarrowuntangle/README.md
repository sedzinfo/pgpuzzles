# pgarrowuntangle: Arrow Untangle, a puzzle game of tangled arrows in Python

The board is full of bent arrows. Click an arrow to slide it off the board the way its head
points. It leaves only if nothing stands in its way; if another arrow does, it bumps into it and
you lose one of your three lives. Clear the board to go to the next level.

Each level is harder than the one before, up to level 20. The boards grow until level 10, from
5 × 5 to 14 × 14. From there on the tangle gets tighter: fewer arrows can leave at a time, what
blocks the others is farther from their heads, so you have to follow their way across the board,
and the arrows turn more.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python pgarrowuntangle.py
```

| Key | Action |
|---|---|
| Click | free an arrow |
| H | show an arrow that can leave now |
| R | restart the level |
| Space or Enter | go to the next level, or try again |
| T | switch between the light and dark theme |
| Esc | quit |

Every level can be solved, and the same level always has the same arrows. A blocked arrow turns
red and moves up to the arrow in its way, which turns red too.

The game starts in the theme Windows uses for apps, and in the dark theme on other systems.
Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

## Windows executable

Every push builds ArrowUntangle.exe, which runs on Windows without Python. The GitHub Actions
workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
ArrowUntangle-windows on the run's page under Actions. Download it while signed in to GitHub: it
comes as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --name ArrowUntangle pgarrowuntangle.py
```

The executable is written to dist/ArrowUntangle.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Arrow Untangle in the dark theme" width="49%"> <img src="screenshots/light.png" alt="Arrow Untangle in the light theme, with a blocked arrow in red and a hint in orange" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest
```

Each level aims for a difficulty: 4 for level 1 and 4 more for each level after it, up to 80 at
level 20. Later levels stay at 80, because a 14 × 14 board hardly gets any harder.
`generate_level()` makes boards until one comes close enough to the aim, which takes a fraction
of a second. `STEP` and `HARDEST_LEVEL` set the aims.

`compute_difficulty()` measures how much there is to look at before a move, on average. Before
each move you check the arrows, the quickest to check first, until you come to one that can
leave. A check counts:

- 1 for the head of the arrow
- 1 for each turn of the arrow
- 1 for each cell you follow from the head, until another arrow or the edge comes
- 1 more for each arrow right beside such a cell, because there the way looks blocked

This is an estimate, not something measured with players.

`generate_arrows()` fills a board. It keeps the arrows in an order in which they can all leave: a
new arrow never lies on the way out of an arrow that leaves before it. It may lie across the way
of arrows that leave later, and that makes the tangle. `get_board_settings()` sets how tight the
tangle is: how many arrows can leave at a time, how many cells in front of a head stay empty,
how often arrows turn and how many tries each arrow gets. `fill_gaps()` then grows the tails of
arrows into empty cells, where every arrow can still leave.

## License

GPL-3: see [LICENSE](LICENSE).
