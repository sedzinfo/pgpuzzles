# TODO

- READMEs of the ten games: they say to start the game with `python -m`, but Ubuntu has no `python`.
  Add `python3 -m` for Linux, as the main README does under Usage.
- README, Installation: `pip install git+https://...` needs git, which a new Windows PC doesn't have:
  pip stops with "Cannot find command 'git'". Name git in step 1, or give the link that works without
  it: `pip install https://github.com/sedzinfo/pgpuzzles/archive/refs/heads/main.zip`.
- On Ubuntu 26.04 the tests print `invalid command name "...animate"` once, though all of them pass: a
  window seems to close while an animation is still planned.
