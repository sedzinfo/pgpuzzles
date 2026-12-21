# TODO

- Keep the level reached and the chosen theme between games (for example in a small JSON file
  next to the game). Now every start begins at level 1.
- The difficulty of a board is an estimate (`compute_effort()` in pgarrowuntangle.py): check it
  against how hard the levels feel when you play them.
- The difficulty stops rising at level 20, because a 14 × 14 board hardly gets any harder. Larger
  boards would need a larger window or smaller cells.
- The hard boards are about 25 to 30% empty: the cells in front of the heads have to stay clear,
  and no arrow fits in some of the other gaps.
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The new ones copied them from pgliquidsort at commit 17593dc. Here toggle_theme() differs from pgliquidsort's (no saved theme), and load_progress() is missing; get_key() and the switch fix came over on 21/12.
  The TODO.md files of the older games already list fixes that were made only in pgliquidsort, so
  the copies drift apart. The idea: one script that copies these helpers from one source into every
  pg* game, so that each game stays a single file. Not done yet.
