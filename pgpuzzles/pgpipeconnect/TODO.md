# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push.
- On Linux the window has been checked only for its size and place, on a desktop of four
  monitors: play a level there once.
- The difficulty of a level is an estimate (`compute_difficulty()` in make_levels.py): check it
  against how hard the levels feel when you play them. `HARDEST` and `POWER` set how fast it rises,
  and `LAST_LEVELS` how fast the boards grow.
- The limits for the stars (`STAR_LIMITS` in pgpipeconnect.py) are a first guess: check whether three
  stars are too easy or too hard to get.
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The new ones copied them from pgliquidsort at commit 17593dc. The helpers here are still the same as pgliquidsort's, and load_progress() has the newer copy since 21/12. There is no E key here.
  The TODO.md files of the older games already list fixes that were made only in pgliquidsort, so
  the copies drift apart. The idea: one script that copies these helpers from one source into every
  pg* game, so that each game stays a single file. Not done yet.
