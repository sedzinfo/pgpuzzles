"""Makes the levels of Laser and writes them to levels.txt.

It builds many boards with a known solution, scrambles the mirrors that turn, and keeps a board
only if the solver finds exactly one way to clear it. The solver's work is the difficulty. Then it
picks a board for every level, so that each level is at least as hard as the one before. The same
SEED always gives the same levels.

Run it with `nice -n 10 python -m pgpuzzles.pglaser.make_levels` in the top folder of the
repository. On Windows, run `python -m pgpuzzles.pglaser.make_levels`, without
`nice -n 10`. It uses WORKERS processes.
"""

import random
from collections import Counter, namedtuple
from concurrent.futures import ProcessPoolExecutor
from itertools import product

from pgpuzzles.pglaser.pglaser import (
    ARROWS, LEVELS_FILE, TURNS, Game, Level, SearchLimit, is_cleared, is_turning, solve, trace_beams, turn_token,
    write_level,
)

SEED = 0
LEVELS = 100
WORKERS = 3
# How many boards are built for each level, and how many settings the solver may try for one.
BOARDS = 200
MOST = 20000
# How likely a beam gets a piece at a free cell, while it has some left to place.
PLACE = 0.8
# The levels up to this one take a board by chance among the equally easy ones.
SAMPLED = 4
# Which boards they take, by chance. Another number gives other first levels, and may change level 5.
SALT = 18

# The levels at which the twists begin, one at a time. Beams in color need more than one laser.
NEW_TWISTS = {6: "fixed", 16: "dark", 28: "split", 44: "lasers", 62: "color"}

# The last level aims for this difficulty, the number of settings the solver tries. The others
# rise toward it, slowly at first.
EASIEST = 3
HARDEST = 60
POWER = 1.3

HEADER = """\
# The levels of Laser, made by make_levels.py. Each line is a level:
#
#   the fewest clicks that clear it, its difficulty, and its rows
#
# The difficulty is the number of settings of the mirrors that the solver tries to find every way
# to clear the level. Each level has exactly one way.
#
# A row is a word with a piece for each cell, from left to right. The pieces:
#   .   empty
#   #   wall: stops a beam
#   x   dark cell: no beam may reach it
#   /   \\   a mirror that a click turns between the two
#   !/  !\\  a fixed mirror, with bolts
#   s/  s\\  a splitter that a click turns: the beam goes on and is also reflected
#   ^ > v <  a laser, and the direction of its beam
#   o   a target
# A laser or a target may have the letter r, g or b after it, for a red, green or blue beam. A
# target without a letter takes any beam, and one with a letter only a beam of that color.
"""

Board = namedtuple("Board", "level difficulty turning twists width height fewest cells")


def get_size(level):
    """Returns the width and height of the grid of a level."""
    return min(9, 4 + level // 15), min(7, 4 + level // 25)


def get_turning(level):
    """Returns how many mirrors turn on a board of this level, about."""
    return 1 + round(13 * ((level - 1) / (LEVELS - 1)) ** 0.85)


def choose_twists(level, rng):
    """Returns the twists a board of a level has: some of the ones that began by then."""
    seen = [twist for first, twist in NEW_TWISTS.items() if first <= level]
    twists = {twist for twist in seen if rng.random() < 0.55}
    if level in NEW_TWISTS:
        twists.add(NEW_TWISTS[level])
    if "color" in twists:
        twists.add("lasers")
    return twists


def get_lasers(width, height, count, rng):
    """Returns places for lasers on the border of the grid, as a cell number and the direction of the beam."""
    places = []
    for x, y in product(range(width), range(height)):
        for direction, (dx, dy) in enumerate(zip(DX, DY)):
            outside = not (0 <= x - dx < width and 0 <= y - dy < height)
            inside = 0 <= x + dx < width and 0 <= y + dy < height
            if outside and inside:
                places.append((y * width + x, direction))
    rng.shuffle(places)
    chosen = []
    for place in places:
        if all(place[0] != other[0] for other in chosen):
            chosen.append(place)
    return chosen[:count]


def build(rng, width, height, turns, twists):
    """Returns a board that is cleared as it stands, as a list of pieces, or None if it didn't work out.

    Every laser sends a beam across the grid. Where it goes on, a mirror may be put, and at the
    end of every beam goes a target. With the twists on, fixed mirrors, splitters and colors are
    used too. Then dark cells, decoy mirrors and walls are put where the beams are not.
    """
    cells = ["."] * (width * height)
    passes = Counter()
    count = 1 + ("lasers" in twists) + (turns >= 9 and "lasers" in twists and rng.random() < 0.3)
    colors = rng.sample("rgb", count) if "color" in twists else ["w"] * count
    lasers = get_lasers(width, height, count, rng)
    if len(lasers) < count:
        return None
    queue = []
    for (index, direction), color in zip(lasers, colors):
        cells[index] = ARROWS[direction] + ("" if color == "w" else color)
        queue.append((index, direction, color))
    turns_left = turns
    fixed_left = rng.randint(1, 3) if "fixed" in twists else 0
    splits_left = min(turns // 2, rng.randint(1, 2)) if "split" in twists else 0
    seen = set()

    def look(index, direction):
        x, y = index % width + DX[direction], index // width + DY[direction]
        return y * width + x if 0 <= x < width and 0 <= y < height else None

    while queue:
        index, direction, color = queue.pop()
        quota = -(-(turns_left + fixed_left) // (len(queue) + 1))
        while True:
            if (index, direction, color) in seen:
                break
            seen.add((index, direction, color))
            ahead = look(index, direction)
            if ahead is None or cells[ahead][0] in ARROWS + "o#":
                # The beam ends here: the cell it is in gets the target.
                if cells[index] != "." or passes[index] != 1:
                    return None
                cells[index] = "o" + ("" if color == "w" else color)
                break
            token = cells[ahead]
            passes[ahead] += 1
            if token == ".":
                if passes[ahead] == 1 and quota > 0 and (turns_left or fixed_left):
                    if rng.random() < PLACE:
                        new = rng.choice(((direction - 1) % 4, (direction + 1) % 4))
                        beyond = look(ahead, new)
                        if beyond is not None and cells[beyond] == "." and passes[beyond] == 0:
                            shape = "/" if TURNS["/"][direction] == new else "\\"
                            kinds = []
                            if turns_left:
                                kinds.append("")
                            if turns_left and splits_left:
                                kinds.append("s")
                            if fixed_left:
                                kinds.append("!")
                            kind = rng.choice(kinds)
                            cells[ahead] = kind + shape
                            quota -= 1
                            if kind == "!":
                                fixed_left -= 1
                            else:
                                turns_left -= 1
                            if kind == "s":
                                splits_left -= 1
                                queue.append((ahead, new, color))
                                index = ahead
                                continue
                            index, direction = ahead, new
                            continue
                elif quota <= 0 and passes[ahead] == 1 and rng.random() < 0.3:
                    cells[ahead] = "o" + ("" if color == "w" else color)
                    break
                index = ahead
            else:
                # A piece that is already there turns the beam as it is turned.
                if token[0] == "s":
                    queue.append((ahead, TURNS[token[-1]][direction], color))
                    index = ahead
                else:
                    index, direction = ahead, TURNS[token[-1]][direction]
    board = tuple(cells)
    trace = trace_beams(board, width)
    if not any(token[0] == "o" for token in board) or not is_cleared(board, trace):
        return None
    return add_decoys(cells, width, height, twists, rng, trace)


DX = (0, 1, 0, -1)
DY = (-1, 0, 1, 0)


def add_decoys(cells, width, height, twists, rng, trace):
    """Adds dark cells, fixed mirrors and walls where no beam goes. Returns the pieces, or None."""
    board = tuple(cells)
    turning = [index for index, token in enumerate(board) if is_turning(token)]
    # Where a beam would go if one mirror were turned: good places for what must stay dark.
    traps = set()
    for index in turning:
        turned = board[:index] + (turn_token(board[index]),) + board[index + 1:]
        traps |= trace_beams(turned, width).reached
    traps = [index for index in sorted(traps - trace.reached) if cells[index] == "."]
    free = [index for index in range(len(cells)) if cells[index] == "." and index not in trace.reached]
    rng.shuffle(traps)

    def put(token, places):
        places = [index for index in places if cells[index] == "."]
        if places:
            cells[places[0]] = token

    if "dark" in twists:
        if not traps:
            return None
        for _ in range(rng.randint(1, min(4, len(traps)))):
            put("x", traps)
    for _ in range(rng.randint(0, 2) if "fixed" in twists else 0):
        put("!" + rng.choice("/\\"), [*traps, *free][: len(traps) + len(free)] if rng.random() < 0.5 else free)
    for _ in range(rng.randint(0, max(1, len(cells) // 14))):
        put("#", traps if rng.random() < 0.5 else free)
    after = trace_beams(tuple(cells), width)
    if after.reached != trace.reached or not is_cleared(tuple(cells), after):
        return None
    return cells


def make_board(task):
    """Returns a Board for a level, or None if the attempt didn't give a level with one solution."""
    level, attempt = task
    rng = random.Random(f"{SEED}:{level}:{attempt}")
    width, height = get_size(level)
    turns = max(1, get_turning(level) + rng.randint(-1, 1))
    twists = choose_twists(level, rng)
    cells = build(rng, width, height, turns, twists)
    if cells is None:
        return None
    solved = tuple(cells)
    try:
        solution = solve(solved, width, MOST)
    except SearchLimit:
        return None
    turning = [index for index, token in enumerate(solved) if is_turning(token)]
    if solution.count != 1 or not turning:
        return None
    flips = rng.sample(turning, rng.randint(max(1, (len(turning) + 1) // 2), len(turning)))
    start = list(solved)
    for index in flips:
        start[index] = turn_token(start[index])
    game = Game(levels=[Level(width, height, tuple(start), len(flips), solution.nodes)])
    if game.won:
        return None
    return Board(level, solution.nodes, len(turning), game.get_twists(1), width, height, len(flips), tuple(start))


def pick_boards(results):
    """Returns a board for each level, with a difficulty close to what the level aims for."""
    pool = {}
    for result in results:
        if result is not None:
            pool.setdefault(result.level, []).append(result)
    picked = []
    for level in range(1, LEVELS + 1):
        target = EASIEST + (HARDEST - EASIEST) * ((level - 1) / (LEVELS - 1)) ** POWER
        seen = {twist for first, twist in NEW_TWISTS.items() if first <= level}
        before = picked[-1].difficulty if picked else 0
        fitting = [
            board for near in range(level - 2, level + 3) for board in pool.get(near, [])
            if board.difficulty >= before and board.twists <= seen
            and (NEW_TWISTS[level] in board.twists if level in NEW_TWISTS else True)
            and board.turning >= get_turning(level) - 2 and all(board.cells != other.cells for other in picked)
        ]
        if not fitting:
            raise SystemExit(f"No board for level {level}: raise BOARDS or lower HARDEST.")
        best = min(fitting, key=lambda board: (abs(board.difficulty - target), board.cells))
        if level <= SAMPLED:
            # The first levels have many boards that are equally easy: take one of them by chance,
            # so that these levels are not the first boards in the order of their pieces.
            ties = sorted((board for board in fitting if board.difficulty == best.difficulty), key=lambda board: board.cells)
            best = random.Random(f"{SEED}:{level}:{SALT}").choice(ties)
        pool[best.level].remove(best)
        picked.append(best)
    return picked


def main():
    tasks = [(level, attempt) for level in range(1, LEVELS + 1) for attempt in range(BOARDS)]
    with ProcessPoolExecutor(WORKERS) as pool:
        results = list(pool.map(make_board, tasks, chunksize=20))
    boards = pick_boards(results)
    lines = [write_level(Level(board.width, board.height, board.cells, board.fewest, board.difficulty)) for board in boards]
    with LEVELS_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join([HEADER, *lines, ""]))
    made = sum(result is not None for result in results)
    print(f"{made} of {len(tasks)} boards have exactly one solution. Wrote {len(lines)} levels to {LEVELS_FILE.name}.")


if __name__ == "__main__":
    main()
