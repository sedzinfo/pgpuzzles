# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push.
- The window has run only on Windows so far: try it once on Linux.
- The difficulty of a level is an estimate (`compute_difficulty()` in make_levels.py): check it
  against how hard the levels feel when you play them. `HARDEST` and `POWER` set how fast it rises,
  and `LAST_LEVELS` how fast the boards grow.
- The limits for the stars (`STAR_LIMITS` in pgpipeconnect.py) are a first guess: check whether three
  stars are too easy or too hard to get.
