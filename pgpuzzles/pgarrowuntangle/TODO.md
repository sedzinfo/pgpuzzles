# TODO

- A click on the Dark mode switch also counts as a click on the board: it opens the next level when
  one is cleared, and starts the level again when the lives are out. `on_click()` should call
  `toggle_theme()` itself, without the `<Button-1>` binding on the switch, as in pgliquidsort.
- T, R and H do nothing while the Greek keyboard layout is active. `get_key()` in pgliquidsort
  solves this on Windows.
- Keep the level reached and the chosen theme between games (for example in a small JSON file
  next to the game). Now every start begins at level 1.
- The difficulty of a board is an estimate (`compute_effort()` in pgarrowuntangle.py): check it
  against how hard the levels feel when you play them.
- The difficulty stops rising at level 20, because a 14 × 14 board hardly gets any harder. Larger
  boards would need a larger window or smaller cells.
- The hard boards are about 25 to 30% empty: the cells in front of the heads have to stay clear,
  and no arrow fits in some of the other gaps.
