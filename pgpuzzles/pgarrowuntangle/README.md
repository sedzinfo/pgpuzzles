# pgarrowuntangle: Arrow Untangle, a puzzle game of tangled arrows in Python

One of the ten games of [pgpuzzles](../../README.md).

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
python -m pgpuzzles.pgarrowuntangle
```

Run it in the top folder of the repository, or start the game from the launcher of pgpuzzles,
`python -m pgpuzzles`. Once pgpuzzles is installed, `pgarrowuntangle` starts it from any folder.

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

The game keeps the level you reached and the theme in the file `.arrowuntangle.json` in your home
folder, and goes on from that level the next time (with all three lives; R restarts a level, and
a level always has the same arrows). Delete the file to start again from level 1.

The first time, the game starts in the theme Windows uses for apps, and in the dark theme on other
systems. Press T, or click the Dark mode switch, to change it. The window sizes itself to the screen.

## Windows executable

Puzzles.exe, the executable of pgpuzzles, holds all ten games and runs on Windows without Python:
see [its README](../../README.md#windows-executable). `Puzzles.exe pgarrowuntangle` starts this game
without the launcher.

## Screenshots

<img src="../../screenshots/pgarrowuntangle-dark.png" alt="Arrow Untangle in the dark theme" width="49%"> <img src="../../screenshots/pgarrowuntangle-light.png" alt="Arrow Untangle in the light theme, with a blocked arrow in red and a hint in orange" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest pgpuzzles.pgarrowuntangle.test_pgarrowuntangle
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

GPL-3: see [LICENSE](../../LICENSE).
