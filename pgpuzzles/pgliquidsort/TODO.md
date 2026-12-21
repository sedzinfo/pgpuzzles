# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push. It packs
  levels.txt into the executable (`--add-data`), which the workflows of the other games don't do.
- On Linux the window has been checked only for its size and place, on a desktop of four
  monitors: play a level there once.
- The difficulty of a level is an estimate (`compute_difficulty()` in make_levels.py): check it
  against how hard the levels feel when you play them. `HARDEST` and the power in `pick_boards()`
  set how fast it rises.
- The limits for the stars (`STAR_LIMITS` in pgliquidsort.py) are a first guess: check whether three
  stars are too easy or too hard to get.
- R and the arrow keys act at once, also in the middle of a level, and the pours made so far are
  lost.
- The screenshots in screenshots/ show the Controls card without E (Erase progress): take them
  again.
- To fix at home: problems found by a review on 21/12/2026. The rules are in AGENTS.md of the
  repo sedzinfo/sedzinfo on GitHub: read it first. For each fix, add a test that fails on the old
  code, run `python -m unittest` and `python pgliquidsort.py --smoke-test`, and take the item out of this
  file.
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
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The new ones copied them from pgliquidsort at commit 17593dc. The six new games have a newer load_progress() (see above).
  The TODO.md files of the older games already list fixes that were made only in pgliquidsort, so
  the copies drift apart. The idea: one script that copies these helpers from one source into every
  pg* game, so that each game stays a single file. Not done yet.
