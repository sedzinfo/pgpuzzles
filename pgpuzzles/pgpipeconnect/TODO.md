# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push.
- On Linux the window has been checked only for its size and place, on a desktop of four
  monitors: play a level there once.
- The difficulty of a level is an estimate (`compute_difficulty()` in make_levels.py): check it
  against how hard the levels feel when you play them. `HARDEST` and `POWER` set how fast it rises,
  and `LAST_LEVELS` how fast the boards grow.
- The limits for the stars (`STAR_LIMITS` in pgpipeconnect.py) are a first guess: check whether three
  stars are too easy or too hard to get.
