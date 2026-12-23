"""Makes the levels of Minefield and writes them to levels.txt.

For each level it deals random boards of the size and density the level aims for, mends them until
the solver clears them from their opening by sure deductions alone, and measures how hard each one is.
Then it picks a board for every level and puts the levels in the order of their difficulty. The same
SEED always gives the same levels.

Run it with `nice -n 10 python -m pgpuzzles.pgminefield.make_levels` in the top folder of the
repository. On Windows, run `python -m pgpuzzles.pgminefield.make_levels`, without
`nice -n 10`. It uses WORKERS processes and takes a few minutes.
"""

import os
import random
from collections import namedtuple
from concurrent.futures import ProcessPoolExecutor

from pgpuzzles.pgminefield.pgminefield import LEVELS_FILE, get_neighbors, solve_board

SEED = 0
LEVELS = 100
WORKERS = 3
# How many boards are made for each level, to pick from.
BOARDS = 40
# Level 1 takes the board this far along from the easiest to the hardest of its boards, and level 100
# the hardest.
FIRST_SHARE = 0.1
# More boards of the size of level 1. A board that its opening clears alone (difficulty 0) would be won
# before the first click: it is left out, and the easiest of these that needs a deduction comes instead.
SPARES = 100

# How often a board that the solver can't clear is mended before it is given up.
MENDS = 300

# The first and the last level: the width and height of the grid, and the share of cells with a mine.
SMALLEST = (5, 5, 0.12)
LARGEST = (22, 14, 0.24)

# What each kind of deduction costs. The difficulty of a board is the sum over all the deductions the
# solver makes to clear it. A single number is cheap; several numbers together cost more, and the
# count of mines left the most.
COSTS = {"single": 1, "pair": 3, "group": 8, "count": 15}

HEADER = """\
# The levels of Minefield, made by make_levels.py. Each line is a level:
#
#   its difficulty, the number of its deductions that need several numbers at once, and its rows
#
# A row is a word with a letter for each cell: . is a cell without a mine, # a mine, and o the cell
# that is open when the level starts. The opening is a 0 and always the same, so it opens its
# neighbors too. Every level can be cleared from it by logic alone.
"""

Board = namedtuple("Board", "difficulty multi width height mines opening")


def get_shape(level):
    """Returns the width, height and number of mines that a level aims for."""
    part = (level - 1) / (LEVELS - 1)
    width, height = (round(a + (b - a) * part) for a, b in zip(SMALLEST[:2], LARGEST[:2]))
    density = SMALLEST[2] + (LARGEST[2] - SMALLEST[2]) * part ** 0.8
    return width, height, max(3, round(width * height * density))


def measure(steps):
    """Returns the difficulty of a board and how many of its deductions need several numbers at once."""
    return sum(COSTS[rule] * count for rule, count in steps.items()), sum(
        count for rule, count in steps.items() if rule != "single"
    )


def make_board(job):
    """Returns a board of this level that logic clears, or None if mending didn't get it there."""
    level, number = job
    rng = random.Random(f"{SEED}:{level}:{number}")
    width, height, count = get_shape(level)
    neighbors = get_neighbors(width, height)
    # The opening is away from the edges, because a 0 there opens a larger cell.
    opening = rng.randrange(1, height - 1) * width + rng.randrange(1, width - 1)
    kept = {opening, *neighbors[opening]}
    free = [cell for cell in range(width * height) if cell not in kept]
    mines = set(rng.sample(free, count))
    result = solve_board(width, height, mines, opening)
    for _ in range(MENDS):
        if result.cleared:
            difficulty, multi = measure(result.steps)
            return Board(difficulty, multi, width, height, frozenset(mines), opening)
        # Move a mine to another cell, and keep the move if fewer cells stay closed than before.
        moved = set(mines)
        moved.remove(rng.choice(sorted(moved)))
        moved.add(rng.choice([cell for cell in free if cell not in moved]))
        other = solve_board(width, height, moved, opening)
        if other.closed <= result.closed:
            mines, result = moved, other
    return None


def pick_boards(boards, spares):
    """Returns the boards sorted by difficulty: for each level one of its boards, the easier the
    earlier the level, from about the easiest at level 1 to the hardest at level 100.

    A pick that its opening clears alone (difficulty 0) is replaced by the easiest of the spares that
    needs a deduction. The other picks don't change, so that the levels already played stay as they are.
    """
    picked = []
    for level in range(1, LEVELS + 1):
        found = sorted(boards[level], key=lambda board: (board.difficulty, board.multi))
        share = FIRST_SHARE + (1 - FIRST_SHARE) * (level - 1) / (LEVELS - 1)
        picked.append(found[round(share * (len(found) - 1))])
    playable = [board for board in picked if board.difficulty > 0]
    easiest = sorted((board for board in spares if board.difficulty > 0), key=lambda board: (board.difficulty, board.multi))
    added = easiest[:LEVELS - len(playable)]
    if len(added) < LEVELS - len(playable):
        raise SystemExit("Too few spares need a deduction: raise SPARES.")
    # The sort keeps the order of equal difficulties, so a spare comes before a pick as hard as it.
    return sorted(added + playable, key=lambda board: board.difficulty)


def write_level(board):
    """Returns the line of a board in levels.txt."""
    rows = []
    for row in range(board.height):
        cells = range(row * board.width, (row + 1) * board.width)
        rows.append("".join("o" if cell == board.opening else "#" if cell in board.mines else "." for cell in cells))
    return " ".join([str(board.difficulty), str(board.multi), *rows])


def main():
    jobs = [(level, number) for level in range(1, LEVELS + 1) for number in range(BOARDS)]
    jobs += [(1, number) for number in range(BOARDS, BOARDS + SPARES)]
    boards = {level: [] for level in range(1, LEVELS + 1)}
    spares = []
    with ProcessPoolExecutor(min(WORKERS, 3, os.cpu_count() or 1)) as pool:
        for (level, number), board in zip(jobs, pool.map(make_board, jobs, chunksize=4)):
            if board is not None:
                (spares if number >= BOARDS else boards[level]).append(board)
    missing = [level for level, found in boards.items() if not found]
    if missing:
        raise SystemExit(f"No board could be cleared for levels {missing}: lower the density or raise MENDS.")
    lines = [write_level(board) for board in pick_boards(boards, spares)]
    with LEVELS_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join([HEADER, *lines, ""]))
    print(f"Wrote {len(lines)} levels to {LEVELS_FILE.name}.")


if __name__ == "__main__":
    main()
