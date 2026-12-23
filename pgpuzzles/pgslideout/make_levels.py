"""Makes the levels of Slide Out and writes them to levels.txt.

It deals random boards and improves them by small changes, as long as the fewest moves that clear
a board, found by an exact search, do not fall. Then it picks a board for every level, so that each
level is at least as hard as the one before. The same SEED always gives the same levels.

Run it with `nice -n 10 python -m pgpuzzles.pgslideout.make_levels` in the top folder of the
repository. On Windows, run `python -m pgpuzzles.pgslideout.make_levels`, without
`nice -n 10`. It uses WORKERS processes and takes about 20 minutes.
"""

import math
import random
from collections import namedtuple
from concurrent.futures import ProcessPoolExecutor

from pgpuzzles.pgslideout.pgslideout import LEVELS_FILE, Block, get_cells, read_board, solve

SEED = 0
LEVELS = 100

# How many processes search at the same time. The machine may be shared: keep this low.
WORKERS = 3

# The kinds of boards, with their size and number of walls. A new kind comes in at a level, one at
# a time: first plain 6 × 6 boards, then 6 × 6 boards with a wall, then 7 × 7 boards. From then
# on, boards of the newer kinds are preferred, as PREFER says, in moves of difficulty.
KINDS = {"plain": (6, 0), "walls": (6, 1), "large": (7, 0)}
KIND_FROM = {"plain": 1, "walls": 31, "large": 56}
PREFER = {"plain": 0, "walls": 1.5, "large": 3}

# Each kind is searched RUNS times, each run starting from a new board and making STEPS changes.
RUNS = {"plain": 24, "walls": 16, "large": 16}
STEPS = {"plain": 3500, "walls": 3500, "large": 1500}

# A board that the search must follow for more positions than this is left out, so that the hint
# in the game comes back at once: the search visits about 100,000 positions in a second.
MOST_POSITIONS = 15000

# The fewest moves of the first level. The levels after it rise toward the hardest board found,
# slowly at first: the power makes the curve bend.
FIRST_FEWEST = 2
POWER = 1.3

MOST_BLOCKS = 14

# A set of blocks, the same blocks on the same lines and the same walls wherever the blocks start, may
# give at most this many levels. The search walks up and down one set for long, so without this rule
# the last levels would all be one puzzle started from different places.
MOST_TIMES = 2

# The first levels come from random boards with 3 to 6 blocks, which are dealt EASY_BOARDS times
# for each run of the plain kind, without any improving.
EASY_BOARDS = 300

# The first levels prefer boards with few blocks: each block costs CALM moves of difficulty at
# level 1, and the cost falls to nothing at level CALM_LEVELS.
CALM = 0.4
CALM_LEVELS = 50

# The search accepts a board that is a few moves easier now and then, as often as TEMPERATURE says: it
# starts at the first number and cools down to the second, so that it does not get stuck early.
TEMPERATURE = (0.4, 0.05)

HEADER = """\
# The levels of Slide Out, made by make_levels.py. Each line is a level:
#
#   the fewest moves that clear it, the positions the search found, and the board
#
# The board is its rows, one after the other and separated by /. A dot is an empty cell, # is a wall
# that never moves, K is the key block and every other letter is another block. A block that
# covers cells in one row slides along that row, and one that covers cells in one column slides
# along that column. The exit is in the right wall, in the row of the key block.
#
# The levels are in order of their fewest moves and then of the positions found, which is how hard
# they are. The positions are how many different arrangements of the blocks the breadth-first
# search had found when it reached the exit, which is also the work that a hint takes.
"""

Candidate = namedtuple("Candidate", "fewest visited kind text")


def write_board(size, blocks, walls):
    """Returns a board as one line of text, as levels.txt has it."""
    rows = [["."] * size for _ in range(size)]
    for row, column in walls:
        rows[row][column] = "#"
    for index, block in enumerate(blocks):
        letter = "K" if index == 0 else chr(ord("a") + index - 1)
        for row, column in get_cells(block):
            rows[row][column] = letter
    return "/".join("".join(row) for row in rows)


def get_free(size, blocks, walls, skip=None):
    """Returns the cells that no block, except the skipped one, and no wall covers."""
    used = set(walls)
    for index, block in enumerate(blocks):
        if index != skip:
            used.update(get_cells(block))
    return used


def deal_block(size, used, rng):
    """Returns a random block on free cells, or None if some tries find no place."""
    for _ in range(30):
        length = rng.choice((2, 2, 3))
        block = Block(rng.random() < 0.5, length, rng.randrange(size), rng.randrange(size - length + 1))
        if used.isdisjoint(get_cells(block)):
            return block
    return None


def deal_board(size, wall_count, rng):
    """Returns a random board that has a way out: the blocks, the walls and the moves that clear it."""
    row = (size - 1) // 2
    while True:
        blocks = [Block(True, 2, row, rng.randrange(2))]
        walls = []
        used = get_free(size, blocks, walls)
        while len(walls) < wall_count:
            cell = (rng.randrange(size), rng.randrange(size))
            if cell not in used and cell[0] != row:
                walls.append(cell)
                used.add(cell)
        for _ in range(8):
            block = deal_block(size, get_free(size, blocks, walls), rng)
            if block:
                blocks.append(block)
        moves, _ = solve(size, blocks, walls, most=MOST_POSITIONS)
        if moves:
            return blocks, walls


def change_board(size, blocks, walls, rng):
    """Returns the board with one small change: a block put elsewhere, added, removed or slid."""
    blocks = list(blocks)
    count = len(blocks)
    chance = rng.random()
    if chance < 0.3 and count > 1:
        index = rng.randrange(1, count)
        block = deal_block(size, get_free(size, blocks, walls, skip=index), rng)
        if block:
            blocks[index] = block
    elif chance < 0.45:
        block = deal_block(size, get_free(size, blocks, walls), rng) if count < MOST_BLOCKS else None
        if block:
            blocks.append(block)
    elif chance < 0.55 and count > 4:
        blocks.pop(rng.randrange(1, count))
    else:
        # Put one block, the key block too, on another start of its line, or on a line beside it.
        index = rng.randrange(count)
        block = blocks[index]
        used = get_free(size, blocks, walls, skip=index)
        if chance < 0.8 or index == 0:
            starts = rng.sample(range(size - block.length + 1), size - block.length + 1)
            options = [block._replace(start=start) for start in starts]
        else:
            options = [block._replace(line=line) for line in rng.sample((block.line - 1, block.line + 1), 2) if 0 <= line < size]
        for moved in options:
            if used.isdisjoint(get_cells(moved)):
                blocks[index] = moved
                break
    return blocks


def search_kind(task):
    """Improves one random board of a kind, and returns every board it met on the way as candidates.

    A change is kept when the fewest moves do not fall: so the board only gets harder, and the
    boards on the way up fill the levels in between.
    """
    kind, run = task
    rng = random.Random(f"{SEED} {kind} {run}")
    size, wall_count = KINDS[kind]
    blocks, walls = deal_board(size, wall_count, rng)
    moves, visited = solve(size, blocks, walls, most=MOST_POSITIONS)
    best = len(moves)
    found = {}
    for _ in range(EASY_BOARDS if kind == "plain" else 0):
        few = [Block(True, 2, (size - 1) // 2, rng.randrange(2))]
        for _ in range(rng.randrange(3, 7)):
            block = deal_block(size, get_free(size, few, ()), rng)
            if block:
                few.append(block)
        moves, visited = solve(size, few, (), most=MOST_POSITIONS)
        if moves:
            text = write_board(size, few, ())
            found[text] = Candidate(len(moves), visited, kind, text)
    for step in range(STEPS[kind]):
        changed = change_board(size, blocks, walls, rng)
        moves, visited = solve(size, changed, walls, most=MOST_POSITIONS)
        heat = TEMPERATURE[0] * (TEMPERATURE[1] / TEMPERATURE[0]) ** (step / STEPS[kind])
        if moves and (len(moves) >= best or rng.random() < math.exp((len(moves) - best) / heat)):
            blocks, best = changed, len(moves)
            text = write_board(size, blocks, walls)
            found[text] = Candidate(best, visited, kind, text)
    return list(found.values())


def count_blocks(candidate):
    """Returns how many blocks a candidate has."""
    return len(set(candidate.text) - set("./#"))


def get_block_set(text):
    """Returns the set of blocks of a board: its size, its walls and its blocks without their starts."""
    size, blocks, walls = read_board(text)
    others = sorted(block[:3] for block in blocks[1:])
    return size, tuple(sorted(walls)), blocks[0][:3], tuple(others)


def pick_levels(candidates):
    """Returns a candidate for every level. Each is at least as hard as the one before.

    The fewest moves aim at a curve from FIRST_FEWEST to the hardest board there is. The levels get
    the boards that together lie closest to the curve, found by dynamic programming over the
    boards in order of difficulty. The first level of each new kind takes a board of that kind.
    Each set of blocks keeps only its MOST_TIMES hardest boards, so it gives at most that many levels.
    """
    sets = {}
    for candidate in sorted(set(candidates), key=lambda c: (-c.fewest, -c.visited, c.text)):
        sets.setdefault(get_block_set(candidate.text), []).append(candidate)
    kept = [candidate for found in sets.values() for candidate in found[:MOST_TIMES]]
    ranked = sorted(kept, key=lambda c: (c.fewest, c.visited, c.text))
    hardest = ranked[-1].fewest
    # best[i] is the lowest cost for the levels so far with the last one on board i.
    costs, parents = [], []
    for number in range(1, LEVELS + 1):
        aim = FIRST_FEWEST + (hardest - FIRST_FEWEST) * ((number - 1) / (LEVELS - 1)) ** POWER
        kinds = [kind for kind, start in KIND_FROM.items() if start <= number]
        newest = [kind for kind in kinds if KIND_FROM[kind] == number]
        cost, parent = [], []
        lowest, lowest_at = (0, None) if number == 1 else (math.inf, None)
        for index, candidate in enumerate(ranked):
            if number > 1 and index > 0 and costs[-1][index - 1] < lowest:
                lowest, lowest_at = costs[-1][index - 1], index - 1
            allowed = candidate.kind in (newest or kinds)
            # The first levels also prefer boards with few blocks, which look calm.
            calm = CALM * count_blocks(candidate) * max(0, 1 - (number - 1) / CALM_LEVELS)
            cost.append(
                lowest + abs(candidate.fewest - aim) - PREFER[candidate.kind] + calm if allowed else math.inf
            )
            parent.append(lowest_at)
        costs.append(cost)
        parents.append(parent)
    index = min(range(len(ranked)), key=costs[-1].__getitem__)
    if costs[-1][index] == math.inf:
        raise SystemExit("No way to fill the levels: search more.")
    levels = []
    for number in range(LEVELS - 1, -1, -1):
        levels.append(ranked[index])
        index = parents[number][index]
    return levels[::-1]


def write_levels(levels):
    """Writes the levels to levels.txt."""
    lines = [f"{level.fewest} {level.visited} {level.text}" for level in levels]
    with LEVELS_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.write(HEADER + "\n" + "\n".join(lines) + "\n")


def main():
    tasks = [(kind, run) for kind in KINDS for run in range(RUNS[kind])]
    with ProcessPoolExecutor(WORKERS) as pool:
        candidates = [candidate for found in pool.map(search_kind, tasks) for candidate in found]
    levels = pick_levels(candidates)
    write_levels(levels)
    for kind in KINDS:
        fewest = [candidate.fewest for candidate in candidates if candidate.kind == kind]
        print(f"{kind}: {len(fewest)} boards, up to {max(fewest)} moves")
    print(f"Wrote {len(levels)} levels, from {levels[0].fewest} to {levels[-1].fewest} moves.")


if __name__ == "__main__":
    main()
