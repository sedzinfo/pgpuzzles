"""Makes the levels of Pipe Connect and writes them to levels.txt.

It makes many random boards, keeps those that have exactly one solution, measures how hard each of
them is, and picks one for every level. The same SEED always gives the same levels.

Run it with `python -m pgpuzzles.pgpipeconnect.make_levels` in the top folder of the repository. It
uses half of the processors and takes a few minutes.
"""

import math
import os
import random
from collections import namedtuple
from concurrent.futures import ProcessPoolExecutor

from pgpuzzles.pgpipeconnect.pgpipeconnect import LEVELS_FILE, PIPES, Level, find_neighbors, write_level

SEED = 0

# The last level of each size of board.
LAST_LEVELS = {5: 5, 6: 13, 7: 23, 8: 35, 9: 49, 10: 65, 11: 82, 12: 100}

# The difficulty that the last level aims for, and how it rises to there: a power of 1 is a
# straight line, and a higher one starts more slowly.
HARDEST = 500
POWER = 1.5

# The random boards: the cells on each side, the fewest and most pipes, and how many to make.
Kind = namedtuple("Kind", "size fewest most boards")
KINDS = [
    Kind(5, 3, 5, 500),
    Kind(6, 4, 6, 1000),
    Kind(7, 5, 7, 1500),
    Kind(8, 6, 8, 2000),
    Kind(9, 7, 9, 2500),
    Kind(10, 8, 11, 3000),
    Kind(11, 10, 12, 4000),
    Kind(12, 11, 12, 12000),
]

# A pipe has at least this many cells, and a board goes through this many tries to change it for
# each of its cells.
SHORTEST = 3
TRIES = 100

UNKNOWN, ON, OFF = 0, 1, 2

HEADER = """\
# The levels of Pipe Connect, made by make_levels.py. Each line is a level:
#
#   its difficulty, and the rows of the board with every pipe in place
#
# A letter is a cell of a pipe: r red, b blue, y yellow, g green, o orange, s sky,
# p purple, n brown, m magenta, l lime, k pink, t teal.
# The two capital letters of a pipe are its ends, the dots that the game shows. A pipe never
# touches itself, so its cells have only one order. No other solution fills the board.

"""


def change_pipes(pipes, count, neighbors, rng):
    """Returns the pipes after a random change, or None if the one tried isn't possible.

    A pipe goes on from its end into a pipe beside it, and takes all of that pipe from there on. If
    there are more pipes than count, it can take the whole pipe. If there are fewer, a pipe can also
    be cut in two.
    """
    pipes = pipes.copy()
    taker = pipes.pop(rng.randrange(len(pipes)))[::rng.choice((1, -1))]
    if len(pipes) + 1 < count and rng.random() < 0.3:
        if len(taker) < 2 * SHORTEST:
            return None
        cut = rng.randint(SHORTEST, len(taker) - SHORTEST)
        return pipes + [taker[:cut], taker[cut:]]
    cell = rng.choice(neighbors[taker[-1]])
    if cell in taker:
        return None
    index = next(index for index, pipe in enumerate(pipes) if cell in pipe)
    giver = pipes.pop(index)[::rng.choice((1, -1))]
    cut = giver.index(cell)
    if cut < SHORTEST and (cut > 0 or len(pipes) + 2 <= count):
        return None
    if sum(other in taker for place in giver[cut:] for other in neighbors[place]) > 1:
        # The longer pipe would touch itself.
        return None
    return pipes + [taker + giver[cut:]] + ([giver[:cut]] if cut else [])


class Deduction:
    """What a careful player knows of a board: which borders between two cells a pipe crosses.

    An end has a pipe on one side and any other cell on two. The player also knows that a pipe
    never becomes a ring or joins two colors, and that it must be able to reach its other end.
    """

    def __init__(self, size, ends):
        self.ends = ends
        self.cells = size * size
        self.borders = [
            (cell, other) for cell, others in enumerate(find_neighbors(size)) for other in others if cell < other
        ]
        self.around = [[] for _ in range(self.cells)]
        for border, (cell, other) in enumerate(self.borders):
            self.around[cell].append((border, other))
            self.around[other].append((border, cell))
        self.state = [UNKNOWN] * len(self.borders)
        self.needed = [1 if cell in ends else 2 for cell in range(self.cells)]
        self.open = [len(around) for around in self.around]
        # The cell at the other end of the piece of pipe that ends in a cell.
        self.far = list(range(self.cells))
        self.valid = self.follow([], range(self.cells))

    def save(self):
        return self.state.copy(), self.needed.copy(), self.open.copy(), self.far.copy()

    def restore(self, saved):
        self.state, self.needed, self.open, self.far = (values.copy() for values in saved)

    def follow(self, queue, cells=(), limit=math.inf):
        """Fills in borders and all that follows from them. Returns whether that fits the rules.

        It stops at a limit of filled in borders, as long as nothing is wrong until then.
        """
        state, needed, open_, far, ends = self.state, self.needed, self.open, self.far, self.ends
        count = 0
        cells = list(cells)
        while queue or cells:
            while queue:
                border, value = queue.pop()
                if state[border]:
                    if state[border] != value:
                        return False
                    continue
                state[border] = value
                count += 1
                if count >= limit:
                    return True
                a, b = self.borders[border]
                open_[a] -= 1
                open_[b] -= 1
                cells += (a, b)
                if value == ON:
                    needed[a] -= 1
                    needed[b] -= 1
                    start, end = far[a], far[b]
                    if needed[a] < 0 or needed[b] < 0 or start == b:
                        return False
                    if start in ends and end in ends and ends[start] != ends[end]:
                        return False
                    far[start], far[end] = end, start
                    # A piece of pipe got longer: look again at what its two ends may join.
                    cells += (start, end)
            while cells and not queue:
                cell = cells.pop()
                need = needed[cell]
                if need > open_[cell]:
                    return False
                if not open_[cell]:
                    continue
                if need == 0 or need == open_[cell]:
                    value = ON if need else OFF
                    queue += [(border, value) for border, _ in self.around[cell] if not state[border]]
                    continue
                start = far[cell]
                for border, other in self.around[cell]:
                    if not state[border] and needed[other]:
                        end = far[other]
                        ring = start == other
                        if ring or (start in ends and end in ends and ends[start] != ends[end]):
                            queue.append((border, OFF))
        return self.can_reach()

    def can_reach(self):
        """Tells whether every end can still reach the other end of its color."""
        state, around = self.state, self.around
        region = [-1] * self.cells
        regions = {}
        for start, color in self.ends.items():
            if region[start] < 0:
                region[start] = start
                stack = [start]
                while stack:
                    for border, other in around[stack.pop()]:
                        if region[other] < 0 and state[border] != OFF:
                            region[other] = start
                            stack.append(other)
            if regions.setdefault(color, region[start]) != region[start]:
                return False
        return True

    def think(self):
        """Tries out each border both ways, and returns the try that turns out wrong the soonest.

        The result is how many borders were filled in until then, the border, and what it has to be
        instead. It is None if no try turns out wrong.
        """
        saved = self.save()
        unknown = saved[0].count(UNKNOWN)
        best, fewest = None, math.inf
        for border, value in enumerate(saved[0]):
            if value != UNKNOWN:
                continue
            for guess in (ON, OFF):
                fits = self.follow([(border, guess)], limit=fewest)
                steps = unknown - self.state.count(UNKNOWN)
                self.restore(saved)
                if not fits and steps < fewest:
                    best, fewest = (steps, border, ON + OFF - guess), steps
        return best


def compute_difficulty(size, ends):
    """Returns how far a careful player has to think ahead on a board, or None if that isn't enough.

    The player fills in what follows from the rules. When nothing does, the player tries out one
    border, follows it until it turns out wrong, and so knows better. The difficulty is the sum
    of the borders filled in for these tries, each time for the shortest one. A board that is
    solved in this way has only one solution.
    """
    deduction = Deduction(size, ends)
    total = 0
    while deduction.valid and UNKNOWN in deduction.state:
        thought = deduction.think()
        if thought is None:
            return None
        steps, border, value = thought
        total += steps
        deduction.valid = deduction.follow([(border, value)])
    return total if deduction.valid else None


def get_ends(pipes):
    """Returns the color of each cell that is an end of a pipe."""
    return {cell: color for color, pipe in zip(PIPES, pipes) for cell in (pipe[0], pipe[-1])}


def make_pipes(size, count, rng):
    """Returns random pipes that fill a board. They start as its rows, and change many times."""
    neighbors = find_neighbors(size)
    pipes = []
    # Now and then the pipes get stuck with a wrong count: then they start again.
    while len(pipes) != count:
        pipes = [list(range(row * size, (row + 1) * size)) for row in range(size)]
        for _ in range(TRIES * size * size):
            pipes = change_pipes(pipes, count, neighbors, rng) or pipes
    return pipes


def make_board(job):
    """Returns a random board as its size, its difficulty and its pipes, or None if it is no good."""
    kind, seed = job
    rng = random.Random(seed)
    pipes = make_pipes(kind.size, rng.randint(kind.fewest, kind.most), rng)
    difficulty = compute_difficulty(kind.size, get_ends(pipes))
    return None if difficulty is None else (kind.size, difficulty, pipes)


def pick_boards(boards):
    """Returns a board for every level: the one nearest to its aim, and no easier than the last."""
    picked = []
    last_level = max(LAST_LEVELS.values())
    for size, last in LAST_LEVELS.items():
        rest = sorted(board for board in boards if board[0] == size)
        while len(picked) < last:
            aim = HARDEST * (len(picked) / (last_level - 1)) ** POWER
            easiest = picked[-1][1] if picked else 0
            # Leave enough of the harder boards for the levels that come after this one.
            choices = [board for board in rest if board[1] >= easiest]
            choices = choices[:len(choices) - (last - len(picked) - 1)]
            picked.append(min(choices, key=lambda board: abs(board[1] - aim)))
            rest.remove(picked[-1])
    return picked


def main():
    jobs = [(kind, f"{SEED} {kind.size} {number}") for kind in KINDS for number in range(kind.boards)]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        boards = [board for board in pool.map(make_board, jobs, chunksize=20) if board is not None]
    lines = [
        write_level(Level(size, dict(zip(PIPES, pipes))), difficulty)
        for size, difficulty, pipes in pick_boards(boards)
    ]
    with LEVELS_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.write(HEADER + "\n".join(lines) + "\n")
    print(f"{len(boards)} of {len(jobs)} boards are good. Wrote {len(lines)} levels to {LEVELS_FILE.name}.")


if __name__ == "__main__":
    main()
