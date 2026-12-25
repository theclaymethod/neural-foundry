"""State machines typed as text: an invariant checker and a pixel pet."""

import re
import string

from fontTools.pens.ttGlyphPen import TTGlyphPen

from ..compiler import SmartFontPlugin
from .annotations import ON_CHIP, PAD, TOP, attach, chip
from .heads import LETTERS, paint_words

CEILING = 12
TICK = (((0, 140), (45, 185), (100, 130), (235, 265), (280, 220), (100, 40)),)
CROSS = (
    ((0, 45), (235, 280), (280, 235), (45, 0)),
    ((235, 0), (0, 235), (45, 280), (280, 45)),
)
STEPS = {"inc": 1, "dec": -1, "reset": None}


def advance(count, step):
    """Counts are natural numbers, and the tape stops at CEILING."""
    return 0 if step == "reset" else max(0, min(CEILING, count + STEPS[step]))


def check(text):
    """Reference semantics: the verdict and which state broke the invariant."""
    match = re.search(
        r"\binv [a-z]{1,8}<([1-9]) \| [a-z]{1,8}=(\d)((?: -> (?:inc|dec|reset))*) \?",
        text,
    )
    if not match:
        return None
    limit, count = int(match[1]), int(match[2])
    if count >= limit:
        return "violation", 0
    for i, step in enumerate(re.findall("[a-z]+", match[3]), 1):
        count = advance(count, step)
        if count >= limit:
            return "violation", i
    return "ok", None


def invariants():
    name = "invariants"

    def emit(c, ink, tags):
        letters = c.chars(string.ascii_lowercase)
        word = [" ".join([letters] * n) for n in range(8, 0, -1)]
        digits = [c.cmap[x] for x in string.digits]
        spell = lambda text: " ".join(c.cmap[x] for x in text)
        limits = {n: c.mark() for n in range(1, 10)}
        starts = {n: c.mark() for n in range(10)}
        steps = {k: c.mark() for k in STEPS}
        ask, last, broken, lost = (c.mark() for _ in range(4))
        holds = {(n, k): c.mark() for n in limits for k in range(n)}

        def after(glyph, mark):
            return c.lookup([f"sub {glyph} by {glyph} {mark};"], None)

        reading = [
            f"sub {spell('inv ')} {w} {c.cmap['<']} {digits[n]}' lookup {after(digits[n], m)} {c.cmap[' ']};"
            for n, m in limits.items()
            for w in word
        ]
        reading += [
            f"sub {spell('| ')} {w} {c.cmap['=']} {digits[n]}' lookup {after(digits[n], m)} {c.cmap[' ']};"
            for n, m in starts.items()
            for w in word
        ]
        c.lookup(reading)
        c.lookup(
            [
                rule
                for step, m in steps.items()
                for rule in (
                    f"ignore sub {spell('-> ' + step[:-1])} {c.cmap[step[-1]]}' {letters};",
                    f"sub {spell('-> ' + step[:-1])} {c.cmap[step[-1]]}' lookup {after(c.cmap[step[-1]], m)};",
                )
            ]
        )
        # At the end of a line the verdict has room beside the question mark.
        question = f"sub {c.cmap[' ']} {c.cmap['?']}' lookup"
        c.lookup(
            [
                f"{question} {after(c.cmap['?'], ask)} {c.group(c.cmap.values())};",
                f"{question} {after(c.cmap['?'], last)};",
            ]
        )

        def become(m, target):
            return c.mapping([(m, target)])

        tape = [*limits.values(), *starts.values(), *steps.values()]
        tape += [ask, last, broken, lost, *holds.values()]
        moves = [
            f"sub {limit} {m}' lookup {become(m, holds.get((n, k), broken))};"
            for n, limit in limits.items()
            for k, m in starts.items()
        ]
        moves += [
            f"sub {held} {m}' lookup {become(m, holds.get((n, advance(k, step)), broken))};"
            for (n, k), held in holds.items()
            for step, m in steps.items()
        ]
        moves += [
            f"sub {c.group([broken, lost])} {m}' lookup {become(m, lost)};"
            for m in steps.values()
        ]
        c.lookup(moves, flag=c.tape(tape))

        def verdict(text, fill, sign):
            glyph, w = chip(c, text, fill, ink["text"], extra=330)
            c.layers[glyph] += [
                (c.shape(*((w - PAD - 250 + x, 150 + y) for x, y in part)), ink["text"])
                for part in sign
            ]
            return glyph

        good = {m: verdict("OK", ink["ok"], TICK) for m in (ask, last)}
        bad = {m: verdict("VIOLATION", ink["violation"], CROSS) for m in (ask, last)}
        answers = [*good.values(), *bad.values()]
        c.lookup(
            [
                f"sub {c.group(before)} {m}' lookup {become(m, chips[m])};"
                for before, chips in ((holds.values(), good), ([broken, lost], bad))
                for m in (ask, last)
            ],
            flag=c.tape([*tape, *answers]),
        )
        red = {
            x: c.paint(x, "ghost", ink["violation"])
            for x in LETTERS + string.digits + "="
        }
        paint_words(c, [broken], red)
        c.discard(tape)
        attach(c, [good[ask], bad[ask]], 0, TOP, [c.cmap["?"]])
        attach(c, [good[last], bad[last]], c.width("?") + 150, 70, [c.cmap["?"]])
        c.records[name].update(
            printed={
                **dict.fromkeys(good.values(), "OK"),
                **dict.fromkeys(bad.values(), "VIOLATION"),
            },
            broken=red,
        )

    palette = {
        "ok": ("14764a", "7be0a6"),
        "violation": ("c22f45", "ff8796"),
        "text": ON_CHIP,
    }
    return SmartFontPlugin(name, 2, emit, palette, registers=True)


ACTIONS = {"feed": 1, "play": -1, "nap": 0}
HEARTS = 4
PIXEL = 66
# Each sprite is a stack of zero-advance layers that share one origin.
BODY = (
    (
        "..k.....k...",
        ".kok...kok..",
        ".kookkkook..",
        ".kooooooook.",
        ".kooooooook.",
        ".kooooooookk",
        "..kooooook..",
        "..kkk.kkk...",
    ),
    (
        "..k.....k...",
        ".kok...kok..",
        ".kookkkook..",
        ".kooooooook.",
        ".kooooooookk",
        ".kooooooook.",
        "..kooooook..",
        ".kkk...kkk..",
    ),
)
FACE = {
    "feed": ("...k...k....", "............", "....ppp....."),
    "play": ("...w...w....", "...k...k....", "....kpk....."),
    "nap": ("............", "..kkk.kkk...", "............"),
}
HEART = ("r.r", "rrr", ".r.")


def play_out(text):
    """Reference semantics: hearts left, the last action and the frame shown."""
    match = re.search(r"\bpet:((?: (?:feed|play|nap)\b)+)", text)
    if not match:
        return None
    hearts, actions = 2, match[1].split()
    for action in actions:
        hearts = max(0, min(HEARTS, hearts + ACTIONS[action]))
    return hearts, actions[-1], len(actions) % 2


def pixels(c, rows, key, left=0, top=8):
    """One contour per run of pixels, drawn upward from the origin."""
    size = PIXEL * c.scale
    pen = TTGlyphPen(None)
    for y, row in enumerate(rows):
        for run in re.finditer(re.escape(key) + "+", row):
            x0, x1 = (round((left + x) * size) for x in run.span())
            y0, y1 = (round((top - y - d) * size) for d in (1, 0))
            pen.moveTo((x0, y0))
            for point in ((x0, y1), (x1, y1), (x1, y0)):
                pen.lineTo(point)
            pen.closePath()
    return c.add(pen.glyph(), 0)


def pet():
    name = "pet"

    def emit(c, ink, tags):
        def layer(*parts):
            layers = [
                (pixels(c, rows, key, left, top), ink[key])
                for rows, left, top in parts
                for key in dict.fromkeys("".join(rows))
                if key != "."
            ]
            return c.mark(None, layers or [(c.rect(0, 0, 1, 1), ink["k"])])

        frames = [layer((rows, 0, 8)) for rows in BODY]
        faces = {k: layer((rows, 0, 5)) for k, rows in FACE.items()}
        lives = [
            layer(*((HEART, 13 + 4 * i, 8) for i in range(n)))
            for n in range(HEARTS + 1)
        ]
        begin, tokens = c.mark(), {k: c.mark() for k in ACTIONS}
        states = {
            (hearts, action, frame): c.mark()
            for hearts in range(HEARTS + 1)
            for action in ACTIONS
            for frame in range(2)
        }

        def after(glyph, mark):
            return c.lookup([f"sub {glyph} by {glyph} {mark};"], None)

        spell = lambda text: " ".join(c.cmap[x] for x in text)
        letter = c.chars(LETTERS)
        c.lookup(
            [
                f"ignore sub {letter} {spell('pet')} {c.cmap[':']}';",
                f"sub {spell('pet')} {c.cmap[':']}' lookup {after(c.cmap[':'], begin)};",
            ]
        )
        c.lookup(
            [
                rule
                for action, m in tokens.items()
                for head, last in [(spell(" " + action[:-1]), c.cmap[action[-1]])]
                for rule in (
                    f"ignore sub {head} {last}' {letter};",
                    f"sub {head} {last}' lookup {after(last, m)};",
                )
            ]
        )

        def reach(hearts, action, frame):
            hearts = max(0, min(HEARTS, hearts + ACTIONS[action]))
            return c.mapping([(tokens[action], states[hearts, action, frame])])

        tape = [begin, *tokens.values(), *states.values()]
        c.lookup(
            [f"sub {begin} {m}' lookup {reach(2, k, 1)};" for k, m in tokens.items()]
            + [
                f"sub {state} {m}' lookup {reach(hearts, k, 1 - frame)};"
                for (hearts, _, frame), state in states.items()
                for k, m in tokens.items()
            ],
            flag=c.tape(tape),
        )
        every = c.group(states.values())
        quiet = c.lookup([f"sub {g} by NULL;" for g in states.values()], None)
        c.lookup([f"sub {every}' lookup {quiet} {every};"], flag=c.tape(tape))
        c.discard([begin, *tokens.values()])
        c.lookup(
            [
                f"sub {state} by {frames[frame]} {faces[action]} {lives[hearts]};"
                for (hearts, action, frame), state in states.items()
            ],
            flag=c.beside(states.values()),
        )
        drawn = [*frames, *faces.values(), *lives]
        attach(c, drawn, -420, TOP - 20, [c.cmap[k[-1]] for k in ACTIONS])
        c.records[name]["sprites"] = {
            **{g: f"frame {i}" for i, g in enumerate(frames)},
            **{g: k for k, g in faces.items()},
            **{g: f"{n} hearts" for n, g in enumerate(lives)},
        }

    palette = {
        "k": ("2b2a2e", "0d0d0f"),
        "o": ("e88b3a", "f0a052"),
        "w": ("ffffff", "ffffff"),
        "p": ("8a2f3a", "8a2f3a"),
        "r": ("d3232f", "ff6b74"),
    }
    return SmartFontPlugin(name, 2, emit, palette, registers=True)
