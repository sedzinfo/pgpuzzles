"""Makes the levels of Bridges and writes them to levels.txt.

It grows many random boards, keeps those that have exactly one solution, measures how hard each of
them is, and picks one for every level, so that each level is at least as hard as the one before.
The same SEED always gives the same levels.

Run it with `nice -n 10 python -m pgpuzzles.pgbridges.make_levels` in the top folder of the
repository. On Windows, run `python -m pgpuzzles.pgbridges.make_levels`, without
`nice -n 10`. It uses WORKERS processes and takes a few minutes.
"""

import random
import time
from concurrent.futures import ProcessPoolExecutor

from pgpuzzles.pgbridges.pgbridges import (
    DIRECTIONS, LEVELS_FILE, MOST_COLUMNS, MOST_ROWS, find_solutions, make_net, rate_level,
)

SEED = 0
LEVELS = 100
WORKERS = 3

# The boards grow from FIRST_SIZE to LAST_SIZE, columns and rows. The share of the cells that hold
# islands is drawn from a range that rises from the first of these numbers to the second, and is
# 0.1 wide.
FIRST_SIZE = (7, 7)
LAST_SIZE = (MOST_COLUMNS, MOST_ROWS)
DENSITY = (0.12, 0.3)

# The fewest moves of the first level and of the last one aim at these numbers.
FEWEST_MOVES = (8, 50)

# Boards tried for each level. A level that gets none hard enough, because a level is never easier
# than the one before, gets TRIES more, up to ROUNDS times.
TRIES = 1500
ROUNDS = 3

# The last level aims for this difficulty. The others rise toward it, slowly at first.
HARDEST = 25
POWER = 1.3

# What the repair of a board that has more than one solution may add at most.
REPAIRS = 6

HEADER = """\
# The levels of Bridges, made by make_levels.py. Each line is a level:
#
#   the fewest moves that clear it, its difficulty, and its board
#
# A move is one drag that builds a bridge, or one click or third drag that removes the bridges of a
# link, so a double bridge takes two moves to build and one to remove. The difficulty is a number from the solver: how many steps need deeper reasoning
# (trying one bridge to see that it leads nowhere) plus 5 for each guess it needs. It is an estimate.
#
# The board is its rows, joined by /. A . is empty water, and a digit from 1 to 8 is an island with
# that many bridges. Every level has exactly one solution.
"""


def get_size(level):
    """Returns the columns and rows of the board of a level."""
    share = ((level - 1) / (LEVELS - 1)) ** 0.8
    return tuple(round(first + (last - first) * share) for first, last in zip(FIRST_SIZE, LAST_SIZE))


def get_aim(level):
    """Returns the difficulty that a level aims for."""
    return HARDEST * ((level - 1) / (LEVELS - 1)) ** POWER


def get_moves(level):
    """Returns the fewest moves that a level aims for."""
    return FEWEST_MOVES[0] + (FEWEST_MOVES[1] - FEWEST_MOVES[0]) * ((level - 1) / (LEVELS - 1)) ** 0.8


def get_distance(level, board):
    """Returns how far a board is from the moves and the size that a level aims for."""
    _, moves, key = board
    rows = key.split("/")
    width, height = get_size(level)
    return abs(moves - get_moves(level)) + 4 * (max(0, width - len(rows[0])) + max(0, height - len(rows)))


def grow_bridges(rng, width, height, count, double):
    """Returns the bridges of a connected board of about count islands, as a dictionary from a pair
    of cells to 1 or 2.

    The board grows like a tree. A new island is put some cells away from an old one, along a
    straight line of free cells, and a bridge is built between them. double is the chance that the
    bridge is a double one.
    """
    islands = [(rng.randrange(width), rng.randrange(height))]
    taken = set(islands)
    bridges = {}
    for _ in range(count * 30):
        if len(islands) >= count:
            break
        x, y = rng.choice(islands)
        dx, dy = rng.choice(DIRECTIONS)
        # How many cells in a row are free from this island on.
        run = 0
        while 0 <= x + dx * (run + 1) < width and 0 <= y + dy * (run + 1) < height and (
            (x + dx * (run + 1), y + dy * (run + 1)) not in taken
        ):
            run += 1
        if run < 2:
            continue
        n = rng.randint(2, run)
        cell = (x + dx * n, y + dy * n)
        # No island right beside the new one, except the one it is joined to.
        beside = {(cell[0] + ex, cell[1] + ey) for ex, ey in DIRECTIONS} - {(x, y)}
        if any(other in islands for other in beside):
            continue
        islands.append(cell)
        taken.update((x + dx * step, y + dy * step) for step in range(n + 1))
        bridges[(x, y), cell] = 2 if rng.random() < double else 1
    return bridges


def make_board(rng, width, height, count, double, extra):
    """Returns the islands (x, y, number) of a board, the net they make and the bridges built
    between them as the number of bridges of each link.

    After the tree, each pair of islands that see each other gets a bridge with the chance extra, if
    it crosses no bridge there.
    """
    bridges = grow_bridges(rng, width, height, count, double)
    cells = sorted({cell for pair in bridges for cell in pair}, key=lambda cell: (cell[1], cell[0]))
    net = make_net(tuple((x, y, 1) for x, y in cells))
    counts = [0] * len(net.ends)
    for link, (a, b) in enumerate(net.ends):
        counts[link] = bridges.get((cells[a], cells[b]), bridges.get((cells[b], cells[a]), 0))
    for link in range(len(counts)):
        if not counts[link] and rng.random() < extra and not any(counts[other] for other in net.crossing[link]):
            counts[link] = rng.choice((1, 1, 2))
    return cells, counts


def get_numbers(cells, counts):
    """Returns the islands (x, y, number) of cells joined by counts bridges."""
    net = make_net(tuple((x, y, 1) for x, y in cells))
    numbers = [0] * len(cells)
    for link, (a, b) in enumerate(net.ends):
        numbers[a] += counts[link]
        numbers[b] += counts[link]
    return tuple((x, y, n) for (x, y), n in zip(cells, numbers))


def repair_board(rng, cells, counts):
    """Adds bridges to a board until it has one solution. Returns the islands and the bridges, or
    None if it still has more after REPAIRS bridges.

    A bridge that the intended solution lacks, in a place where another solution lacks one too,
    changes the numbers so that the other solution no longer fits.
    """
    counts = list(counts)
    for _ in range(REPAIRS + 1):
        islands = get_numbers(cells, counts)
        net = make_net(islands)
        found = find_solutions(net, 2)
        if len(found) == 1:
            return islands, counts
        other = next(solution for solution in found if list(solution) != counts)
        options = [
            link for link, count in enumerate(counts)
            if not count and not other[link] and not any(counts[crossed] for crossed in net.crossing[link])
            and net.need[net.ends[link][0]] < 8 and net.need[net.ends[link][1]] < 8
        ]
        if not options:
            return None
        counts[rng.choice(options)] = 1
    return None


def make_candidate(job):
    """Makes one board for a level. Returns a tuple of its difficulty, fewest moves and board, or None
    if it has not got exactly one solution."""
    level, number = job
    rng = random.Random(f"{SEED}-{level}-{number}")
    width, height = get_size(level)
    # Boards are a little smaller than the most for the level, now and then.
    width, height = (max(FIRST_SIZE[0], width - rng.randint(0, 1)), max(FIRST_SIZE[1], height - rng.randint(0, 1)))
    low = DENSITY[0] + (DENSITY[1] - DENSITY[0]) * (level - 1) / (LEVELS - 1)
    count = max(4, round(width * height * rng.uniform(low, low + 0.1)))
    # Few double bridges make a board harder.
    double = rng.choice((0, 0, 0.04, 0.1, 0.2, 0.35, 0.5))
    cells, counts = make_board(rng, width, height, count, double, rng.uniform(0, 0.3))
    if len(cells) < 4:
        return None
    repaired = repair_board(rng, cells, counts)
    if repaired is None:
        return None
    islands, counts = repaired
    rating = rate_level(make_net(islands))
    if rating.solution != tuple(counts):
        return None
    # The board is cut to the islands: empty rows and columns around them are of no use.
    left, top = min(x for x, _, _ in islands), min(y for _, y, _ in islands)
    columns, rows = max(x for x, _, _ in islands) - left + 1, max(y for _, y, _ in islands) - top + 1
    board = [["."] * columns for _ in range(rows)]
    for x, y, n in islands:
        board[y - top][x - left] = str(n)
    return rating.deep + 5 * rating.guesses, sum(counts), "/".join("".join(row) for row in board)


def make_pool(pool, level, first):
    """Returns the boards made for a level from candidate number first on, TRIES of them tried."""
    jobs = [(level, number) for number in range(first, first + TRIES)]
    return [board for board in pool.map(make_candidate, jobs, chunksize=20) if board]


def pick_boards():
    """Returns the board of each level: the candidate closest to the difficulty the level aims for,
    among those that are not easier than the level before."""
    picked, used, before = [], set(), 0
    with ProcessPoolExecutor(WORKERS) as pool:
        for level in range(1, LEVELS + 1):
            candidates = []
            for round_ in range(ROUNDS):
                candidates += make_pool(pool, level, round_ * TRIES)
                candidates = [board for board in candidates if board[0] >= before and board[2] not in used]
                if candidates:
                    break
            if not candidates:
                raise SystemExit(f"Level {level}: no board that is not easier than difficulty {before}.")
            aim = get_aim(level)
            # Of boards equally close, the one that comes nearest to the moves and the size that the level
            # aims for.
            board = min(candidates, key=lambda board: (abs(board[0] - aim), get_distance(level, board), board[2]))
            picked.append(board)
            used.add(board[2])
            before = board[0]
            print(f"level {level:3d}  {get_size(level)}  aim {aim:5.1f}  difficulty {board[0]:3d}  moves {board[1]}", flush=True)
    return picked


def main():
    started = time.time()
    lines = [f"{moves} {difficulty:.2f} {key}" for difficulty, moves, key in pick_boards()]
    with LEVELS_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.write(HEADER + "\n" + "\n".join(lines) + "\n")
    print(f"Wrote {len(lines)} levels to {LEVELS_FILE.name} in {time.time() - started:.0f} seconds.")


if __name__ == "__main__":
    main()
