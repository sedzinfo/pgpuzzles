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
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The new ones copied them from pgliquidsort at commit 17593dc. load_progress() and the E question (cancel_erase()) were brought in line with the six new games on 21/12.
  The TODO.md files of the older games already list fixes that were made only in pgliquidsort, so
  the copies drift apart. The idea: one script that copies these helpers from one source into every
  pg* game, so that each game stays a single file. Not done yet.
