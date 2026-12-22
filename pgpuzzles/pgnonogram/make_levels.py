"""Makes the levels of Nonogram and writes them to levels.txt.

The pictures are drawn below as text, # for a filled cell and . for an empty one. For each one this
checks that the line solver finds the whole picture without guessing, which also means that it is
the only solution, and measures how hard that is. The levels come in the order of that difficulty.
Nothing is random, so it always writes the same levels. It takes a few seconds.

Run it with `python -m pgpuzzles.pgnonogram.make_levels` in the top folder of the repository. If a
picture can't be solved by logic, it stops and says which one: change a few cells of it until it
can.
"""

from pgpuzzles.pgnonogram.pgnonogram import LEVELS_FILE, get_clues, get_columns, solve_grid

HEADER = """\
# The levels of Nonogram, made by make_levels.py. Each line is a level:
#
#   its difficulty, its name and its picture
#
# The picture is a word for each row, from the top: # is a filled cell and . an empty one. The name
# has _ for its spaces. The numbers beside the rows and above the columns are not written down: the
# game works them out from the picture. The levels are in the order of their difficulty, which the
# line solver measures: see compute_difficulty() in make_levels.py.
"""

# Each picture is checked when the levels are made, and changed a little if logic could not solve it.
PICTURES = [
    ("Sun", """
#.#.#
.###.
#####
.###.
#.#.#
"""),
    ("Wave", """
..##.....
.####..##
#######.#
##...###.
#########
"""),
    ("Small fish", """
.....
.##.#
#####
.##.#
.....
"""),
    ("Column", """
#####
.#.#.
.#.#.
.#.#.
#####
"""),
    ("Anchor", """
..#..
.###.
..#..
#.#.#
.###.
"""),
    ("Boat", """
..#..
.##..
.###.
..#..
#####
"""),
    ("Lyre", """
#....#
##..##
#.##.#
#.##.#
.####.
..##..
"""),
    ("Octopus", """
.####.
######
#.##.#
######
#.##.#
#....#
"""),
    ("Olive leaf", """
....##
...###
..###.
.###..
####..
#.....
"""),
    ("Shell", """
..##..
.####.
######
#.##.#
.####.
..##..
"""),
    ("Starfish", """
..#..
.....
#####
.###.
.#.#.
#...#
"""),
    ("Crab", """
#.....#
##.#.##
.#####.
#######
#.#.#.#
"""),
    ("Lighthouse", """
...#...
..###..
..#.#..
...#...
..###..
..###..
.#####.
"""),
    ("Amphora", """
..###..
...#...
#.###.#
#.###.#
.#####.
.#####.
..###..
...#...
..###..
"""),
    ("Dolphin", """
.....##.
..####.#
.#######
#######.
#...##..
.....#..
"""),
    ("Seagull", """
##....##....##
.###..##..###.
..####..####..
....######....
......##......
"""),
    ("Caique", """
.....#....
....##....
...###.#..
..####.##.
.#####.###
##########
.########.
..######..
"""),
    ("Trident", """
#..#..#
#..#..#
#..#..#
#######
...#...
...#...
...#...
...#...
...#...
"""),
    ("Helmet", """
...##...
..####..
.######.
########
#.####.#
#.#..#.#
#.#..#.#
##....##
"""),
    ("Pomegranate", """
.#.##.#.
..####..
.######.
########
########
########
.######.
..####..
"""),
    ("Turtle", """
..####...
.######.#
#########
#.######.
.#.#.#.#.
.........
"""),
    ("Temple", """
....##....
..######..
.########.
##########
.#.#.#.#..
.#.#.#.#..
.#.#.#.#..
##########
"""),
    ("Owl", """
#.#####.#
#########
##..#..##
##.###.##
##..#..##
#########
.#######.
..#####..
..##.##..
"""),
    ("Olive branch", """
.........##
........###
..##...###.
.####.###.#
..###.##...
...####....
..#####.##.
.##.#..####
##..#...##.
#...#......
"""),
    ("Windmill", """
....#.....
#...#...#.
##..#..##.
.##.#.##..
..#####...
...###....
..#####...
.#######..
.#######..
########..
"""),
    ("Sailing ship", """
.....#......
....##......
....###.....
...####.....
...#####....
..######....
..#######...
.#########..
............
############
.##########.
..########..
"""),
    ("Big fish", """
..........#.
.####....##.
########.###
##.#########
########.###
.####....##.
..........#.
"""),
    ("Whale", """
.......#.##.
.......#.#..
..####..#...
.#########..
############
############
.#########.#
..#######..#
"""),
    ("Jellyfish", """
..#####..
.#######.
#########
#.#.#.#.#
#########
.#.#.#.#.
.#.#.#.#.
#.#...#.#
.#.#.#.#.
#.#...#.#
"""),
    ("Seahorse", """
..###...
.#####..
.#.###..
.######.
..####..
..###...
.###....
.####...
..###...
...##...
..###...
.##.....
"""),
    ("Cypress", """
....#....
...###...
...###...
..#####..
..#####..
.#######.
.#######.
#########
#########
....#....
....#....
...###...
"""),
    ("Greek key", """
##########
#........#
#.######.#
#.#....#.#
#.#.##.#.#
#.#.#..#.#
#.#.####.#
#.#......#
#.########
#.........
"""),
    ("Theatre mask", """
.########.
##########
##.####.##
#..#..#..#
##.####.##
##########
#.##..##.#
##.####.##
.##....##.
..######..
"""),
    ("Laurel wreath", """
..#.....#..
.##.....##.
.#.......#.
##.......##
#.........#
#.........#
##.......##
.##.....##.
..##...##..
##.#####.#.
"""),
    ("Trireme", """
.......#.......
.......##......
.......###.....
.......####....
.......###.....
.......#.......
###############
.#############.
..###########..
...#########...
#.#.#.#.#.#.#.#
"""),
    ("Midday sun", """
.....#.....
.##..#.#.#.
..#.....#..
...#####...
..#######..
#.#######.#
..#######..
...#####...
..#.....#..
.##..#.#.#.
.....#.....
"""),
    ("Doric column", """
#########
#########
.#######.
..#.#.#..
..#.#.#..
..#.#.#..
..#.#.#..
..#.#.#..
..#.#.#..
..#.#.#..
.#######.
#########
#########
"""),
    ("Great owl", """
#.#.......#.#
##.#######.##
#############
##.#######.##
#..###.###..#
#.#.###.#.#.#
#..###.###..#
#############
.###########.
..#########..
...#######...
..###.#.###..
..##..#..##..
"""),
    ("Great octopus", """
....#####....
...#######...
..#########..
..##.###.##..
..#########..
..#########..
...#######...
.#.#.#.#.#.#.
#.#.#...#.#.#
#.#.#...#.#.#
##.##.#.##.##
.#..#...#..#.
.....#.#.....
"""),
    ("Big amphora", """
...#####...
....###....
....###....
...#####...
#..#####..#
#.#######.#
#.#######.#
##.#####.##
.#########.
.#########.
..#######..
..#######..
...#####...
....###....
.#########.
"""),
    ("Big anchor", """
......#......
.....###.....
......#......
..#########..
......#......
......#......
......#......
#.....#.....#
##....#....##
###...#...##.
..##..#..##..
...#######...
....#####....
.....###.....
......#......
"""),
    ("Lighthouse tower", """
.....#.....
...#####...
..#######..
..#.###.#..
..#######..
...#####...
....###....
....###....
...#####...
...#.#.#...
...#####...
...#####...
..#######..
..#.###.#..
.#########.
"""),
    ("Sea turtle", """
......##......
.....####.....
..#..####..#..
.###.####.###.
..####..####..
.##.######.##.
...########...
..##########..
..##########..
...########...
....######....
.....####.....
"""),
    ("Ship wheel", """
.......#.......
.......#.......
.....#####.....
...###.#.###...
...##..#..##...
..##.#.#.#.##..
..#...###...#..
###############
..#...###...#..
..##.#.#.#.##..
...##..#..##...
...###.#.###...
.....#####.....
.......#.......
.......#.......
"""),
    ("Great dolphin", """
.........##.#..
........####...
......#######..
....##########.
..############.
.#############.
##############.
#.####.########
...##..#######.
.........####..
..........##...
"""),
    ("Fishing boat", """
.......#.......
......##.......
.....###.......
....####.......
...#####.#.#...
..######..##...
.#######.###...
#########.#....
...............
###############
.#############.
..###########..
...#########...
"""),
]


def compute_difficulty(solution):
    """Returns how hard a solved picture is: the work of a player who goes through the rows and the
    columns again and again and never guesses.

    Every step, where a line gives something new, is 1. A step that needs the empty cells that are
    known already, and not only the filled ones, is 2 more. Every pass over all the lines is 5. It is
    an estimate: players don't work in that order, and some like a hard step more than an easy one.
    """
    return solution.steps + 2 * solution.hard + 5 * solution.passes


def make_level(name, art):
    """Returns the difficulty and the rows of a picture. Stops if logic can't solve it."""
    rows = art.split()
    if len({len(row) for row in rows}) != 1:
        raise ValueError(f"{name}: the rows are not all of the same length")
    solution = solve_grid([get_clues(row) for row in rows], [get_clues(column) for column in get_columns(rows)])
    if not solution.solved:
        raise ValueError(f"{name}: logic does not solve it, so it needs a guess or has more than one solution")
    return compute_difficulty(solution), name, rows


def write_level(difficulty, name, rows):
    """Returns the line of a level in levels.txt."""
    return " ".join([str(difficulty), name.replace(" ", "_"), *rows])


def main():
    levels = [make_level(name, art) for name, art in PICTURES]
    # Equally hard pictures come in the order of their size, then of their name.
    levels.sort(key=lambda level: (level[0], len(level[2]) * len(level[2][0]), level[1]))
    lines = [write_level(*level) for level in levels]
    with LEVELS_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join([HEADER, *lines, ""]))
    print(f"Wrote {len(lines)} levels to {LEVELS_FILE.name}.")


if __name__ == "__main__":
    main()
