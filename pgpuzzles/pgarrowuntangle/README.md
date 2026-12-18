# parrowuntangle: Arrow Untangle, a puzzle game of tangled arrows in Python

The board is full of bent arrows. Click an arrow to slide it off the board the way its head
points. It leaves only if nothing stands in its way; if another arrow does, it bumps into it and
you lose one of your three lives. Clear the board to go to the next level. The boards grow from
5 × 5 to 14 × 14 and the arrows get longer.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python arrowuntangle.py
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
pyinstaller --onefile --windowed --name ArrowUntangle arrowuntangle.py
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

Levels are made by `generate_arrows()`. It places one arrow at a time, and only where the
arrow's way out is clear of the arrows already on the board, so freeing them from the last
placed to the first always works. Of several tries, it keeps the arrow that blocks the most
arrows still free, which makes the tangle deeper. `fill_gaps()` then grows the tails of arrows
into empty cells where that keeps every level solvable.

## License

GPL-3: see [LICENSE](LICENSE).
