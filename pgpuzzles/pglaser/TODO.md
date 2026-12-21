# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push. It packs
  levels.txt into the executable (`--add-data`), like the one of pgliquidsort.
- On Windows 11 (21/12) a script clicked and pressed keys in the window, in both themes, with the US
  and the Greek layouts: the layout fits, nothing is clipped, and the mirrors, the Dark mode switch,
  E, the letters, the hints, the cleared card and the next level work. Still untested: play with a
  real mouse and keyboard, the .exe, and Linux on a real desktop (only Xvfb so far).
- The difficulty of a level is an estimate (`solve()` in pglaser.py counts the settings the solver
  tries): check it against how hard the levels feel when you play them. It grows about as fast
  as the number of mirrors, so a level can feel harder than its number, because of its twists.
  `HARDEST`, `POWER` and `NEW_TWISTS` in make_levels.py set how fast it rises and where twists begin.
- The fewest clicks vary from level to level (1 to 13): they depend on how many mirrors the
  scramble turned. Check whether the stars feel fair.
- The limits for the stars (`STAR_LIMITS` in pglaser.py) are a first guess, as in pgliquidsort: check
  whether three stars are too easy or too hard to get. With 1 or 2 fewest clicks, three stars allow
  2 or 3.
- The turn of a mirror is animated, but the beam jumps to its new place at once.
- The helpers copied from pgliquidsort (commit 17593dc) are: the themes and the Dark mode switch,
  get_system_theme(), enable_dpi_awareness(), set_title_bar(), get_monitor(), get_key(),
  pick_font_family(), create_round_rect(), create_star(), mix_color(), get_text_color(),
  the Controls card, the star limits and run_smoke_test(). Since 21/12 get_text_color() is not
  used here (the letter of a laser moved out of its box): keep it or take it out? A later fix there can
  be copied over. load_progress() here is newer than pgliquidsort's (since 21/12): it drops a level
  or stars of the wrong type. The copies of the other games need it too.
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The copies in pglaser are the helpers listed above. The TODO.md files
  of the older games already list fixes that were made only in pgliquidsort, so the copies drift
  apart. The idea: one script that copies these helpers from one source into every pg* game, so
  that each game stays a single file. Not done yet.
- A target that a beam of the wrong color reaches stays dark and shows a small cross in that color
  (21/12). On Windows it reads in both themes, with the letters on and off, in a window of 1424 by
  1009 pixels and in one of 769 by 545 (cells of 59 pixels, as on a small laptop). But it is small,
  about a fifth of a cell, and easy to miss at a glance. A bigger cross is your call.
