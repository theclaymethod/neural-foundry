"""Small register machines that run inside GSUB and print through GPOS.

An equals sign after a complete expression unrolls into zero-width registers.
Each lookup opens a filtering set holding only the registers it works on, so the
program reads operands and carries by name instead of by distance in the text.
"""

import re
import string

from ..compiler import SmartFontPlugin
from .annotations import (
    ON_CHIP,
    PAD,
    TOP,
    attach,
    chain,
    chip,
    piece,
)

DIGITS = 4
PLACES = 6
# Source unit, target unit, factor and offset, each scaled by ten to PLACES.
UNITS = {
    "km": ("mi", 621371, 0),
    "mi": ("km", 1609344, 0),
    "kg": ("lb", 2204623, 0),
    "lb": ("kg", 453592, 0),
    "C": ("F", 1800000, 32000000),
}
OPERATORS = {"+": "add", "-": "sub", "*": "mul", "x": "mul"}
TASK_LIMIT = 12


def evaluate(expression):
    """Reference semantics. The compiled font must print exactly this."""
    text = expression.replace(" ", "")
    match = re.fullmatch(r"(\d{1,4})([-+*x])(\d{1,4})=", text)
    if match:
        a, op, b = int(match[1]), match[2], int(match[3])
        return str({"+": a + b, "-": a - b}.get(op, a * b))
    match = re.fullmatch(r"(\d{1,4})(km|mi|kg|lb|C)=", text)
    if not match:
        return None
    target, factor, offset = UNITS[match[2]]
    tenths = (int(match[1]) * factor + offset + 5 * 10 ** (PLACES - 2)) // 10 ** (
        PLACES - 1
    )
    return f"{tenths // 10}.{tenths % 10}{target}"


def calculator():
    name = "calculator"

    def emit(c, ink, tags):
        digits = [c.cmap[x] for x in string.digits]
        digit = c.group(digits)
        equals, space = c.cmap["="], c.cmap[" "]
        columns = PLACES + DIGITS + 1

        kinds = {k: c.mark() for k in ("add", "sub", "mul", *UNITS)}
        blank = {(r, i): c.mark() for r in "AB" for i in range(DIGITS)}
        held = {(r, i): [c.mark() for _ in digits] for r in "AB" for i in range(DIGITS)}
        # Consecutive glyph IDs make each addition a constant glyph ID delta. Each
        # kind adds in its own registers, so the lookups of every other kind stop
        # at the first glyph. Browsers cap the work a shaper may do.
        top = DIGITS * 81 + 40
        limits = {**dict.fromkeys(kinds, 60), "mul": top}
        totals = {k: [c.mark() for _ in range(n + 1)] for k, n in limits.items()}
        column = {k: [c.mark() for _ in range(columns)] for k in kinds}
        every_total = [(n, g) for row in totals.values() for n, g in enumerate(row)]
        carries = [c.mark() for _ in range(top // 10 + 1)]

        exits, entries = {}, {}

        def printed(text, left=0, right=0):
            glyph, w = piece(c, ink, text, left, right)
            exits[glyph], entries[glyph] = (0, 0), (w, 0)
            return glyph

        place = [printed(x) for x in string.digits]
        point = printed(".")
        minus = printed("-", left=PAD)
        end = printed("", left=PAD)
        start = printed("", right=PAD)
        labels = {u: printed(UNITS[u][0], right=PAD) for u in UNITS}
        faded, borrow, zero = (c.mark() for _ in range(3))
        flipped = [c.mark() for _ in digits]

        def unroll(kind, target):
            regs = [kinds[kind], *(blank["A", i] for i in range(DIGITS))]
            if kind not in UNITS:
                regs += [blank["B", i] for i in range(DIGITS)]
            count = columns if kind in UNITS else 2 * DIGITS
            regs += [labels.get(kind, start), *column[kind][:count], end]
            return c.lookup([f"sub {target} by {target} {' '.join(regs)};"], None)

        def number(size):
            return " ".join([digit] * size)

        operators = {}
        for symbol, kind in OPERATORS.items():
            operators.setdefault(kind, []).append(c.cmap[symbol])
        if "×" in c.cmap:
            operators["mul"].append(c.cmap["×"])
        blocked = c.chars(string.ascii_letters + string.digits + ".,+-*/=()")
        joined = c.chars("+-*/")
        operator = {kind: c.group(glyphs) for kind, glyphs in operators.items()}
        any_operator = c.group(g for glyphs in operators.values() for g in glyphs)
        shapes = []
        for size in range(DIGITS, 0, -1):
            for kind, op in operator.items():
                for other in range(DIGITS, 0, -1):
                    for gap in ("", f" {space}"):
                        tail = f"{gap} {op}{gap} {number(other)}{gap}"
                        shapes.append((kind, size, tail))
            for unit in UNITS:
                letters = " ".join(c.cmap[x] for x in unit)
                for gap in ("", f" {space}"):
                    shapes.append((unit, size, f" {letters}{gap}"))
        expand = {kind: unroll(kind, equals) for kind in kinds}
        rules = []
        for kind, size, tail in shapes:
            body = f"{number(size)}{tail}"
            rules += [
                f"ignore sub {blocked} {body} {equals}';",
                f"ignore sub {digit} {joined} {space} {body} {equals}';",
                f"ignore sub {digit} {space} {joined} {space} {body} {equals}';",
                f"sub {body} {equals}' lookup {expand[kind]};",
            ]
        c.lookup(rules)

        def load(register, i, tails):
            empty = blank[register, i]
            store = [c.mapping([(empty, g)]) for g in held[register, i]]
            after = " ".join([digit] * i)
            c.lookup(
                [
                    f"sub {g} {after}{tail} {equals} {empty}' lookup {move};"
                    for tail in tails
                    for g, move in zip(digits, store)
                ],
                flag=c.beside([empty]),
            )

        first = dict.fromkeys(
            tail.replace(operator[kind], any_operator) if kind in operator else tail
            for kind, _, tail in shapes
        )
        for i in range(DIGITS):
            load("A", i, first)
            load("B", i, ("", f" {space}"))

        plus = {}

        def adding(n):
            if n not in plus:
                plus[n] = c.mapping(
                    pair for row in totals.values() for pair in zip(row, row[n:])
                )
            return plus[n]

        open_total = {k: c.group(row) for k, row in totals.items()}

        def accumulate(kind, sources, amounts):
            """Add a constant to the open column for each matching register."""
            c.lookup(
                [
                    f"sub {' '.join([kinds[kind], *seen])} {open_total[kind]}' lookup {adding(n)};"
                    for seen, n in amounts
                    if n
                ],
                flag=c.tape([kinds[kind], *sources, *totals[kind]]),
            )

        products = {}

        def times(x, j):
            """Add x times the second operand's digit j. Two short searches cost
            a shaper far less than one table of 81 products."""
            if (x, j) not in products:
                b = held["B", j]
                products[x, j] = c.lookup(
                    [
                        f"sub {b[y]} {open_total['mul']}' lookup {adding(x * y)};"
                        for y in range(1, 10)
                    ],
                    None,
                    c.tape([*b, *totals["mul"]]),
                )
            return products[x, j]

        number_now = c.group(g for _, g in every_total)
        split = c.lookup(
            [f"sub {g} by {place[n % 10]} {carries[n // 10]};" for n, g in every_total],
            None,
        )
        hide = c.mapping((g, carries[n // 10]) for n, g in every_total)
        split_point = c.lookup(
            [
                f"sub {g} by {place[n % 10]} {point} {carries[n // 10]};"
                for n, g in every_total
            ],
            None,
        )
        units = c.group(kinds[u] for u in UNITS)
        origin = [start, *labels.values()]
        for k in range(columns):
            opening = [(column[kind][k], totals[kind][0]) for kind in kinds]
            c.mapping(opening, "calt", c.tape([g for g, _ in opening]))
            if k < DIGITS:
                a, b = held["A", k], held["B", k]
                for kind in ("add", "sub"):
                    accumulate(kind, a, [([g], n) for n, g in enumerate(a)])
                accumulate("add", b, [([g], n) for n, g in enumerate(b)])
                # Subtract by adding the ten's complement of the second operand.
                missing = [(blank["B", k], 9), *((g, 9 - n) for n, g in enumerate(b))]
                once = int(k == 0)
                accumulate(
                    "sub",
                    [blank["B", k], *b],
                    [([g], n + once) for g, n in missing],
                )
            for i in range(DIGITS):
                j = k - i
                if 0 <= j < DIGITS:
                    a, any_b = held["A", i], c.group(held["B", j])
                    c.lookup(
                        [
                            f"sub {kinds['mul']} {a[x]} {any_b} {open_total['mul']}' lookup {times(x, j)};"
                            for x in range(1, 10)
                        ],
                        flag=c.tape([kinds["mul"], *a, *held["B", j], *totals["mul"]]),
                    )
            for unit, (_, factor, offset) in UNITS.items():
                for i in range(DIGITS):
                    a = held["A", i]
                    groups = {}
                    for n, g in enumerate(a):
                        part = n * 10**i * factor // 10**k % 10
                        groups.setdefault(part, []).append(g)
                    if set(groups) != {0}:
                        accumulate(
                            unit,
                            a,
                            [([c.group(gs)], n) for n, gs in groups.items()],
                        )
                constant = (offset + 5 * 10 ** (PLACES - 2)) // 10**k % 10
                if constant:
                    accumulate(unit, [], [([], constant)])
            c.lookup(
                [
                    f"sub {g} {number_now}' lookup {adding(n)};"
                    for n, g in enumerate(carries)
                    if n
                ],
                flag=c.tape([*carries, *(g for _, g in every_total), *origin]),
            )
            kind = split_point if k == PLACES - 1 else hide if k < PLACES else split
            c.lookup(
                [
                    f"sub {units} {number_now}' lookup {kind};",
                    f"sub {number_now}' lookup {split};",
                ],
                flag=c.tape([*kinds.values(), *(g for _, g in every_total)]),
            )
        for regs in (carries, blank.values(), *held.values()):
            c.discard(regs)

        # The column above a subtraction holds 1, or 0 when the result went below
        # zero. Then negate the digits and print a sign instead of the plain end.
        sign = c.group([place[0], place[1]])
        any_place = c.group(place)
        below = " ".join([any_place] * DIGITS)
        settle = c.mapping([(place[1], place[0]), (place[0], borrow)])
        c.lookup(
            [f"sub {kinds['sub']} {start} {below} {sign}' lookup {settle};"],
            flag=c.tape([kinds["sub"], start, borrow, *place]),
        )
        tens = c.mapping([(place[0], zero), *zip(place[1:], reversed(flipped[1:]))])
        nines = c.mapping(zip(place, reversed(flipped)))
        untouched = c.group([start, zero])
        started = c.group(flipped)
        rules = []
        for left in range(DIGITS):
            ahead = " ".join([any_place] * left)
            rules += [
                f"sub {untouched} {any_place}' lookup {tens} {ahead} {borrow};",
                f"sub {started} {any_place}' lookup {nines} {ahead} {borrow};",
            ]
        c.lookup(rules, flag=c.tape([start, zero, borrow, *place, *flipped]))
        negate = c.mapping([(end, minus)])
        high = " ".join([any_place] * (DIGITS - 1))
        c.lookup(
            [f"sub {borrow} {high} {end}' lookup {negate};"],
            flag=c.tape([borrow, end, *place]),
        )
        c.mapping(
            [(borrow, place[0]), (zero, place[0]), *zip(flipped, place)],
            "calt",
            c.tape([borrow, zero, *flipped]),
        )

        visible = c.tape([*origin, *place, point, end, minus, faded])
        c.lookup(
            [f"rsub {place[0]}' {c.group([end, minus, faded])} by {faded};"],
            flag=visible,
        )
        restore = c.mapping([(faded, place[0])])
        c.lookup(
            [f"sub {c.group([*origin, point])} {faded}' lookup {restore};"],
            flag=visible,
        )
        c.discard([*kinds.values(), faded])

        anchored = {g: entries.pop(g) for g in origin}
        for g, (w, _) in anchored.items():
            attach(c, [g], c.width("=") + 40 - w, TOP, [equals])
        chain(c, exits, entries)
        c.records[name].update(
            printed={
                **dict(zip(place, string.digits)),
                point: ".",
                minus: "-",
                **{labels[u]: UNITS[u][0] for u in UNITS},
            }
        )

    return SmartFontPlugin(
        name, 5, emit, {"chip": ("1f4fd1", "a9c1ff"), "text": ON_CHIP}, registers=True
    )


def task_counter():
    """Count [x] and [ ] along the line and print the tally over each [=]."""
    name = "tasks"

    def emit(c, ink, tags):
        opening, closing = c.cmap["["], c.cmap["]"]
        todo, finished, query, over = (c.mark() for _ in range(4))
        tally = {
            (d, t): c.mark() for t in range(1, TASK_LIMIT + 1) for d in range(t + 1)
        }
        for ch, token in ((" ", todo), ("x", finished), ("=", query)):
            insert = c.lookup([f"sub {closing} by {closing} {token};"], None)
            c.lookup([f"sub {opening} {c.cmap[ch]} {closing}' lookup {insert};"])

        def bump(key, done):
            if key is None:
                return tally[int(done), 1]
            return tally.get((key[0] + done, key[1] + 1), over)

        rules = []
        for key, seen in [*tally.items(), (None, None)]:
            step = c.mapping(
                (token, bump(key, done)) for token, done in ((todo, 0), (finished, 1))
            )
            before = f"{seen} " if seen else ""
            rules.append(f"sub {before}{c.group([todo, finished])}' lookup {step};")
        overflow = c.mapping([(todo, over), (finished, over)])
        rules.insert(0, f"sub {over} {c.group([todo, finished])}' lookup {overflow};")
        c.lookup(rules, flag=c.tape([todo, finished, over, *tally.values()]))

        chips, printed = [], {}

        def tally_chip(text, share):
            glyph, w = chip(c, text, ink["chip"], ink["text"], extra=470)
            track = w - 470 - PAD + 100
            layers = [(c.rect(track, 235, 370, 100), ink["track"])]
            if share:
                layers.append(
                    (c.rect(track, 235, round(370 * share), 100), ink["text"])
                )
            c.layers[glyph] += layers
            chips.append(glyph)
            printed[glyph] = text
            return glyph

        answers = [
            f"sub {seen} {query}' lookup {c.mapping([(query, tally_chip(f'{d}/{t}', d / t))])};"
            for (d, t), seen in tally.items()
        ]
        many = tally_chip(f"{TASK_LIMIT}+", 0)
        answers.append(f"sub {over} {query}' lookup {c.mapping([(query, many)])};")
        none = tally_chip("0/0", 0)
        answers.append(f"sub {query}' lookup {c.mapping([(query, none)])};")
        c.lookup(answers, flag=c.tape([query, over, *tally.values()]))
        c.discard([*tally.values(), over])

        boxes = {x: c.paint(x, "ghost", ink["box"]) for x in "[] ="}
        checked = {x: c.paint(x, "ghost", ink["chip"]) for x in "[x]"}
        for ch, forms in ((" ", boxes), ("=", boxes), ("x", checked)):
            paint = c.mapping((c.cmap[x], g) for x, g in forms.items())
            body = " ".join(f"{c.cmap[x]}' lookup {paint}" for x in ("[", ch, "]"))
            c.lookup([f"sub {body};"])
        attach(c, chips, -c.width("]") * 2, TOP, [closing, boxes["]"]])
        c.records[name]["printed"] = printed

    palette = {
        "chip": ("14764a", "7be0a6"),
        "track": ("5c9f80", "3f8f66"),
        "box": ("71727a", "b5b7bf"),
        "text": ON_CHIP,
    }
    return SmartFontPlugin(name, 6, emit, palette, registers=True)
