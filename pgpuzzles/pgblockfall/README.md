# pgblockfall: Blockfall, a falling-block puzzle game in Python

Shapes of four blocks fall into a well 12 cells wide and 22 high. Move and turn them so they
fill whole rows. A full row flashes, disappears and scores points. Every 10 rows the level goes
up and the shapes fall faster. The game ends when the stack reaches the top.

## Usage

The game needs only Python 3 with tkinter, which comes with Python on Windows and macOS.
On Linux, install it with your package manager, such as `sudo apt install python3-tk`.

```
python pgblockfall.py
```

| Key | Action |
|---|---|
| Left / Right | move |
| Down | soft drop (1 point a row) |
| Up or X | turn right |
| Z or Ctrl | turn left |
| Space | hard drop (2 points a row) |
| C or Shift | hold the piece for later |
| P | pause |
| G | show or hide where the piece will land |
| T | switch between the light and dark theme |
| R | restart |
| Esc | quit |

Clearing 1, 2, 3 or 4 rows at once scores 100, 300, 500 or 800 points, times the level.

The landing guide is off when the game starts. The game starts in the theme Windows uses for
apps, and in the dark theme on other systems. Press T, or click the Dark mode switch, to change
it. The window sizes itself to the screen.

## Windows executable

Every push builds Blockfall.exe, which runs on Windows without Python. The GitHub Actions
workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests, builds the file with
PyInstaller, checks that it opens and plays, and keeps it for 30 days as the artifact
Blockfall-windows on the run's page under Actions. Download it while signed in to GitHub: it
comes as a zip file.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose
More info, then Run anyway. Some antivirus programs also block new unsigned programs they have
not seen before. It is a single file that unpacks itself on start, so the first start can take
a few seconds.

To build it yourself on Windows:

```
pip install pyinstaller
pyinstaller --onefile --windowed --name Blockfall pgblockfall.py
```

The executable is written to dist/Blockfall.exe.

## Screenshots

<img src="screenshots/dark.png" alt="Blockfall in the dark theme" width="49%"> <img src="screenshots/light.png" alt="Blockfall in the light theme" width="49%">

## Development

The rules are in the `Game` class and the window in `App`, so the rules can be tested without
a window:

```
python -m unittest
```

## License

GPL-3: see [LICENSE](LICENSE).
