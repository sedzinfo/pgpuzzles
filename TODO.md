# TODO

- pgblockfall, `test_pgblockfall.py`: `close()` cancels the timers of Blockfall by hand after each test.
  The window does this itself (`cancel_timers()` in window.py), and the tests pass without it. To
  decide: delete `close()` and the two lines that call it.
