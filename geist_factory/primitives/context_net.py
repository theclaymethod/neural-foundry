"""Lower a sentence network to registers that outlive each word.

Voting heads name a word code at each word end. A second automaton then reads
only those codes, because its GDEF filtering set hides all text between them, so
what it learned from an early word still holds at the end of the clause.
"""

import re

from ..compiler import SmartFontPlugin
from .annotations import (
    BAR,
    GAP,
    ON_CHIP,
    PAD,
    above_words,
    chain,
    chip,
    start_of_run,
)
from .heads import LETTERS, elect, paint_words, read_words, validate_heads

RESETS = ".,;:!?"
LEVELS = 8
HISTORY = 4
LEAD = 110
CLASS_COLORS = (
    ("c22f45", "ff8796"),
    ("14764a", "7be0a6"),
    ("2459d6", "9ab8ff"),
    ("945000", "ffbd63"),
    ("7037c8", "cda8ff"),
)


def clauses(text):
    """Split text the way the font does: resets, then runs of ASCII letters."""
    parts = re.split(r"[.,;:!?\n]", text.lower())
    return [re.findall("[a-z]+", part, re.ASCII) for part in parts]


def verdicts(model, words):
    """Classify each word of one clause given every word before it."""
    state, found = 0, []
    for word in words:
        state = model["phrases"][state][elect(model, word)]
        found.append(model["head"][state])
    return found


def validate(model):
    classes, phrases, head = model["classes"], model["phrases"], model["head"]
    if (
        not isinstance(classes, list)
        or not 2 <= len(classes) <= 6
        or len(set(classes)) != len(classes)
        or classes[0] != "plain"
        or not all(re.fullmatch(r"[A-Za-z][A-Za-z0-9 ]{0,15}", k) for k in classes)
    ):
        raise ValueError("Use plain and 1 to 5 short class names")
    validate_heads(model, len(model["bias"]))
    if (
        not 2 <= len(phrases) <= 64
        or len(head) != len(phrases)
        or any(type(k) is not int or not 0 <= k < len(classes) for k in head)
        or any(
            len(row) != len(model["bias"]) + 1
            or any(type(s) is not int or not 0 < s < len(phrases) for s in row)
            for row in phrases
        )
    ):
        raise ValueError("Invalid sentence network")


def leaning(model, k):
    """Per phrase state, how often a decisive next word would take class k."""
    decisive = [
        v
        for v in range(len(model["phrases"][0]))
        if any(model["head"][row[v]] for row in model["phrases"])
    ]
    return [
        round(
            (LEVELS - 1)
            * sum(model["head"][row[v]] == k for v in decisive)
            / max(1, len(decisive))
        )
        for row in model["phrases"]
    ]


def context_net(model, chips=True):
    validate(model)
    name, classes = model["name"], model["classes"]
    phrases, head = model["phrases"], model["head"]
    palette = {k: CLASS_COLORS[i] for i, k in enumerate(classes[1:])}
    palette["text"] = ON_CHIP

    def emit(c, ink, tags):
        styles = {
            k: {x: c.paint(x, "ghost", ink[k]) for x in LETTERS} for k in classes[1:]
        }
        phrase = [None] + [c.mark() for _ in phrases[1:]]
        reset = c.mark()
        stops = [c.cmap[x] for x in RESETS]
        c.lookup([f"sub {g} by {g} {reset};" for g in stops])
        code = read_words(c, model)
        c.records[name].update(
            classes=styles,
            heads=len(model["forward"]) + len(model["backward"]),
            codes=len(code),
            phrases=len(phrases),
        )

        moves = [
            c.mapping((m, phrase[t]) for m, t in zip(code, row)) for row in phrases
        ]
        words = c.group(code)
        c.lookup(
            [
                f"sub {m} {words}' lookup {move};"
                for m, move in zip(phrase[1:], moves[1:])
            ]
            + [f"sub {words}' lookup {moves[0]};"],
            flag=c.tape([*code, *phrase[1:], reset]),
        )

        for i, k in enumerate(classes[1:], 1):
            verdict = [m for m, h in zip(phrase[1:], head[1:]) if h == i]
            if verdict:
                paint_words(c, verdict, styles[k])
        if chips:
            annotate(c, ink, styles, phrase, reset)
        c.discard([*phrase[1:], reset])

    def annotate(c, ink, styles, phrase, reset):
        chart = HISTORY * (BAR + GAP) - GAP + LEAD
        chips, links, entries = {}, {}, {}
        for i, k in enumerate(classes[1:], 1):
            level = leaning(model, i)
            glyph, w = chip(c, k.upper(), ink[k], ink["text"], extra=chart)
            chips[k] = glyph
            links[glyph] = (w - chart - PAD + LEAD, 100)
            bars = [
                c.mark(None, [(c.rect(0, 0, BAR, 30 + n * 44), ink["text"])])
                for n in range(LEVELS)
            ]
            for g in bars:
                links[g] = (BAR + GAP, 0)
                entries[g] = (0, 0)
            slots = [c.mark() for _ in range(HISTORY)]
            start_of_run(c, styles[k].values(), [glyph, *slots])
            by_level = [
                [m for m, n in zip(phrase[1:], level[1:]) if n == value]
                for value in range(LEVELS)
            ]
            words = c.group(phrase[1:])
            fill = [c.mapping((s, bar) for s in slots) for bar in bars]
            rules = []
            for back, slot in zip(range(HISTORY - 1, -1, -1), slots):
                for value, group in enumerate(by_level):
                    if not group:
                        continue
                    seen = c.group(group)
                    if back:
                        between = f"{words} " * (back - 1)
                        rules.append(
                            f"sub {seen} {between}{slot}' lookup {fill[value]};"
                        )
                    else:
                        rules.append(f"sub {slot}' lookup {fill[value]} {seen};")
            rules.append(f"sub {c.group(slots)}' lookup {fill[0]};")
            c.lookup(rules, flag=c.tape([*phrase[1:], reset, *slots]))
            c.records[name].setdefault("bars", {})[k] = bars
        above_words(c, chips.values())
        chain(c, links, entries)
        c.records[name]["chips"] = chips

    return SmartFontPlugin(name, 1, emit, palette, model=model, registers=True)
