# TODO

- The workflow build-exe.yml has not run yet: check its first run after the first push. It packs
  levels.txt into the executable (`--add-data`), as the workflow of pgliquidsort does.
- Not tried on Windows: the .exe, a real mouse in a player's hands and a screen scaled above 100%.
  With Tk's own events, the island a drag starts from keeps its ring until the mouse moves, also under
  the card of a cleared level: check whether a real mouse does that too. On Linux the game was only run
  under Xvfb (a virtual screen), never on a real desktop: play a few levels there once.
- The difficulty of a level is an estimate (`rate_level()` in pgbridges.py): the deep steps plus 5 for
  each guess. It never shows how hard a board feels. Check it against how the levels feel when you
  play them. `HARDEST` and `POWER` in make_levels.py set how fast it rises, and `FEWEST_MOVES` how fast
  the boards get more bridges. The first levels all have difficulty 0: the rules alone solve them.
- The limits for the stars (`STAR_LIMITS` in pgbridges.py) are a first guess: check whether three
  stars are too easy or too hard to get. Every move counts, also a bridge that you take back, so a
  double bridge costs two moves and the fewest moves are the bridges of the solution.
- A hint says "not in the solution" for a bridge that is too many, also when only the second bridge of a
  double one is. A click removes both bridges of a link then.
- When the rules alone and one deep step at a time are not enough, a hint comes from the one solution
  and not from a proof. Only the levels with a guess in their difficulty can do that.
- An island never gets more bridges than its number: the drag is refused and the message says why.
  Some players may want to build first and count later: check how it feels.
- R and the arrow keys act at once, also in the middle of a level, and the moves made so far are lost.
- make_levels.py takes 6 to 9 minutes with 3 workers on a busy machine (`TRIES` boards for each level).
  Fewer tries make it faster, but the hardest levels then get fewer boards to choose from.
- The helpers are copies of pgliquidsort at commit 17593dc, so that a later fix there can be copied
  over: the themes and the Dark mode switch, `get_system_theme()`, `enable_dpi_awareness()`,
  `set_title_bar()`, `get_monitor()`, `get_key()`, `pick_font_family()`, `create_round_rect()`,
  `create_star()`, `mix_color()`, the Controls card, the layout of the window and
  `run_smoke_test()` (this one changed to play with drags).
- `load_progress()` here is newer than the copy in pgliquidsort (since 21/12): it drops a level or stars
  of the wrong type, so that a damaged file can't stop the start. Copy it back to the other games.
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The TODO.md files of the older games already list fixes that were made
  only in pgliquidsort, so the copies drift apart. The idea: one script that copies these helpers
  from one source into every pg* game, so that each game stays a single file. Not done yet.
- The screenshots in screenshots/ show a level that was played by a script, not by hand.
