# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push. It packs
  levels.txt into the executable (`--add-data`), as pgliquidsort's does. The .exe has not been
  tried yet. The game runs on Windows 11 from Python (checked 21/12), but only at 100% scaling on
  a 2560 × 1440 screen: try it once at 125% or 150%.
- On Linux the window has been checked only under Xvfb, never on a real desktop: play a level
  there once, and check the drag with a real mouse, and the right button on a Mac (button 2).
- The difficulty of a level is an estimate (`compute_difficulty()` in make_levels.py): check it
  against how hard the levels feel when you play them. The weights (1 for a step, 2 more for a hard
  one, 5 for a pass) are a first guess. Level 46 (Big anchor) needs 8 passes and is much harder than
  level 45: a picture to ease or move.
- Some pictures are rough: the lines of a picture were changed by a few cells until logic solved
  it (see `PICTURES` in make_levels.py), so the Owl looks like a mask, and the Seagull and the
  Starfish are hard to tell. Look at them while you play and redraw what you don't like. Run
  `python make_levels.py` and `python -m unittest` after a change.
- The largest board is 15 × 15, with cells of about 29 pixels at 100% size. A larger one would need
  smaller cells or a larger window.
- Mistakes are free and only hints cost stars (`STARS` in pgnonogram.py): check whether three stars
  are then too easy to keep. A cheap option for more of a challenge would be to count wrong cells
  that were set right by a hint, or the time.
- The hint sets the first cell that a line decides, rows first, which is not always the easiest one
  to find. It could pick the line with the most to give.
- A line that is right does not mark its empty cells by itself.
- R and the arrow keys act at once, also in the middle of a level, and the cells so far are lost.
- The helpers are copies of pgliquidsort at commit 17593dc, except load_progress(): it is newer
  than pgliquidsort's (since 21/12) and drops a level or stars of the wrong type. The copies are
  mix_color(), create_round_rect(), create_star(), pick_font_family(), get_system_theme(),
  enable_dpi_awareness(), set_title_bar(), get_monitor() and get_key(). The themes, the Dark mode
  switch, the Controls card and run_smoke_test() follow it too, but changed for this game. A later
  fix there can be copied over from that commit on.
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The helpers copied here are the themes and the Dark mode switch,
  get_system_theme(), enable_dpi_awareness(), set_title_bar(), get_monitor(), get_key(),
  pick_font_family(), create_round_rect(), create_star(), load_progress() and run_smoke_test().
  The TODO.md files of the older games already list fixes that were made only in pgliquidsort, so
  the copies drift apart. The idea: one script that copies these helpers from one source into every
  pg* game, so that each game stays a single file. Not done yet.
- Since 21/12 a second mouse button during a stroke is ignored, and E on a cleared level shows its
  question. On Windows both work in the real window with Tk's own events, as do the drag and the
  right button, but no one has tried them with a real mouse yet: try them once.
- The Greek keyboard layout was tried only by calling the key handler with the keycodes that
  Windows sends (21/12): press T, M, E and H once with the Greek layout on.
