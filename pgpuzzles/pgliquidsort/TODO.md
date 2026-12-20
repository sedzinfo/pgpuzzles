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
