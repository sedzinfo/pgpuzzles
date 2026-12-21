# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push. It packs
  levels.txt into the executable (`--add-data`), as the one of pgliquidsort does. The game has
  not been run on Windows at all (the DPI, title bar and Greek keyboard code is copied from
  pgliquidsort and is untested here).
- On Linux the window has been checked only under Xvfb: play a few levels with a real mouse. The
  drag, and the arrow keys after a click, have been tried only by code that sends events.
- The helpers are copies of pgliquidsort at commit 17593dc: the themes and the Dark mode switch,
  get_system_theme(), enable_dpi_awareness(), set_title_bar(), get_monitor(), get_key(),
  pick_font_family(), mix_color(), create_round_rect(), create_star(), load_progress(), the window
  scaling in App and run_smoke_test(). A later fix there can be copied over from that commit.
  Exception: load_progress() here is newer than pgliquidsort's (since 21/12): it drops a level or
  stars of the wrong type.
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The TODO.md files of the older games already list fixes that were
  made only in pgliquidsort, so the copies drift apart. The idea: one script that copies these
  helpers from one source into every pg* game, so that each game stays a single file. Not done
  yet.
- The levels rise only from 2 to 44 moves, which is as high as the search found in 7 minutes
  (plain 6 × 6: 44, with a wall: 32, 7 × 7: 30). Because of that the last 19 levels are plain 6 × 6
  again, and the twists only fill the middle. Harder boards exist: a longer search, with more
  `RUNS` and `STEPS`, may find more. The 7 × 7 boards are the least searched.
- The curve of the levels (`POWER` and `FIRST_FEWEST` in make_levels.py), the level at which each
  kind starts (`KIND_FROM`), how much newer kinds are preferred (`PREFER`) and how much the first
  levels prefer few blocks (`CALM`) are first guesses: check by playing whether the difficulty
  feels like it rises evenly. The positions that break ties between levels with the same fewest
  moves are an estimate of how hard a board feels, not a measure.
- The limits for the stars (`STAR_LIMITS` in pgslideout.py) are a first guess: check whether
  three stars are too easy or too hard to get. Levels with few moves have little room: at 2
  moves, 3 moves give three stars and 4 give two.
- The arrow keys move a chosen block one cell for each press; Left and Right change the level
  only while no block is chosen. Check whether that feels right, or whether the arrows should
  slide as far as they can.
- A block that is dragged follows the pointer along its line only: if the pointer leaves the board
  while the button is down, the block stays at the last cell it reached.
- The key block always lies across, in the middle of the board (row 3 of 6, row 4 of 7), and the
  exit is always in the right wall.
  A board with the exit elsewhere would need a rotated board in the Game.
- R, the arrow keys and Page Up / Page Down act at once, also in the middle of a level, and the
  moves made so far are lost.
