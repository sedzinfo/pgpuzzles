# TODO

- T, G, R, P and C do nothing while the Greek keyboard layout is active. `get_key()` in
  pgliquidsort solves this on Windows.
- Keep a high score, the chosen theme and the landing guide setting between games (for example
  in a small JSON file next to the game).
- A piece locks as soon as it can't fall: there is no lock delay to slide it at the last moment.
- Ten games each keep their own copy of the same helpers: pgarrowuntangle, pgblockfall,
  pgliquidsort, pgpipeconnect and the six new ones (pgslideout, pgnonogram, pgbridges, pglaser,
  pgminefield, pgslidetiles). The new ones copied them from pgliquidsort at commit 17593dc. Here toggle_theme() differs from pgliquidsort's, and get_key() and load_progress() are missing.
  The TODO.md files of the older games already list fixes that were made only in pgliquidsort, so
  the copies drift apart. The idea: one script that copies these helpers from one source into every
  pg* game, so that each game stays a single file. Not done yet.
