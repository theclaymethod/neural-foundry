"""Whole worlds drawn below a line of text: cellular automata and a maze game."""

import colorsys
import re
from collections import deque

from fontTools.pens.ttGlyphPen import TTGlyphPen

from ..compiler import SmartFontPlugin
from .annotations import attach, chip
from .heads import LETTERS

BLOCK = 8
BLOCKS = 4
GENERATIONS = BLOCK * BLOCKS
CELL = 600
FIRST_ROW = -190


def evolve(rule, row, steps=GENERATIONS):
    """Reference semantics: every later row, with zeros beyond both edges."""
    rows = []
    for _ in range(steps):
        wide = [0, *row, 0]
        row = [
            rule >> (4 * wide[i] + 2 * wide[i + 1] + wide[i + 2]) & 1
            for i in range(len(row))
        ]
        rows.append(row)
    return rows


def ramp(light):
    """Walk from vermilion through violet to blue, one color per generation."""
    colors = []
    for step in range(GENERATIONS):
        hue = (0.03 - 0.45 * step / (GENERATIONS - 1)) % 1
        r, g, b = colorsys.hls_to_rgb(hue, 0.47 if light else 0.66, 0.78)
        colors.append("".join(f"{round(255 * v):02x}" for v in (r, g, b)))
    return colors


def automaton():
    """Grow any of the 256 elementary rules under a typed row of zeros and ones.

    Each cell carries the rule as two hex digits plus a register of recent bits.
    One lookup per generation reads both neighbors and the rule, then appends a
    bit. Every eighth generation the register is drawn as one glyph. Browsers cap
    the glyphs a shaper may visit, so cells must stay this close together.
    """
    name = "automaton"

    def emit(c, ink, tags):
        digits = [c.cmap[str(n)] for n in range(10)]
        spell = lambda text: " ".join(c.cmap[x] for x in text)
        colon, space = c.cmap[":"], c.cmap[" "]

        parts = [[c.mark() for _ in digits] for _ in range(3)]
        for place, marks in enumerate(parts):
            insert = [c.lookup([f"sub {colon} by {colon} {m};"], None) for m in marks]
            every = c.group(digits)
            c.lookup(
                [
                    f"sub {spell('rule')} "
                    + " ".join([every] * (size - 1 - place) + [d] + [every] * place)
                    + f" {colon}' lookup {insert[n]};"
                    for size in range(3, place, -1)
                    for n, d in enumerate(digits)
                ]
            )
        rules = [c.mark() for _ in range(256)]
        loose = [m for marks in parts for m in marks]
        # The marks share one colon, so joining them leaves every caret in place.
        c.lookup(
            [
                f"sub {' '.join(marks[int(d)] for marks, d in zip(parts[len(text) - 1 :: -1], text))} by {rules[n]};"
                for n in range(255, -1, -1)
                for text in [str(n)]
            ],
            flag=c.beside(loose),
        )
        c.discard(loose)
        high, low = ([c.mark() for _ in range(16)] for _ in range(2))
        c.lookup(
            [f"sub {r} by {high[n >> 4]} {low[n & 15]};" for n, r in enumerate(rules)],
            flag=c.beside(rules),
        )

        cells = []
        for bit in range(2):
            width = c.width(str(bit))
            pen = TTGlyphPen(c.font["glyf"])
            pen.addComponent(
                digits[bit], (1, 0, 0, 1, round((CELL - width) / 2 * c.scale), 0)
            )
            shape = c.add(pen.glyph(), 0)
            pen = TTGlyphPen(c.font["glyf"])
            pen.addComponent(shape, (1, 0, 0, 1, 0, 0))
            cell = c.add(pen.glyph(), round(CELL * c.scale))
            c.layers[cell] = [(shape, ink["on" if bit else "off"])]
            cells.append(cell)
        become = c.mapping(zip(digits, cells))
        typed, placed = c.group(digits[:2]), c.group(cells)
        nibbles = c.group(high), c.group(low)
        c.lookup(
            [
                f"sub {' '.join(nibbles)} {space} {typed}' lookup {become};",
                f"sub {placed} {typed}' lookup {become};",
            ],
            flag=c.beside([*high, *low]),
        )

        # A register holds the last bit of the previous block and up to 8 more.
        size = [2 << n for n in range(BLOCK + 1)]
        registers = [[c.mark() for _ in range(n)] for n in size]
        slots = c.mark(), c.mark()
        c.lookup(
            [
                f"sub {cell} by {cell} {' '.join(slots)} {registers[0][bit]};"
                for bit, cell in enumerate(cells)
            ]
        )
        for slot, marks in zip(slots, (high, low)):
            c.lookup(
                [f"sub {m} {slot}' lookup {c.mapping([(slot, m)])};" for m in marks],
                flag=c.tape([*marks, slot]),
            )

        steps = []
        for n in range(BLOCK):
            now, after = registers[n], registers[n + 1]
            append = [
                c.mapping((g, after[2 * i + bit]) for i, g in enumerate(now))
                for bit in range(2)
            ]
            mine = [c.group(now[bit::2]) for bit in range(2)]
            # The left neighbor has moved on, so read its second to last bit.
            left = c.group(g for i, g in enumerate(after) if i >> 1 & 1)
            asks = [
                c.group(
                    m
                    for digit, m in enumerate(high if k & 4 else low)
                    if digit >> (k & 3) & 1
                )
                for k in range(8)
            ]
            rules = []
            for k in (7, 5, 6, 4, 3, 1, 2, 0):
                before = left if k & 4 else ""
                beyond = f"{' '.join(nibbles)} {mine[1]}" if k & 1 else ""
                asked = (
                    f"{asks[k]} {nibbles[1]}" if k & 4 else f"{nibbles[0]} {asks[k]}"
                )
                for rule, bit in ((asked, 1), (" ".join(nibbles), 0)):
                    rules.append(
                        f"sub {before} {rule} {mine[k >> 1 & 1]}' lookup {append[bit]} {beyond};"
                    )
            steps.append((rules, c.tape([*high, *low, *now, *after])))

        def square(row):
            y = FIRST_ROW - CELL * (row + 1)
            return c.rect(18, y + 18, CELL - 36, CELL - 36)

        grid = {}
        for block in range(BLOCKS):
            for rules, flag in steps:
                c.lookup(rules, flag=flag)
            drawn = {}
            for bits in range(1, 1 << BLOCK):
                rows = [
                    block * BLOCK + n
                    for n in range(BLOCK)
                    if bits >> (BLOCK - 1 - n) & 1
                ]
                drawn[bits] = c.mark(None, [(square(r), ink[f"row{r}"]) for r in rows])
                grid[drawn[bits]] = rows
            c.lookup(
                [
                    f"sub {g} by {drawn.get(i & 255, '')} {registers[0][i & 1]};"
                    for i, g in enumerate(registers[-1])
                ],
                flag=c.beside(registers[-1]),
            )
        c.discard([*high, *low, *registers[0]])
        attach(c, grid, 0, 0, cells)
        c.records[name].update(cells=cells, grid=grid)

    palette = {
        "on": ("c8371b", "ff8a66"),
        "off": ("a8a294", "66635c"),
        **{f"row{i}": pair for i, pair in enumerate(zip(ramp(True), ramp(False)))},
    }
    return SmartFontPlugin(name, 1, emit, palette, registers=True)


MAZE = (
    "##############",
    "#@.#...#..*..#",
    "#..#.#.#.###.#",
    "#.##.#...#...#",
    "#....#*#.#.###",
    "#k##...#...D>#",
    "##############",
)
KEYS = {"w": (0, -1), "a": (-1, 0), "s": (0, 1), "d": (1, 0)}
PATROL = ((8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 4), (8, 3), (8, 2))
MOVES = 120


def find(sign):
    return [
        (x, y) for y, row in enumerate(MAZE) for x, at in enumerate(row) if at == sign
    ]


START, KEY, DOOR, EXIT = (find(sign)[0] for sign in "@kD>")
GEMS = find("*")


def step(state, move):
    """One turn: the cat moves or bumps, then the ghost takes a step."""
    if state in ("caught", "escaped"):
        return state
    at, key, gems, phase = state
    to = at[0] + KEYS[move][0], at[1] + KEYS[move][1]
    if MAZE[to[1]][to[0]] == "#" or (to == DOOR and not key):
        to = at
    later = (phase + 1) % len(PATROL)
    if to == PATROL[later] or (to == PATROL[phase] and at == PATROL[later]):
        return "caught"
    if to == EXIT:
        return "escaped" if len(gems) == len(GEMS) else (to, key, gems, later)
    return to, key or to == KEY, gems | ({to} & {*GEMS}), later


OPENING = START, False, frozenset(), 0


def reachable():
    """Every state the game can enter, each with the shortest way there."""
    found, queue = {OPENING: ""}, deque([OPENING])
    while queue:
        state = queue.popleft()
        for move in KEYS:
            after = step(state, move)
            if after not in found:
                found[after] = found[state] + move
                queue.append(after)
    return found


def explore(text):
    """Reference semantics: the state after every typed move."""
    match = re.search(r"(?<![A-Za-z])maze: ?([wasd]*)", text)
    if not match:
        return None
    state = OPENING
    for move in match[1][:MOVES]:
        state = step(state, move)
    return state


CAT = (
    "o......o",
    "oo....oo",
    "oooooooo",
    "owkoowko",
    "oooooooo",
    "oooppooo",
    ".oooooo.",
    "..o..o..",
)
GHOST = (
    "..gggg..",
    ".gggggg.",
    "gwwggwwg",
    "gwbggwbg",
    "gggggggg",
    "gggggggg",
    "gggggggg",
    "g.gg.gg.",
)
KEY_ART = (
    "........",
    ".yy.....",
    "y..y....",
    "y..yyyyy",
    ".yy..y.y",
    "........",
)
GEM_ART = ("........", "..cccc..", ".cwcccc.", ".wccccc.", "..cccc..", "...cc...")
DOOR_ART = (
    "tttttttt",
    "tddddddt",
    "tddddddt",
    "tddddydt",
    "tddddydt",
    "tddddddt",
    "tddddddt",
    "tddddddt",
)
EXIT_ART = (
    "eeeeeeee",
    "e......e",
    "e......e",
    "e..ee..e",
    "e..ee..e",
    "e......e",
    "e......e",
    "eeeeeeee",
)
TILE, UNIT = 8, 92
SHELF = 260


def maze():
    """A game whose save file is the line you type. Backspace is undo."""
    name = "maze"

    def emit(c, ink, tags):
        size = UNIT * c.scale
        drop = -(SHELF + 40)

        wide, tall = len(MAZE[0]) * TILE * UNIT, len(MAZE) * TILE * UNIT

        def frame(pen):
            """Give a sprite the board's bounds with two specks in its corners.

            A GPU draws large and small glyphs in separate passes, which would
            paint the board over the cat. Equal bounds keep them in one pass.
            """
            for x, y in ((0, drop - tall), (wide - 1, drop - 1)):
                x, y = round(x * c.scale), round(y * c.scale)
                pen.moveTo((x, y))
                for point in ((x, y + 1), (x + 1, y + 1), (x + 1, y)):
                    pen.lineTo(point)
                pen.closePath()

        def art(rows, places, key):
            """Runs of one color, drawn at each tile as a single glyph."""
            pen = TTGlyphPen(None)
            frame(pen)
            for tx, ty in places:
                for y, row in enumerate(rows):
                    for run in re.finditer(key + "+", row):
                        x0, x1 = (round((tx * TILE + x) * size) for x in run.span())
                        y0, y1 = (
                            round(drop * c.scale - (ty * TILE + y + d) * size)
                            for d in (1, 0)
                        )
                        pen.moveTo((x0, y0))
                        for point in ((x0, y1), (x1, y1), (x1, y0)):
                            pen.lineTo(point)
                        pen.closePath()
            return c.add(pen.glyph(), 0)

        def layers(rows, *places):
            keys = dict.fromkeys(x for x in "".join(rows) if x != ".")
            return [(art(rows, places, key), ink[key]) for key in keys]

        def sprite(rows, *places):
            return c.mark(None, layers(rows, *places))

        walls = find("#")
        brick = ("mmmmmmmm", *["nnnnnnnn"] * 7)
        speck = ("........",) * 3 + ("...f....",) + ("........",) * 4
        floor = [p for sign in "@.*k>D" for p in find(sign)]
        board = c.mark(
            None,
            [
                (c.rect(0, drop - tall, wide, tall), ink["floor"]),
                *layers(speck, *floor),
                *layers(brick, *walls),
                *layers(EXIT_ART, EXIT),
            ],
        )
        door, key = sprite(DOOR_ART, DOOR), sprite(KEY_ART, KEY)
        gems = {p: sprite(GEM_ART, p) for p in GEMS}
        ghosts = {p: sprite(GHOST, p) for p in dict.fromkeys(PATROL)}
        cats = {p: sprite(CAT, p) for p in floor}
        held = c.mark(None, layers(KEY_ART, (len(MAZE[0]) + 0.4, 0)))
        bagged = [
            c.mark(
                None, layers(GEM_ART, *((len(MAZE[0]) + 0.4, 1 + i) for i in range(n)))
            )
            for n in range(1, len(GEMS) + 1)
        ]
        ends = {}
        for state, text, fill in (
            ("escaped", "ESCAPED", ink["won"]),
            ("caught", "CAUGHT", ink["lost"]),
        ):
            ends[state], w = chip(c, text, fill, ink["floor"])
            big = 1.9
            edge = TTGlyphPen(None)
            frame(edge)
            c.layers[ends[state]] = [(c.add(edge.glyph(), 0), fill)] + [
                (scaled(c, g, big, (wide - w * big) / 2, drop - tall / 2 - 540), color)
                for g, color in c.layers[ends[state]]
            ]

        def scene(state):
            if state in ends:
                return [board, ends[state]]
            at, has, taken, phase = state
            return [
                board,
                *([held] if has else [door, key]),
                *(gems[p] for p in GEMS if p not in taken),
                *([bagged[len(taken) - 1]] if taken else []),
                cats[at],
                ghosts[PATROL[phase]],
            ]

        states = {state: c.mark() for state in reachable()}
        moves = {k: c.mark() for k in KEYS}
        spent = c.mark()
        colon, space = c.cmap[":"], c.cmap[" "]
        begin = c.lookup([f"sub {colon} by {colon} {states[OPENING]};"], None)
        head = " ".join(c.cmap[x] for x in "maze")
        c.lookup(
            [
                f"ignore sub {c.chars(LETTERS)} {head} {colon}';",
                f"sub {head} {colon}' lookup {begin};",
            ]
        )
        arrows = {k: arrow(c, k, ink["arrow"]) for k in KEYS}
        letters, drawn = c.chars("wasd"), c.group(arrows.values())
        turn = c.mapping((c.cmap[k], g) for k, g in arrows.items())
        c.lookup(
            [
                f"sub {states[OPENING]} {space} {letters}' lookup {turn};",
                f"sub {states[OPENING]} {letters}' lookup {turn};",
                f"sub {drawn} {letters}' lookup {turn};",
            ],
            flag=c.beside([states[OPENING]]),
        )
        c.lookup([f"sub {g} by {g} {moves[k]};" for k, g in arrows.items()])
        # The state stays on the colon. Each lookup spends the next move on it.
        apply = {
            k: c.mapping((g, states[step(state, k)]) for state, g in states.items())
            for k in KEYS
        }
        spend = c.mapping([(m, spent) for m in moves.values()])
        every = c.group(states.values())
        tape = c.tape([*states.values(), *moves.values()])
        rules = [
            f"sub {every}' lookup {apply[k]} {m}' lookup {spend};"
            for k, m in moves.items()
        ]
        for _ in range(MOVES):
            c.lookup(rules, flag=tape)
        c.discard([spent, *moves.values()])
        c.lookup(
            [f"sub {g} by {' '.join(scene(state))};" for state, g in states.items()],
            flag=c.beside(states.values()),
        )
        scenery = {
            board: "maze",
            door: "locked door",
            key: "key",
            held: "holding the key",
            **{g: f"gem at {x},{y}" for (x, y), g in gems.items()},
            **{g: f"{n} gems" for n, g in enumerate(bagged, 1)},
            **{g: f"ghost at {x},{y}" for (x, y), g in ghosts.items()},
            **{g: f"cat at {x},{y}" for (x, y), g in cats.items()},
            **{g: state for state, g in ends.items()},
        }
        first = -sum(c.width(x) for x in "maze")
        attach(c, scenery, first, 0, [colon])
        c.records[name].update(sprites=scenery, arrows=arrows)

    palette = {
        "floor": ("17181b", "17181b"),
        "f": ("34363d", "34363d"),
        "m": ("6f7480", "6f7480"),
        "n": ("474b55", "474b55"),
        "k": ("0c0c0e", "0c0c0e"),
        "o": ("f0954a", "f0954a"),
        "w": ("ffffff", "ffffff"),
        "p": ("8a2f3a", "8a2f3a"),
        "g": ("b9a5ff", "b9a5ff"),
        "b": ("22183f", "22183f"),
        "y": ("ffcf4a", "ffcf4a"),
        "c": ("46d3a4", "46d3a4"),
        "t": ("7a4a25", "7a4a25"),
        "d": ("b06f38", "b06f38"),
        "e": ("8fe07a", "8fe07a"),
        "arrow": ("c8371b", "ff8a66"),
        "won": ("8fe07a", "8fe07a"),
        "lost": ("ff7a70", "ff7a70"),
    }
    return SmartFontPlugin(name, 2, emit, palette, registers=True)


def scaled(c, glyph, factor, x, y):
    pen = TTGlyphPen(c.font["glyf"])
    pen.addComponent(
        glyph, (factor, 0, 0, factor, round(x * c.scale), round(y * c.scale))
    )
    return c.add(pen.glyph(), 0)


def arrow(c, move, color):
    """Draw a move as an arrow that keeps the width of a digit cell."""
    points = (
        (-60, -230),
        (-60, 40),
        (-190, 40),
        (0, 260),
        (190, 40),
        (60, 40),
        (60, -230),
    )
    turned = {
        "w": lambda x, y: (x, y),
        "s": lambda x, y: (-x, -y),
        "a": lambda x, y: (-y, x),
        "d": lambda x, y: (y, -x),
    }[move]
    shape = c.shape(*((300 + x, 350 + y) for x, y in (turned(*p) for p in points)))
    pen = TTGlyphPen(c.font["glyf"])
    pen.addComponent(shape, (1, 0, 0, 1, 0, 0))
    name = c.add(pen.glyph(), round(CELL * c.scale))
    c.layers[name] = [(shape, color)]
    return name
