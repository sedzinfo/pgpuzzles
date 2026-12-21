# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push. It packs
  levels.txt into the executable (`--add-data`), as the one of pgliquidsort does.
- Windows has not been tried: the game, the .exe and the Dark mode switch were only run on Linux,
  under Xvfb. The Greek keyboard layout (`get_key()`) is not tested either.
- The window has been checked only in screenshots under Xvfb, never on a real screen. Play a few
  levels there, with the mouse, including the right click, and check how large the cells feel on
  the 22 × 14 grid.
- The difficulty of a level is an estimate (`COSTS` in make_levels.py): check it against how hard
  the levels feel when you play them. `SMALLEST`, `LARGEST` and `FIRST_SHARE` set how fast it
  rises. The first 25 or so levels need only single numbers.
- The hint takes the first deduction that is of use, the easiest rule first. For a group it
  marks the fewest numbers that prove the cell, which are found by adding numbers around until
  the cell is settled. Check that the marked numbers look right when you play.
- The stars (`STAR_LIMITS`: a mine hit costs one, a second hit another, and each hint one) are a
  first guess. Hits cost both a life and a star, because a level never needs a guess.
- There is no undo, no chording (opening around a number that has its flags) and no counter of the
  time. Add them if playing asks for them.
- R and the arrow keys act at once, also in the middle of a level, and the cells opened so far are
  lost.
- Every start of make_levels.py gives the same levels for the same SEED and the same Python, but
  not across versions of the solver: after changing the solver, run it again and run the tests.
- The helpers in pgminefield.py are copies of pgliquidsort at commit 17593dc, so that a later
  fix there can be copied over: the themes and the Dark mode switch (`THEMES`, `get_system_theme()`,
  `set_title_bar()`), `enable_dpi_awareness()`, `get_monitor()`, `get_key()`, `pick_font_family()`,
  `create_round_rect()`, `create_star()`, `mix_color()`, `load_progress()`, and the shape of
  `run_smoke_test()` and `main()`. The `THEMES` have colors of their own for the cells. `App` has the
  same layout as pgliquidsort's, with the Controls card and the theme switch.
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The helpers copied here are the themes and the Dark mode switch,
  `get_system_theme()`, `enable_dpi_awareness()`, `set_title_bar()`, `get_monitor()`, `get_key()`,
  `pick_font_family()`, `create_round_rect()`, `create_star()`, `load_progress()` and
  `run_smoke_test()`. The TODO.md files of the older games already list fixes that were made only
  in pgliquidsort, so the copies drift apart. The idea: one script that copies these helpers from
  one source into every pg* game, so that each game stays a single file. Not done yet.
- To fix at home: problems found by a review on 21/12/2026. The rules are in AGENTS.md of the
  repo sedzinfo/sedzinfo on GitHub: read it first. For each fix, add a test that fails on the old
  code, run `python -m unittest` and `python pgminefield.py --smoke-test`, and take the item out of this
  file.
- Level 1 is already cleared when it starts. The opening opens every safe cell, so `Game(1).won`
  is True at once: the "cleared" card shows on an untouched board, no star is saved for level 1,
  and the first tip shows under the card. make_levels.py accepts a board that the opening clears
  alone (difficulty 0), and `FIRST_SHARE` picks the easiest board for level 1. Levels 2 and 3 need
  only 2 and 3 single numbers. Fix: in make_levels.py, refuse a board that the opening clears, run
  it again, and add a test that no level is won at its start. Levels 2 to 100 have been played, so
  keep them as they are: `git diff levels.txt` must show only the line of level 1. If a new run
  changes later levels, change only how level 1 is picked, as pglaser's make_levels.py does for its
  levels 2 to 4 (`SAMPLED` and `SALT`).
- A progress file with a value of the wrong type stops the game from starting. load_progress()
  only checks that the file holds a dictionary. A level of 3.0 passes `level in range(...)` and
  then indexes the levels with a float (TypeError). Stars that are a list, a number or null raise
  AttributeError in `self.progress.get("stars", {}).get(...)`. The window never opens until the
  file is deleted by hand. Replace load_progress() with this one, which the six new games have
  since 21/12, so that all copies stay the same:

  ```python
  def load_progress(path):
      """Returns what the game saved in a file, or an empty dictionary if it can't be read.

      A level that is not a whole number, and stars that are not whole numbers from 1 to 3 by level, are
      left out, so that a damaged or hand-edited file can't stop the game from starting.
      """
      try:
          progress = json.loads(path.read_text(encoding="utf-8"))
      except (OSError, ValueError):
          return {}
      if not isinstance(progress, dict):
          return {}
      if type(progress.get("level")) is not int:
          progress.pop("level", None)
      stars = progress.get("stars")
      if not isinstance(stars, dict):
          progress.pop("stars", None)
      else:
          progress["stars"] = {key: value for key, value in stars.items()
                               if key.isdigit() and type(value) is int and 1 <= value <= 3}
      return progress
  ```
- E, T, E erases the progress. The first E shows the question, and the second E erases while the
  message is still that question. T (the theme) and the other keys that only redraw leave the
  question standing. Any key or click other than a second E should take the question back: add
  cancel_erase() and call it at the top of on_key (for every key but E) and of the click handler, as
  pgbridges.py does. Modifier keys alone (Shift, Ctrl) should not count, as in pgslideout.py.
