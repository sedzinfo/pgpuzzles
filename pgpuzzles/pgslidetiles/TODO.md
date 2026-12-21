# TODO

- The helpers of the window are copies of pgliquidsort at commit 17593dc: the themes and the Dark
  mode switch, get_system_theme(), enable_dpi_awareness(), set_title_bar(), get_monitor(),
  get_key(), pick_font_family(), create_round_rect(), create_star(), mix_color(), load_progress(),
  the Controls card and run_smoke_test() (changed to play this game). A later fix in pgliquidsort
  can be copied over from there. load_progress() here is newer than pgliquidsort's (since 21/12): it
  drops a level or stars of the wrong type.
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The TODO.md files of the older games already list fixes that were
  made only in pgliquidsort, so the copies drift apart. The idea: one script that copies these
  helpers from one source into every pg* game, so that each game stays a single file. Not done yet.
- The workflow build-exe.yml has not run yet: check its first run after the first push, and run
  the .exe on Windows once.
- On 21/12 the game ran on Windows 11 with Python 3.13, on a monitor of 2560 by 1440 at 100%: the
  window is 1307 by 1007 pixels and fits, no text is clipped, and the clicks, the arrow keys,
  PgUp, PgDn, U, R, Esc, the Dark mode switch, E, the hint, the cleared card and the next level
  work in both themes. A script made these events. Still to do: play a level with a real mouse
  and keyboard, switch the Greek layout on for real (the check called the key handler as Windows
  would), and check the window on a monitor at 125% or 150%.
- On Linux the game has only been run under Xvfb, never on a real desktop: play a level there
  once, with the mouse and the arrow keys.
- The difficulty of a level is its fewest moves, which is exact. How hard a level feels is not: a
  board of 4 by 4 needs more moves than one of 3 by 3 to be as hard, and the first 4 by 4 level
  (23 moves) may feel easier than the last 3 by 3 level (22 moves). Check the order by playing.
  `SMALL_LEVELS`, `SMALL_FEWEST` and `LARGE_FEWEST` in make_levels.py set it.
- The limits for the stars (`STAR_LIMITS` in pgslidetiles.py) are a first guess: check whether three
  stars are too easy or too hard to get. A click that slides several tiles counts a move for each
  tile; check that this feels fair.
- There are no boards of 5 by 5. The search for the fewest moves of such a board with the Manhattan
  distance and the linear conflict is far too slow in Python, and levels.txt writes a tile as one
  digit in base 16. A pattern database would be needed.
- The hint is exact only on boards of 3 by 3. On a board of 4 by 4 it follows the stored way while
  you are on it, looks for a short way back to it (at most 30,000 positions), and otherwise
  searches loosely for at most `HINT_SECONDS`. The time was measured on a busy machine: it came
  back within about 0.1 seconds for all positions tried, but a slower computer may need more.
  On a Windows 11 PC (21/12) it took at most 0.14 seconds, 0.04 in the middle, for 18 positions
  6 to 60 random moves off the stored way, on levels 41 to 91.
  If that search runs out of time, the hint leads toward the position nearest to the end.
- make_levels.py takes about three minutes with 3 processes. The levels of 4 by 4 above 44 moves
  would take much longer.
- The 4 by 4 levels in levels.txt were made once with SEED 0; a run again gives the same file.
- R restarts the level at once, also in the middle of a level, and the moves made so far are lost.
