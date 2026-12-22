# pgpuzzles: ten puzzle games in Python

[Arrow Untangle](pgpuzzles/pgarrowuntangle) · [Blockfall](pgpuzzles/pgblockfall) ·
[Bridges](pgpuzzles/pgbridges) · [Laser](pgpuzzles/pglaser) · [Liquid Sort](pgpuzzles/pgliquidsort) ·
[Minefield](pgpuzzles/pgminefield) · [Nonogram](pgpuzzles/pgnonogram) ·
[Pipe Connect](pgpuzzles/pgpipeconnect) · [Slide Out](pgpuzzles/pgslideout) ·
[Slide Tiles](pgpuzzles/pgslidetiles)

## What it does

Ten puzzle games, each in a window of its own, and a launcher that starts them. They are written in
Python with tkinter and need nothing else. On Windows they also come as one executable that runs
without Python.

| Game | What you do | Levels |
|---|---|---|
| [Arrow Untangle](pgpuzzles/pgarrowuntangle) | Slide every arrow off the board, with three lives. | Made as you play, harder up to level 20 |
| [Blockfall](pgpuzzles/pgblockfall) | Fill whole rows with falling shapes. | Endless, faster every 10 rows |
| [Bridges](pgpuzzles/pgbridges) | Join the islands with bridges. | 100 |
| [Laser](pgpuzzles/pglaser) | Turn the mirrors to light every target. | 100 |
| [Liquid Sort](pgpuzzles/pgliquidsort) | Pour until every tube holds one color. | 100 |
| [Minefield](pgpuzzles/pgminefield) | Open every cell without a mine. | 100 |
| [Nonogram](pgpuzzles/pgnonogram) | Fill the cells to find the picture. | 46 |
| [Pipe Connect](pgpuzzles/pgpipeconnect) | Join the dots of each color with pipes. | 100 |
| [Slide Out](pgpuzzles/pgslideout) | Slide the blocks to let the key block out. | 100 |
| [Slide Tiles](pgpuzzles/pgslidetiles) | Put the numbered tiles in order. | 100 |

In the games with fixed levels, each level is at least as hard as the one before. You get up to three
stars a level, H shows a hint, and the game saves where you are in a file in your home folder. Every
game has a light and a dark theme and sizes its window to the screen. The README of each game, linked
above, explains its rules and keys.

## Installation

### 1. Install Python

Install Python 3.9 or newer from [python.org](https://www.python.org/downloads/). It comes with
tkinter on Windows and macOS. On Linux, install tkinter with your package manager as well, such as
`sudo apt install python3-tk`.

### 2. Install pgpuzzles

From GitHub:

```
pip install git+https://github.com/sedzinfo/pgpuzzles
```

Or from a clone of the repository, in its top folder:

```
git clone https://github.com/sedzinfo/pgpuzzles
cd pgpuzzles
pip install -e .
```

A clone also runs without installing: start the games with `python -m` in its top folder, as under
Usage.

## Usage

Start the launcher:

```
pgpuzzles
```

Click a game, or choose one with the arrow keys and press Enter: it opens in a window of its own. The
launcher stays open and shows the level and the stars of each game that saves them. T changes the theme and Esc closes it.

Each game also starts on its own, by the name of its folder, such as `pgbridges` or `pgliquidsort`.

In a clone that is not installed, run the same in the top folder with `python -m`:

```
python -m pgpuzzles
python -m pgpuzzles.pgbridges
```

## Windows executable

Every push builds Puzzles.exe, which holds the launcher and all ten games and runs on Windows without
Python. The GitHub Actions workflow [build-exe.yml](.github/workflows/build-exe.yml) runs the tests,
builds the file with PyInstaller, checks that the launcher and each game open and play, and keeps it
for 30 days. To download it, sign in to GitHub, and then:

1. Open the [successful builds](https://github.com/sedzinfo/pgpuzzles/actions/workflows/build-exe.yml?query=is%3Asuccess)
   and click the newest one.
2. At the bottom of its page, under Artifacts, click Puzzles-windows.
3. Unzip the file you get, Puzzles-windows.zip: it holds Puzzles.exe.

After 30 days the file of a build is gone. Then start a new build with Run workflow on the same page
(this needs write access to the repository), or build the file yourself, as below.

With the [GitHub CLI](https://cli.github.com/), signed in, these lines in PowerShell download the
newest build:

```
$run = gh run list --repo sedzinfo/pgpuzzles --workflow build-exe.yml --status success --limit 1 --json databaseId -q '.[0].databaseId'
gh run download $run --repo sedzinfo/pgpuzzles --name Puzzles-windows --dir "$HOME\Downloads\Puzzles-$run"
```

They unzip Puzzles.exe into a folder named after the build, such as Downloads\Puzzles-51024651334.

`Puzzles.exe` opens the launcher, and `Puzzles.exe pgbridges` opens one game without it.

The executable is not signed, so Windows SmartScreen may warn the first time it runs: choose More
info, then Run anyway. Some antivirus programs also block new unsigned programs they have not seen
before. It is a single file that unpacks itself on start, so the first start can take a few seconds,
and so can each game that the launcher starts.

To build it yourself on Windows, in PowerShell in the top folder:

```
pip install pyinstaller
$levels = Get-ChildItem pgpuzzles\*\levels.txt | ForEach-Object { "--add-data=$($_.FullName);pgpuzzles\$($_.Directory.Name)" }
pyinstaller --onefile --windowed --paths . @levels --name Puzzles pgpuzzles\__main__.py
```

The executable is written to dist\Puzzles.exe.

## Screenshots

<img src="screenshots/dark.png" alt="The launcher in the dark theme: a card for each of the ten games, with the level and the stars of the games that were played, and Liquid Sort chosen" width="49%"> <img src="screenshots/light.png" alt="The launcher in the light theme" width="49%">

The pictures of the games follow your GitHub theme, dark or light. The README of each game shows both.

<table>
  <tr>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pgarrowuntangle"><b>Arrow Untangle</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pgarrowuntangle/screenshots/dark.png">
        <img src="pgpuzzles/pgarrowuntangle/screenshots/light.png" alt="Arrow Untangle: a board of arrows" width="100%">
      </picture>
    </td>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pgblockfall"><b>Blockfall</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pgblockfall/screenshots/dark.png">
        <img src="pgpuzzles/pgblockfall/screenshots/light.png" alt="Blockfall: a game in play, with the held shape, the next shapes and the score at the sides" width="100%">
      </picture>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pgbridges"><b>Bridges</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pgbridges/screenshots/dark.png">
        <img src="pgpuzzles/pgbridges/screenshots/light.png" alt="Bridges: islands joined by bridges, with more bridges still to place" width="100%">
      </picture>
    </td>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pglaser"><b>Laser</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pglaser/screenshots/dark.png">
        <img src="pgpuzzles/pglaser/screenshots/light.png" alt="Laser: red and blue beams across a grid with mirrors, a splitter, walls and dark cells" width="100%">
      </picture>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pgliquidsort"><b>Liquid Sort</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pgliquidsort/screenshots/dark.png">
        <img src="pgpuzzles/pgliquidsort/screenshots/light.png" alt="Liquid Sort: tubes of colored layers, one of them wrapped" width="100%">
      </picture>
    </td>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pgminefield"><b>Minefield</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pgminefield/screenshots/dark.png">
        <img src="pgpuzzles/pgminefield/screenshots/light.png" alt="Minefield: a grid in play, with open numbers and a hint that marks a safe cell" width="100%">
      </picture>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pgnonogram"><b>Nonogram</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pgnonogram/screenshots/dark.png">
        <img src="pgpuzzles/pgnonogram/screenshots/light.png" alt="Nonogram: a level with some cells filled in blue, others marked, and a hint ringed" width="100%">
      </picture>
    </td>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pgpipeconnect"><b>Pipe Connect</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pgpipeconnect/screenshots/dark.png">
        <img src="pgpuzzles/pgpipeconnect/screenshots/light.png" alt="Pipe Connect: a board on which some of the colors are joined by pipes" width="100%">
      </picture>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pgslideout"><b>Slide Out</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pgslideout/screenshots/dark.png">
        <img src="pgpuzzles/pgslideout/screenshots/light.png" alt="Slide Out: a board of blocks with the red key block" width="100%">
      </picture>
    </td>
    <td align="center" valign="top" width="50%"><a href="pgpuzzles/pgslidetiles"><b>Slide Tiles</b></a><br>
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="pgpuzzles/pgslidetiles/screenshots/dark.png">
        <img src="pgpuzzles/pgslidetiles/screenshots/light.png" alt="Slide Tiles: a frame of 4 by 4 numbered tiles in a wash of colors" width="100%">
      </picture>
    </td>
  </tr>
</table>

## Development

Each game is a folder of the package [pgpuzzles](pgpuzzles), with these parts:

- the game itself, such as `pgbridges.py`: the rules in the `Game` class and the window in `App`;
- its tests, such as `test_pgbridges.py`;
- its levels, `levels.txt`, and `make_levels.py`, which makes them (Arrow Untangle makes its levels
  as you play, and Blockfall has none);
- `__main__.py`, so that `python -m pgpuzzles.pgbridges` starts it;
- its README and screenshots.

What the games share is in [helpers.py](pgpuzzles/helpers.py): colors, shapes, fonts, the theme of
the system, the monitor under the mouse pointer, the keys and the saved progress. A fix there reaches
every game. The launcher is [launcher.py](pgpuzzles/launcher.py).

Run all tests in the top folder:

```
python -m unittest
```

The tests of one game, and the level maker of a game, also run with `-m` in the top folder:

```
python -m unittest pgpuzzles.pgbridges.test_pgbridges
python -m pgpuzzles.pgbridges.make_levels
```

To add a game, give it a folder like the others, and list it in `GAMES` in launcher.py and in
`[project.gui-scripts]` in [pyproject.toml](pyproject.toml). Its `levels.txt` goes into the executable
and into an installed copy by itself. The tests of the launcher check that every game folder is listed.

## License

GPL-3: see [LICENSE](LICENSE).

![Stars](https://img.shields.io/github/stars/sedzinfo/pgpuzzles)
![Watchers](https://img.shields.io/github/watchers/sedzinfo/pgpuzzles)
![Repo Size](https://img.shields.io/github/repo-size/sedzinfo/pgpuzzles)
![Open Issues](https://img.shields.io/github/issues/sedzinfo/pgpuzzles)
![Forks](https://img.shields.io/github/forks/sedzinfo/pgpuzzles)
![Last Commit](https://img.shields.io/github/last-commit/sedzinfo/pgpuzzles)
![Contributors](https://img.shields.io/github/contributors/sedzinfo/pgpuzzles)
![License](https://img.shields.io/github/license/sedzinfo/pgpuzzles)
![Workflow Status](https://img.shields.io/github/actions/workflow/status/sedzinfo/pgpuzzles/build-exe.yml)
