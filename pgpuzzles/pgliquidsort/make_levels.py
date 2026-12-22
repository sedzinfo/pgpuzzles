"""Makes the levels of Liquid Sort and writes them to levels.txt.

It deals many random boards, measures how hard each one is, and picks one for every level, so that
each level is harder than the one before. The same SEED always gives the same levels.

Run it with `python -m pgpuzzles.pgliquidsort.make_levels` in the top folder of the repository. It
uses half of the processors and takes a few minutes.
"""

import os
import random
from collections import Counter, namedtuple
from concurrent.futures import ProcessPoolExecutor

from pgpuzzles.pgliquidsort.pgliquidsort import (
    LAYERS, LEVELS_FILE, Lock, count_run, find_closed, find_pours, get_beside, has_vines, is_finished, make_key,
    pour_liquid, solve,
)

SEED = 0
LEVELS = 100
BOARDS = 6000
GAMES = 400

# The colors in the order in which larger boards add them: the easiest to tell apart come first.
COLORS = "rbygoskpntlm"
EMPTY_TUBES = 2

# The first levels have this many colors and nothing special. After them, new twists appear one at
# a time, at these levels.
FIRST_COLORS = (3, 4, 5, 6)
NEW_TWISTS = {5: "hidden", 9: "wrap", 13: "vines"}

# The fewest colors of the other levels grow from the first of these numbers to the last.
FEWEST_COLORS = (6, 7, 8, 9)

# The last level aims for this difficulty. The others rise toward it, slowly at first.
HARDEST = 20

# The kinds of boards: whether some tubes have hidden layers, and how many are wrapped and have vines.
KINDS = [
    (False, 0, 0), (True, 0, 0), (False, 1, 0), (True, 1, 0), (False, 0, 1), (True, 0, 1), (False, 1, 1),
    (True, 1, 1), (False, 2, 0), (True, 2, 0), (False, 0, 2), (True, 0, 2), (True, 2, 1), (True, 1, 2),
]

HEADER = """\
# The levels of Liquid Sort, made by make_levels.py. Each line is a level:
#
#   the fewest pours that clear it, its difficulty, and its tubes
#
# A tube is a word with a letter for each layer, from the bottom up: r red, o orange, y yellow,
# l lime, g green, t teal, s sky, b blue, p purple, m magenta, k pink, n brown. An empty tube is -.
# A capital letter is hidden behind a ? until nothing lies on top of it.
# rbyg=o is wrapped, with an orange ribbon: it opens when orange is finished.
# rbyg* is overgrown with vines: it opens when a tube right beside it is finished.
"""

Board = namedtuple("Board", "difficulty colors twists kind tubes hidden locks")


def rank_pours(tubes, hidden, locks, rng):
    """Returns the pours in the order in which a player who doesn't plan tries them.

    First come pours of all of a color onto the same color. Then those into an empty tube, first
    of them the pours under which a color shows that can be poured on at once. Of equally good
    pours, those come first that help to open a closed tube.
    """
    closed = find_closed(tubes, locks)
    keys = {key for index in closed for key in locks[index].keys}
    tops = {tube[-1] for index, tube in enumerate(tubes) if 0 < len(tube) < LAYERS and index not in closed}

    def rank(pour):
        source, target = (tubes[index] for index in pour)
        below = len(source) - count_run(source)
        if target:
            place = 0 if len(source) - below <= LAYERS - len(target) else 3
        elif below:
            place = 1 if below > hidden[pour[0]] and source[below - 1] in tops else 2
        else:
            place = 4
        return place, source[-1] not in keys and pour[1] not in keys

    pours = find_pours(tubes, closed, moves=has_vines(closed, locks))
    rng.shuffle(pours)
    return sorted(pours, key=rank)


def compute_difficulty(tubes, hidden, locks, known, games=GAMES):
    """Returns how many wrong pours a player makes in a game, on average, who knows the rules but doesn't plan.

    A pour is wrong if the level can't be solved after it. The player then takes it back and tries
    the next one, so every game ends with a cleared level.
    """
    rng = random.Random(SEED)
    wrong = 0
    for _ in range(games):
        position, covered = tubes, list(hidden)
        seen = {position}
        while not all(not tube or is_finished(tube) for tube in position):
            for source, target in rank_pours(position, covered, locks, rng):
                after = pour_liquid(position, source, target)
                # Never go back to a position of this game, or it might go round in circles.
                if after in seen:
                    continue
                seen.add(after)
                key = make_key(after, find_closed(after, locks), locks)
                if key not in known:
                    solve(after, locks, known)
                if known[key]:
                    position = after
                    covered[source] = min(covered[source], len(after[source]) - count_run(after[source]))
                    break
                wrong += 1
            else:
                break
    return wrong / games


def deal_tubes(colors, rng):
    """Returns full tubes with the layers of these colors shuffled, and the empty tubes after them."""
    layers = list(colors * LAYERS)
    while True:
        rng.shuffle(layers)
        tubes = ["".join(layers[i:i + LAYERS]) for i in range(0, len(layers), LAYERS)]
        if not any(map(is_finished, tubes)):
            return tuple(tubes) + ("",) * EMPTY_TUBES


def make_locks(tubes, wraps, vines, rng):
    """Returns locks for some full tubes, or None if they couldn't open one after the other."""
    closed = rng.sample([index for index, tube in enumerate(tubes) if tube], wraps + vines)
    kinds = ["wrap"] * wraps + ["vines"] * vines
    rng.shuffle(kinds)
    ribbons = set()
    locks = {}
    while closed:
        # The next one can open only if all layers of some color are outside the closed tubes.
        inside = set("".join(tubes[index] for index in closed))
        free = sorted(set("".join(tubes)) - inside - ribbons)
        index, kind = closed.pop(), kinds.pop()
        beside = get_beside(index, len(tubes))
        if not free or (kind == "vines" and beside <= set(closed)):
            return None
        if kind == "wrap":
            ribbons.add(rng.choice(free))
            beside = ribbons - {key for lock in locks.values() for key in lock.keys}
        locks[index] = Lock(kind, frozenset(beside))
    return locks


def make_board(number):
    """Returns a random board and its difficulty, or None if it can't be solved."""
    rng = random.Random(f"{SEED}:{number}")
    hides, wraps, vines = kind = rng.choice(KINDS)
    colors = rng.randint(6 if any(kind) else min(FIRST_COLORS), len(COLORS))
    tubes = deal_tubes(COLORS[:colors], rng)
    locks = make_locks(tubes, wraps, vines, rng)
    known = {}
    if locks is None or solve(tubes, locks, known) is None:
        return None
    hidden = [0] * len(tubes)
    if hides:
        free = [index for index, tube in enumerate(tubes) if tube and index not in locks]
        for index in rng.sample(free, rng.randint(2, max(2, colors // 2))):
            hidden[index] = LAYERS - count_run(tubes[index])
    twists = {lock.kind for lock in locks.values()} | ({"hidden"} if hides else set())
    return Board(compute_difficulty(tubes, hidden, locks, known), colors, twists, kind, tubes, hidden, locks)


def pick_boards(boards):
    """Returns a board for each level, with a difficulty close to what the level aims for."""
    picked = [min((board for board in boards if board.colors == colors and not board.twists),
                  key=lambda board: board.difficulty) for colors in FIRST_COLORS]
    used = Counter()
    while len(picked) < LEVELS:
        level = len(picked) + 1
        target = HARDEST * ((level - 1) / (LEVELS - 1)) ** 1.5
        colors = FEWEST_COLORS[(level - 1) * len(FEWEST_COLORS) // LEVELS]
        seen = {twist for first, twist in NEW_TWISTS.items() if first <= level}
        fitting = [
            board for board in boards if board.difficulty > picked[-1].difficulty and board.colors >= colors
            and (board.twists == {NEW_TWISTS[level]} if level in NEW_TWISTS else board.twists <= seen)
        ]
        # Of the boards closest to the aim, take one of a kind that has been used the least.
        closest = sorted(fitting, key=lambda board: abs(board.difficulty - target))[:8]
        board = min(closest, key=lambda board: used[board.kind])
        used[board.kind] += 1
        picked.append(board)
    return picked


def write_tube(index, board):
    """Returns the word for a tube in levels.txt."""
    tube, hidden, lock = board.tubes[index], board.hidden[index], board.locks.get(index)
    word = tube[:hidden].upper() + tube[hidden:] or "-"
    if lock is not None:
        word += "*" if lock.kind == "vines" else "=" + min(lock.keys)
    return word


def write_level(board):
    """Returns the line of a board in levels.txt."""
    pours = solve(board.tubes, board.locks, weight=1, most=200_000) or solve(board.tubes, board.locks)
    words = [write_tube(index, board) for index in range(len(board.tubes))]
    return " ".join([str(len(pours)), f"{board.difficulty:.2f}", *words])


def main():
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        boards = [board for board in pool.map(make_board, range(BOARDS), chunksize=10) if board is not None]
        lines = list(pool.map(write_level, pick_boards(boards)))
    with LEVELS_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join([HEADER, *lines, ""]))
    print(f"{len(boards)} of {BOARDS} boards can be solved. Wrote {len(lines)} levels to {LEVELS_FILE.name}.")


if __name__ == "__main__":
    main()
