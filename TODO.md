# TODO

## pgpuzzles

- Archive the ten old repositories (pgarrowuntangle, pgblockfall, pgbridges, pglaser, pgliquidsort,
  pgminefield, pgnonogram, pgpipeconnect, pgslideout, pgslidetiles), with a line in each README that
  points to pgpuzzles, which is on GitHub since 2026-12-22.
- The launcher was tried only on Windows 11: try it on Linux and macOS on a real desktop.
- Run `.\build_exe.ps1 -SmokeTest` on a Windows PC, in Windows PowerShell 5.1 and in PowerShell 7,
  and check the first run of the build workflow that builds with build_exe.ps1.
- On Linux, 7 tests of `TestWindow` in test_launcher.py fail with "'FakeProcess' object does not
  support the context manager protocol": they replace `subprocess.Popen` with `FakeProcess`, and on
  Linux `get_monitor()` in helpers.py runs xrandr with `subprocess.run()`, which uses `Popen` in a
  `with`. Give `FakeProcess` `__enter__` and `__exit__`, or patch `get_monitor()` in these tests. On
  Windows `get_monitor()` starts no program, so the build workflow doesn't see it.
- helpers.py holds the helper functions, but the games still copy the rest of the window code:
  `THEMES` and the Dark mode switch, the Controls card, the E question (`cancel_erase()`), `main()`,
  the shape of `run_smoke_test()` and the `App` methods `apply_theme()`, `toggle_theme()` and
  `remember()`. A shared base class in helpers.py could hold them, so that a fix reaches every game.
- The tests of `get_key()`, `load_progress()` and `mix_color()` are repeated in the tests of several
  games. A test_helpers.py could test them once.
- The command for make_levels.py, in the READMEs and docstrings of several games, starts with
  `nice -n 10`, which PowerShell and cmd don't have. Say that on Windows it runs without `nice`.
- Arrow Untangle and Blockfall save nothing yet (see their sections). When they do, save in a file in
  the home folder, as the other games do, and teach `get_progress()` in launcher.py to show it.

## pgarrowuntangle

- Keep the level reached and the chosen theme between games (for example in a small JSON file
  next to the game). Now every start begins at level 1.
- The difficulty of a board is an estimate (`compute_effort()` in pgarrowuntangle.py): check it
  against how hard the levels feel when you play them.
- The difficulty stops rising at level 20, because a 14 × 14 board hardly gets any harder. Larger
  boards would need a larger window or smaller cells.
- The hard boards are about 25 to 30% empty: the cells in front of the heads have to stay clear,
  and no arrow fits in some of the other gaps.
- A file next to the game is the wrong place to save in now: an installed copy keeps the game in
  site-packages, and Puzzles.exe in a folder that it removes when it closes. The other games save
  in a file in the home folder (`PROGRESS_FILE`) and read it with `load_progress()` from
  helpers.py. The launcher would still not show the level of this game: `get_progress()` in
  launcher.py shows it only for games with a levels.txt.

## pgblockfall

- Keep a high score, the chosen theme and the landing guide setting between games (for example
  in a small JSON file next to the game).
- A piece locks as soon as it can't fall: there is no lock delay to slide it at the last moment.
- The screenshots show the title bar of the window, and those of the other games don't, so they
  stand out a little among the pictures of the games in the top README. Take them again without
  it.
- A file next to the game is the wrong place to save in now: an installed copy keeps the game in
  site-packages, and Puzzles.exe in a folder that it removes when it closes. The other games save
  in a file in the home folder (`PROGRESS_FILE`) and read it with `load_progress()` from
  helpers.py.

## pgbridges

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
- pgbridges.py still holds copies of these parts of pgliquidsort at commit 17593dc (271a869 in
  pgpuzzles), so that a later fix there can be copied over: the themes and the Dark mode switch, the
  Controls card, the layout of the window and `run_smoke_test()` (this one changed to play with drags).
- The screenshots, screenshots/pgbridges-dark.png and pgbridges-light.png, show a level that was
  played by a script, not by hand.

## pglaser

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
- pglaser.py still holds copies of these parts of pgliquidsort (commit 17593dc, 271a869 in
  pgpuzzles): the themes and the Dark mode switch, the Controls card, the star limits and
  run_smoke_test(). A later fix there can be copied over.
- A target that a beam of the wrong color reaches stays dark and shows a small cross in that color
  (21/12). On Windows it reads in both themes, with the letters on and off, in a window of 1424 by
  1009 pixels and in one of 769 by 545 (cells of 59 pixels, as on a small laptop). But it is small,
  about a fifth of a cell, and easy to miss at a glance. A bigger cross is your call.

## pgliquidsort

- On Linux the window has been checked only for its size and place, on a desktop of four
  monitors: play a level there once.
- The difficulty of a level is an estimate (`compute_difficulty()` in make_levels.py): check it
  against how hard the levels feel when you play them. `HARDEST` and the power in `pick_boards()`
  set how fast it rises.
- The limits for the stars (`STAR_LIMITS` in pgliquidsort.py) are a first guess: check whether three
  stars are too easy or too hard to get.
- R and the arrow keys act at once, also in the middle of a level, and the pours made so far are
  lost.
- pgpuzzles/helpers.py holds the helper functions that the games shared, but not the rest of what
  they copied from pgliquidsort at commit 17593dc: `THEMES` and the Dark mode switch, the E question
  (`cancel_erase()`) and the shape of `run_smoke_test()`. `main()` and the `App` methods
  `apply_theme()`, `toggle_theme()` and `remember()` are the same in eight or nine games, so a fix
  to one of them here must still be copied to the others by hand.

## pgminefield

- In Puzzles.exe, the game has been tried on Windows only by its smoke test, in a local build on
  2026-12-22. The game itself was checked on Windows 11 with Python 3.13 on 2026-12-21, by a
  script that sends Tk events: the left and the right click, the Dark mode switch and the dark
  title bar, the letter keys with the Greek layout, a level played to the end and a mine hit.
  Nobody has played it yet with a real mouse and keyboard: do that, and say how the cells feel.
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
- The themes and the Dark mode switch (`THEMES`) and the shape of `run_smoke_test()` and `main()`
  in pgminefield.py are still copies of pgliquidsort at commit 17593dc, so that a later fix there
  can be copied over. The `THEMES` have colors of their own for the cells. `App` has the same
  layout as pgliquidsort's, with the Controls card and the theme switch. The other helpers now
  come from pgpuzzles/helpers.py.
- The command for make_levels.py, in the README and in its docstring, starts with `nice -n 10`,
  which PowerShell and cmd don't have. Say that on Windows it runs without `nice`.

## pgnonogram

- The .exe has not been tried yet. The game runs on Windows 11 from Python (checked 21/12), but
  only at 100% scaling on a 2560 × 1440 screen: try it once at 125% or 150%.
- On Linux the window has been checked only under Xvfb, never on a real desktop: play a level
  there once, and check the drag with a real mouse, and the right button on a Mac (button 2).
- The difficulty of a level is an estimate (`compute_difficulty()` in make_levels.py): check it
  against how hard the levels feel when you play them. The weights (1 for a step, 2 more for a hard
  one, 5 for a pass) are a first guess. Level 46 (Big anchor) needs 8 passes and is much harder than
  level 45: a picture to ease or move.
- Some pictures are rough: the lines of a picture were changed by a few cells until logic solved
  it (see `PICTURES` in make_levels.py), so the Owl looks like a mask, and the Seagull and the
  Starfish are hard to tell. Look at them while you play and redraw what you don't like. Run
  `python -m pgpuzzles.pgnonogram.make_levels` and
  `python -m unittest pgpuzzles.pgnonogram.test_pgnonogram` in the top folder after a change.
- The largest board is 15 × 15, with cells of about 29 pixels at 100% size. A larger one would need
  smaller cells or a larger window.
- Mistakes are free and only hints cost stars (`STARS` in pgnonogram.py): check whether three stars
  are then too easy to keep. A cheap option for more of a challenge would be to count wrong cells
  that were set right by a hint, or the time.
- The hint sets the first cell that a line decides, rows first, which is not always the easiest one
  to find. It could pick the line with the most to give.
- A line that is right does not mark its empty cells by itself.
- pyflakes finds that the local variable `u` in pgnonogram.py (in `App.draw_static()`) is
  never used. Decide whether to take it out.
- R and the arrow keys act at once, also in the middle of a level, and the cells so far are lost.
- The themes, the Dark mode switch, the Controls card and run_smoke_test() follow pgliquidsort at
  commit 271a869, but changed for this game. A later fix there can be copied over from that commit
  on.
- Since 21/12 a second mouse button during a stroke is ignored, and E on a cleared level shows its
  question. On Windows both work in the real window with Tk's own events, as do the drag and the
  right button, but no one has tried them with a real mouse yet: try them once.
- The Greek keyboard layout was tried only by calling the key handler with the keycodes that
  Windows sends (21/12): press T, M, E and H once with the Greek layout on.

## pgpipeconnect

- On Linux the window has been checked only for its size and place, on a desktop of four
  monitors: play a level there once.
- The difficulty of a level is an estimate (`compute_difficulty()` in make_levels.py): check it
  against how hard the levels feel when you play them. `HARDEST` and `POWER` set how fast it rises,
  and `LAST_LEVELS` how fast the boards grow.
- The limits for the stars (`STAR_LIMITS` in pgpipeconnect.py) are a first guess: check whether three
  stars are too easy or too hard to get.

## pgslideout

- On Windows 11 (2560 × 1440 at 100%) the window was checked on 21/12 in both themes, by code
  that sends Tk events: the layout, also of a 7 × 7 board, the drag, a click and the arrow keys,
  the Dark mode switch, E, the title bar and a level played to the end with H. Still untested:
  other scalings (125%, 150%), and the letter keys with the Greek layout really on (the check
  called the key handler as Windows would).
- On Linux the window has been checked only under Xvfb. On both systems, play a few levels with a
  real mouse: the drag, and the arrow keys after a click, have been tried only by code that sends
  events.
- While the key block slides out (half a second) it is drawn over the frame of the card up to the
  edge of the window, and then it is gone at once (since 21/12 it isn't drawn after its way out).
  A smoother way out, such as a shorter slide or a fade, is not done: check how it looks.
- The themes and the Dark mode switch, the window scaling in App and run_smoke_test() are copies of
  pgliquidsort at commit 271a869 (17593dc in its old repository). A later fix there can be copied
  over from that commit.
- The levels rise from 2 to 47 moves, as high as the search of 21/12 found in 20 minutes on 3
  processes (plain 6 × 6: 42, with a wall: 38, 7 × 7: 47). A set of blocks gives at most two levels
  (`MOST_TIMES` in make_levels.py). Harder boards exist: a longer search, with more `RUNS` and
  `STEPS`, may find more. Stars saved for the old levels stay with their numbers, on other boards.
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
- Since 21/12 a drag or a click ends a run of arrow keys: a drag and then an arrow press the same
  way count 2 moves, and so do an arrow, a click elsewhere, a click back and an arrow. A click on
  the Dark mode switch doesn't end the run, as the T key doesn't (also 21/12). This was
  tried only by code that sends events: check it with a real mouse. The test for a click on the
  Dark mode switch can't make a real hover either.
- Since the move into pgpuzzles, `python -m pgpuzzles.pgslideout.make_levels` has run for 3 minutes
  only. Its worker processes started without errors, and a smaller run of 30 levels wrote the same
  levels as the code before the move. Run it once in full (about 20 minutes) and check that
  levels.txt stays the same.
- The docstring of make_levels.py says it takes a few minutes, but the README says about 20
  minutes, as long as the search of 21/12 took. The docstring also says processors where it means
  processes (`WORKERS`).
- pyflakes finds two names that are never used: the local variable `u` in `App.draw_static()` in
  pgslideout.py, and `sys`, which test_pgslideout.py imports. Decide whether to take them out.

## pgslidetiles

- The themes and the Dark mode switch, the Controls card and run_smoke_test() (changed to play this
  game) are copies of pgliquidsort at commit 271a869 (17593dc in its old repository). A later fix in
  pgliquidsort can be copied over from there.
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
- pyflakes finds that test_pgslidetiles.py imports `make_route` but never uses it. Decide whether
  to take it out.
