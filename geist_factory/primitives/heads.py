"""Lower voting heads to GSUB: read each word both ways, add votes, pick a class.

One scratch register follows every letter, and each head reuses it. Forward
heads run as chaining substitutions. Backward heads run as reverse chaining
substitutions, the one lookup type that walks text from the end. Every head then
adds its votes to totals parked after the word.
"""

import string

from ..compiler import SmartFontPlugin
from .annotations import ON_CHIP, above_words, chip, start_of_run
from .word_rules import STYLES

LIMIT = 63
LETTERS = string.ascii_letters
ON_HIGHLIGHT = ("171614", "ffffff")


def clamp(n):
    return max(-LIMIT, min(LIMIT, n))


def elect(model, word):
    """Reference semantics. The compiled font must agree on every word."""
    letters = [ord(x) - 97 for x in word.lower()]
    totals = list(model["bias"])
    for heads, order in (
        (model["forward"], letters),
        (model["backward"], letters[::-1]),
    ):
        for head in heads:
            state = 0
            for x in order:
                state = head["next"][state][x]
            totals = [clamp(a + b) for a, b in zip(totals, head["votes"][state])]
    best = max(totals)
    return totals.index(best) + 1 if best > 0 else 0


def validate_heads(model, outputs):
    def integers(values, size, low, high):
        return len(values) == size and all(
            type(v) is int and low <= v <= high for v in values
        )

    heads = [*model["forward"], *model["backward"]]
    if (
        not 1 <= len(heads) <= 64
        or not integers(model["bias"], outputs, -56, 56)
        or not all(
            set(head) == {"next", "votes"}
            and len(head["next"]) == len(head["votes"]) == 9
            and all(integers(row, 26, 1, 8) for row in head["next"])
            and all(integers(row, outputs, -7, 7) for row in head["votes"])
            for head in heads
        )
    ):
        raise ValueError("Invalid voting heads")


def settle_pair(c, earlier, later, fence):
    """Delete the smaller total, or the later one on a tie.

    Comparing the high digit first and the low digit second keeps every rule on
    disjoint glyph classes, which OpenType stores as one compact subtable.
    """
    lose = c.lookup([f"sub {g} by NULL;" for g in [*earlier, *later]], None)
    flag = c.tape([*earlier, *later, fence])
    high = [
        [c.group(row[i : i + 8]) for i in range(0, LIMIT, 8)]
        for row in (earlier, later)
    ]
    low = [[c.group(row[i::8]) for i in range(8)] for row in (earlier, later)]
    order = [(a, b) for a in range(8) for b in range(8)]
    c.lookup(
        [f"sub {high[0][a]} {high[1][b]}' lookup {lose};" for a, b in order if a > b],
        flag=flag,
    )
    c.lookup(
        [f"sub {high[0][a]}' lookup {lose} {high[1][b]};" for a, b in order if a < b],
        flag=flag,
    )
    c.lookup(
        [f"sub {low[0][a]} {low[1][b]}' lookup {lose};" for a, b in order if a >= b],
        flag=flag,
    )
    c.lookup([f"sub {c.group(earlier)}' lookup {lose} {c.group(later)};"], flag=flag)


def read_words(c, model):
    """Leave one register after each word that names its elected class."""
    outputs = len(model["bias"])
    letters = c.chars(LETTERS)
    blank, fence = c.mark(), c.mark()
    state = [c.mark() for _ in range(8)]
    totals = [[c.mark() for _ in range(2 * LIMIT + 1)] for _ in range(outputs)]
    codes = [c.mark() for _ in range(outputs + 1)]
    states, scratch = c.group(state), c.beside([blank, *state])

    opening = [row[LIMIT + b] for row, b in zip(totals, model["bias"])]
    park = c.lookup(
        [
            f"sub {g} by {g} {' '.join([*opening, fence])};"
            for g in map(c.cmap.get, LETTERS)
        ],
        None,
    )
    c.lookup([f"ignore sub {letters}' {letters};", f"sub {letters}' lookup {park};"])
    c.lookup([f"sub {g} by {g} {blank};" for g in map(c.cmap.get, LETTERS)])

    enter = [c.mapping([(blank, g)]) for g in state]
    clear = c.mapping((g, blank) for g in state)
    plus = {}

    def shift(k, n):
        """Add n to a running total, saturating at both ends."""
        if (k, n) not in plus:
            row = totals[k]
            plus[k, n] = c.mapping(
                (g, row[clamp(i - LIMIT + n) + LIMIT]) for i, g in enumerate(row)
            )
        return plus[k, n]

    def cast(head):
        for k, row in enumerate(totals):
            by_vote = {}
            for g, votes in zip(state, head["votes"][1:]):
                if votes[k]:
                    by_vote.setdefault(votes[k], []).append(g)
            if by_vote:
                c.lookup(
                    [
                        f"sub {c.group(group)} {c.group(row)}' lookup {shift(k, n)};"
                        for n, group in sorted(by_vote.items())
                    ],
                    flag=c.tape([*state, *row]),
                )
        c.mapping([(g, blank) for g in state], "calt", scratch)

    def moves(row):
        """Group the letters that lead to the same next state."""
        targets = {}
        for x in LETTERS:
            targets.setdefault(row[ord(x.lower()) - 97], []).append(x)
        return [(t - 1, c.chars(xs)) for t, xs in sorted(targets.items())]

    for head in model["forward"]:
        rules = [
            f"sub {before} {xs} {blank}' lookup {enter[t]};"
            for before, row in zip(["", *state], head["next"])
            for t, xs in moves(row)
        ]
        first = len(moves(head["next"][0]))
        c.lookup(rules[first:] + rules[:first], flag=scratch)
        c.lookup([f"sub {states}' lookup {clear} {letters};"], flag=scratch)
        cast(head)
    inside = c.group([blank, *state])
    for head in model["backward"]:
        rules = [
            f"rsub {xs} {blank}' {f'{letters} {after}' if after else ''} by {state[t]};"
            for after, row in zip(["", *state], head["next"])
            for t, xs in moves(row)
        ]
        first = len(moves(head["next"][0]))
        c.lookup(rules[first:] + rules[:first], flag=scratch)
        c.lookup([f"sub {inside} {letters} {states}' lookup {clear};"], flag=scratch)
        cast(head)
    c.discard([blank])

    winning = [row[LIMIT + 1 :] for row in totals]
    c.discard(g for row in totals for g in row[: LIMIT + 1])
    for k, later in enumerate(winning):
        for earlier in winning[:k]:
            settle_pair(c, earlier, later, fence)
    c.lookup(
        [
            f"sub {c.group(row)} {fence}' lookup {c.mapping([(fence, code)])};"
            for row, code in zip(winning, codes[1:])
        ]
        + [f"sub {fence}' lookup {c.mapping([(fence, codes[0])])};"],
        # Seeing the code of the word before keeps its winner from leaking here.
        flag=c.tape([*(g for row in winning for g in row), fence, *codes]),
    )
    c.discard(g for row in winning for g in row)
    return codes


def paint_words(c, verdict, forms):
    """Walk back from a verdict register and paint the word before it."""
    painted = c.group(forms.values())
    c.lookup(
        [
            f"rsub {c.chars(forms)}' {c.group([*verdict, *forms.values()])} by {painted};"
        ],
        flag=c.beside(verdict),
    )


def voting_net(model, chips=False):
    from ..recipes.codeshape import SYNTAX

    name, classes = model["name"], model.get("classes")
    if classes:
        if (
            classes[0] != "plain"
            or not 2 <= len(classes) <= 6
            or len(set(classes)) != len(classes)
            or not set(classes[1:]) <= SYNTAX.keys()
        ):
            raise ValueError("Invalid syntax classes")
        palette = {k: SYNTAX[k] for k in classes[1:]}
    else:
        palette = {"mark": STYLES[model["style"]]}
    validate_heads(model, len(palette))
    style = "ghost" if classes else model["style"]
    on_chip = ON_HIGHLIGHT if style == "highlight" else ON_CHIP
    colors = {**palette, "text": on_chip} if chips else palette

    def emit(c, ink, tags):
        styles = {k: {x: c.paint(x, style, ink[k]) for x in LETTERS} for k in palette}
        if classes:
            c.records[name]["classes"] = styles
        else:
            c.records[name]["styled"] = styles["mark"]
        c.records[name]["heads"] = len(model["forward"]) + len(model["backward"])
        codes = read_words(c, model)
        labels = {}
        for code, (k, forms) in zip(codes[1:], styles.items()):
            paint_words(c, [code], forms)
            if chips:
                text = k if classes else name.replace("-", " ").replace("_", " ")
                labels[k], _ = chip(c, text.upper()[:16], ink[k], ink["text"])
                start_of_run(c, forms.values(), [labels[k]])
        c.discard(codes)
        if labels:
            above_words(c, labels.values())
            c.records[name]["chips"] = labels

    return SmartFontPlugin(name, 60, emit, colors, model=model, registers=True)
