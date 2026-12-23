"""Makes the levels of Slide Tiles and writes them to levels.txt.

The fewest moves of a level are exact. The 3x3 boards come from a breadth-first search over all
181,440 positions, which gives the fewest moves of every one of them. The 4x4 boards are scrambled
at random and solved by solve(), an IDA* search with the Manhattan distance and the linear
conflict, until one needs just as many moves as the level aims for. Each level aims for more moves
than the one before. The same SEED always gives the same levels.

Run it with `nice -n 10 python -m pgpuzzles.pgslidetiles.make_levels` in the top folder of the
repository. On Windows, run `python -m pgpuzzles.pgslidetiles.make_levels`, without
`nice -n 10`. It uses WORKERS processes and takes a few minutes.
"""

import random
from concurrent.futures import ProcessPoolExecutor

from pgpuzzles.pgslidetiles.pgslidetiles import LEVELS_FILE, TooHard, get_goal, get_neighbors, solve, swap_gap

SEED = 0
LEVELS = 100
# The machine may be shared: use at most this many processes.
WORKERS = 3

# The first levels are boards of 3x3 tiles, the others of 4x4. The fewest moves rise from one level
# to the next, from the first of these numbers to the last, over the levels of one size.
SMALL_LEVELS = 40
SMALL_FEWEST = (3, 22)
LARGE_FEWEST = (23, 44)

# The search for the fewest moves of a 4x4 board gives up after this many positions.
MOST_POSITIONS = 3_000_000

HEADER = """\
# The levels of Slide Tiles, made by make_levels.py. Each line is a level:
#
#   the fewest moves that clear it, its tiles, and one way to clear it in that many moves
#
# The tiles are written row by row from the top left, a digit or letter for each cell in base 16:
# 1 to 9 and a to f are the tiles, and 0 is the gap. The levels with 9 cells have 3 rows of
# 3 tiles, those with 16 cells have 4 rows of 4. The tiles are in order when they read
# 123456780 or 123456789abcdef0.
#
# The way to clear the level is the tiles to slide one after the other, written the same way. A
# tile slides into the gap beside it. A click that slides several tiles counts a move for each.
# The levels get harder one after the other: the fewest moves never fall.
"""


def make_small_boards():
    """Returns, for the positions of a board of 3x3, the fewest moves, from a breadth-first search
    that starts at the end and slides tiles back. It also returns the last tile slid on the way
    back, which is the first one to slide on the way to the end."""
    goal = get_goal(3)
    fewest, first = {goal: 0}, {}
    queue = [goal]
    for position in queue:
        for cell in get_neighbors(3)[position.index(0)]:
            tile = position[cell]
            after = swap_gap(position, tile)
            if after not in fewest:
                fewest[after] = fewest[position] + 1
                first[after] = tile
                queue.append(after)
    return fewest, first


def get_aim(level):
    """Returns the fewest moves that a level aims for."""
    if level <= SMALL_LEVELS:
        first, last = SMALL_FEWEST
        return round(first + (last - first) * (level - 1) / (SMALL_LEVELS - 1))
    first, last = LARGE_FEWEST
    return round(first + (last - first) * (level - SMALL_LEVELS - 1) / (LEVELS - SMALL_LEVELS - 1))


def scramble(size, length, rng):
    """Returns the position after sliding tiles at random from the end, never straight back."""
    tiles, last = get_goal(size), None
    for _ in range(length):
        gap = tiles.index(0)
        cell = rng.choice([cell for cell in get_neighbors(size)[gap] if cell != last])
        last = gap
        tiles = swap_gap(tiles, tiles[cell])
    return tiles


def make_large_board(level):
    """Returns a board of 4x4 and its way to the end, with just as many moves as the level aims for."""
    rng = random.Random(f"{SEED}:{level}")
    aim = get_aim(level)
    while True:
        # A scramble is rarely as long as the way to the end, so it is a bit longer than the aim.
        tiles = scramble(4, round(aim * 1.1) + rng.randint(0, 12), rng)
        try:
            way = solve(tiles, MOST_POSITIONS)
        except TooHard:
            continue
        if len(way) == aim:
            return tiles, way


def write_level(tiles, way):
    """Returns the line of a board in levels.txt."""
    return f"{len(way)} {''.join(f'{tile:x}' for tile in tiles)} {''.join(f'{tile:x}' for tile in way)}"


def main():
    fewest, first = make_small_boards()
    rng = random.Random(SEED)
    lines, used = [], set()
    for level in range(1, SMALL_LEVELS + 1):
        aim = get_aim(level)
        position = rng.choice(sorted(p for p, count in fewest.items() if count == aim and p not in used))
        used.add(position)
        way, after = [], position
        while after != get_goal(3):
            way.append(first[after])
            after = swap_gap(after, first[after])
        lines.append(write_level(position, way))
    with ProcessPoolExecutor(WORKERS) as pool:
        boards = list(pool.map(make_large_board, range(SMALL_LEVELS + 1, LEVELS + 1)))
    lines += [write_level(tiles, way) for tiles, way in boards]
    with LEVELS_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join([HEADER, *lines, ""]))
    print(f"Wrote {len(lines)} levels to {LEVELS_FILE.name}.")


if __name__ == "__main__":
    main()
