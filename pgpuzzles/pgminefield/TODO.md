# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push. It packs
  levels.txt into the executable (`--add-data`), as the one of pgliquidsort does.
- The .exe has not been tried on Windows. The game itself was checked on Windows 11 with Python
  3.13 on 2026-12-21, by a script that sends Tk events: the left and the right click, the Dark mode
  switch and the dark title bar, the letter keys with the Greek layout, a level played to the end
  and a mine hit. Nobody has played it yet with a real mouse and keyboard: do that, and say how
  the cells feel.
- On a 2560 × 1440 screen at 125%, the cells of the 22 × 14 grid are 44 pixels and the window fits
  with nothing cut off. At the base size of the window they are 30 pixels: check them on a smaller
  screen at 100%.
- The middle button flags too on Windows and Linux, because `<Button-2>` is bound for the right
  click of macOS. Keep it, or bind `<Button-2>` only on macOS.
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
