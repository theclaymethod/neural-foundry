"""Small programs that read a few characters and answer in place."""

import json
import re
import string

from ..compiler import ASSETS, SmartFontPlugin
from .colr_styler import FOREGROUND
from .annotations import ON_CHIP, PAD, TOP, attach, chain, outline, piece, rounded

TYPO_INK = ("1f4fd1", "a9c1ff")
METER = (820, 330)
SHADES = {
    "red": (("c8202c", "ff8a8a"), ("a94a52", "e8a3a3")),
    "orange": (("b84a00", "ffa35c"), ("9c5f2e", "e3b184")),
    "yellow": (("876400", "ffdc5e"), ("7d6a2c", "e0cd86")),
    "green": (("14764a", "7be0a6"), ("4a7a35", "a9d18e")),
    "blue": (("1f4fd1", "9ab8ff"), ("3f68b5", "b4c6ec")),
    "purple": (("7037c8", "cda8ff"), ("7a57ad", "cdb9ea")),
    "pink": (("b8287a", "ff9bd0"), ("a34d7e", "e9b0cf")),
    "brown": (("7a4a21", "d9a87c"), ("7d5f45", "cbb09a")),
}
# A color describes the noun after it, so joining words stay uncolored.
JOINING = (
    "a and are as at but by for if in is it nor of on or so the to was with".split()
)
PASTELS = (
    ("d8ccf7", "4b3a78"),
    ("bdebd9", "1f5f49"),
    ("fbe3a0", "6b5210"),
    ("fbcdd3", "7a3440"),
    ("c1e3fb", "1f5178"),
)


def parse_typos(lines):
    """Read lines such as "teh = the" into a source and a target."""
    found = {}
    for line in lines:
        if not line.strip():
            continue
        match = re.fullmatch(r"\s*([A-Za-z]{2,32})\s*=\s*([A-Za-z ]{2,40}?)\s*", line)
        if not match:
            raise ValueError(f"Write a correction as typo = word: {line.strip()}")
        source, target = match[1].lower(), match[2].lower()
        if len(target) < len(source):
            raise ValueError(f"A correction needs at least as many letters: {source}")
        found[source] = target
    if not 1 <= len(found) <= 128:
        raise ValueError("Use 1 to 128 corrections")
    return found


def align(source, target):
    """Give every typed letter one slice of the target, so the caret still fits."""
    head = 0
    while head < len(source) - 1 and source[head] == target[head]:
        head += 1
    tail = 0
    while tail < len(source) - head - 1 and source[-1 - tail] == target[-1 - tail]:
        tail += 1
    middle = target[head : len(target) - tail]
    typed = len(source) - head - tail
    return [
        *target[:head],
        *middle[: typed - 1],
        middle[typed - 1 :],
        *target[len(target) - tail :],
    ]


def autocorrect(lines):
    name = "autocorrect"
    pairs = parse_typos(lines)

    def emit(c, ink, tags):
        drawn, swaps = {}, {}

        def swap(typed, shown):
            if shown not in drawn:
                width = sum(c.font["hmtx"][c.cmap[x]][0] for x in shown)
                glyph = c.add(outline(c, shown, 0, 0, 1), width)
                c.layers[glyph] = [(glyph, ink["fixed"])]
                c.words.append(glyph)
                drawn[shown] = glyph
            if (typed, shown) not in swaps:
                swaps[typed, shown] = c.mapping([(c.cmap[typed], drawn[shown])])
            return swaps[typed, shown]

        boundary = c.group(
            [*(c.cmap[x] for x in string.ascii_letters + string.digits + "_"), *c.words]
        )
        rules = []
        for source, target in pairs.items():
            for cased in (str, str.capitalize):
                typed = cased(source)
                shown = align(source, target)
                shown[0] = cased(shown[0])
                marked = " ".join(c.cmap[x] + "'" for x in typed)
                rules += [
                    f"ignore sub {boundary} {marked}, {marked} {boundary};",
                    "sub "
                    + " ".join(
                        f"{c.cmap[x]}' lookup {swap(x, y)}"
                        for x, y in zip(typed, shown)
                    )
                    + ";",
                ]
        c.lookup(rules)
        c.records[name]["shown"] = {g: text for text, g in drawn.items()}

    return SmartFontPlugin(name, 3, emit, {"fixed": TYPO_INK}, registers=True)


def meter():
    """Float a battery above each whole percentage from 0 to 100."""
    name = "meter"
    width, height = METER

    def emit(c, ink, tags):
        digits = [c.cmap[x] for x in string.digits]
        digit, percent = c.group(digits), c.cmap["%"]
        shell = rounded(c, 0, 0, width, height, 110)
        levels = []
        for n in range(101):
            layers = [(shell, ink["shell"])]
            if n:
                w = (width - 100) * n / 100
                tone = "low" if n < 20 else "half" if n < 50 else "full"
                bar = rounded(c, 50, 50, w, height - 100, min(70, w / 2))
                layers.append((bar, ink[tone]))
            levels.append(c.mark(None, layers))
        start, whole = (
            c.lookup([f"sub {percent} by {percent} {g};"], None)
            for g in (levels[0], levels[100])
        )
        blocked = c.chars(string.digits + string.ascii_letters + ".,")
        one, zero = digits[1], digits[0]
        c.lookup(
            [
                f"ignore sub {blocked} {one} {zero} {zero} {percent}';",
                f"sub {one} {zero} {zero} {percent}' lookup {whole};",
                f"ignore sub {blocked} {digit} {digit} {percent}';",
                f"sub {digit} {digit} {percent}' lookup {start};",
                f"ignore sub {blocked} {digit} {percent}';",
                f"sub {digit} {percent}' lookup {start};",
            ]
        )

        def adding(n):
            return c.mapping(zip(levels[:100], levels[n:100]))

        under = c.group(levels[:100])
        c.lookup(
            [
                f"sub {g} {digit} {percent} {under}' lookup {adding(10 * n)};"
                for n, g in enumerate(digits)
                if n
            ],
            flag=c.beside(levels[:100]),
        )
        c.lookup(
            [
                f"sub {g} {percent} {under}' lookup {adding(n)};"
                for n, g in enumerate(digits)
                if n
            ],
            flag=c.beside(levels[:100]),
        )
        attach(c, levels, c.width("%") - width, TOP, [percent])
        c.records[name]["printed"] = {g: f"{n}%" for n, g in enumerate(levels)}

    palette = {
        "shell": ("d9d5ca", "3b3b40"),
        "low": ("c8202c", "ff7a7a"),
        "half": ("b87400", "ffc35c"),
        "full": ("14764a", "7be0a6"),
    }
    return SmartFontPlugin(name, 4, emit, palette, registers=True)


def hex_rgb():
    """Print the decimal channels of "#ecd17a=" above the equals sign."""
    name = "rgb"

    def emit(c, ink, tags):
        exits, entries = {}, {}

        def printed(text, left=0, right=0):
            glyph, w = piece(c, ink, text, left, right)
            exits[glyph], entries[glyph] = (0, 0), (w, 0)
            return glyph

        place = [printed(x) for x in string.digits]
        comma, close = printed(", "), printed("", right=PAD)
        opening = printed("", left=PAD)
        byte = [c.mark() for _ in range(256)]
        value = [c.chars(dict.fromkeys(f"{n:x}{n:X}")) for n in range(16)]
        anyhex = c.chars(string.hexdigits)
        equals = c.cmap["="]
        channels = f"{byte[0]} {comma} {byte[0]} {comma} {byte[0]}"
        insert = c.lookup(
            [f"sub {equals} by {equals} {close} {channels} {opening};"], None
        )
        c.lookup(
            [f"sub {c.cmap['#']} {' '.join([anyhex] * 6)} {equals}' lookup {insert};"]
        )
        plus = {}

        def adding(n):
            if n not in plus:
                plus[n] = c.mapping(zip(byte, byte[n:]))
            return plus[n]

        slot = c.group(byte)
        for channel in range(3):
            for place_value, gap in ((16, 2 * channel + 1), (1, 2 * channel)):
                c.lookup(
                    [
                        f"sub {' '.join([value[n], *[anyhex] * gap, equals, *[slot] * channel])} "
                        f"{slot}' lookup {adding(n * place_value)};"
                        for n in range(1, 16)
                    ],
                    flag=c.beside(byte),
                )
        c.lookup(
            [
                f"sub {g} by {' '.join(place[int(x)] for x in reversed(str(n)))};"
                for n, g in enumerate(byte)
            ],
            flag=c.beside(byte),
        )
        origin = entries.pop(close)
        attach(c, [close], c.width("=") + 40 - origin[0], TOP, [equals])
        chain(c, exits, entries)
        c.records[name]["printed"] = {
            **dict(zip(place, string.digits)),
            comma: ",",
        }

    return SmartFontPlugin(
        name, 4, emit, {"chip": ("3f3d56", "c9c6e6"), "text": ON_CHIP}, registers=True
    )


def tint():
    """Color a color name, then carry its color across the space to the next word."""
    name = "tint"

    def emit(c, ink, tags):
        letters = string.ascii_letters
        letter, space = c.chars(letters), c.cmap[" "]
        boundary = c.group(
            [*(c.cmap[x] for x in letters + string.digits + "_"), *c.words]
        )
        fold = lambda ch: c.chars(dict.fromkeys(ch.lower() + ch.upper()))
        rules, carry, spread, shown = [], [], [], {}
        for word in SHADES:
            named = {
                x: c.paint(x, "ghost", ink[word])
                for x in dict.fromkeys(word + word.upper())
            }
            soft = {x: c.paint(x, "ghost", ink[word + "-next"]) for x in letters}
            shown[word] = {"name": named, "next": soft}
            strong = c.mapping((c.cmap[x], g) for x, g in named.items())
            light = c.mapping((c.cmap[x], g) for x, g in soft.items())
            seq = [fold(x) for x in word]
            marked = " ".join(x + "'" for x in seq)
            rules += [
                f"ignore sub {boundary} {marked}, {marked} {boundary};",
                "sub " + " ".join(f"{x}' lookup {strong}" for x in seq) + ";",
            ]
            before = f"{c.group(named.values())} {space}"
            for joining in sorted(JOINING, key=len, reverse=True):
                first, *rest = [fold(x) for x in joining]
                rest = " ".join(rest)
                carry += [
                    f"sub {before} {first}' lookup {light} {rest} {letter};",
                    f"ignore sub {before} {first}' {rest};",
                ]
            carry.append(f"sub {before} {letter}' lookup {light};")
            spread.append(f"sub {c.group(soft.values())} {letter}' lookup {light};")
        c.lookup(rules)
        c.lookup(carry)
        c.lookup(spread)
        c.records[name]["shades"] = shown

    palette = {}
    for word, (strong, soft) in SHADES.items():
        palette[word], palette[word + "-next"] = strong, soft
    return SmartFontPlugin(name, 44, emit, palette, registers=True)


def segment_word(word, pieces):
    """Reference semantics: take the longest known piece, left to right."""
    found = []
    while word:
        size = next(
            n for n in range(len(word), 0, -1) if n == 1 or word[:n].lower() in pieces
        )
        found.append(word[:size])
        word = word[size:]
    return found


def tokens():
    """Show subword pieces as blocks that cycle through five colors."""
    name = "tokens"
    pieces = json.loads((ASSETS / "tokens.json").read_text())

    def emit(c, ink, tags):
        text = string.ascii_letters + string.digits
        blocks = [
            {
                first: {x: block(c, x, ink[f"block{k}"], first) for x in text}
                for first in (True, False)
            }
            for k in range(len(PASTELS))
        ]
        # The first color doubles as the unpainted draft of every piece.
        draft = {first: {x: c.clone(x) for x in text} for first in (True, False)}
        begin, extend = (
            c.mapping((c.cmap[x], g) for x, g in draft[first].items())
            for first in (True, False)
        )
        fold = {x: c.chars(x + x.upper()) for x in string.ascii_lowercase}
        rules = [
            " ".join(
                f"{fold[x]}' lookup {extend if i else begin}" for i, x in enumerate(p)
            )
            for p in sorted(pieces, key=lambda p: (-len(p), p))
        ]
        digit = c.chars(string.digits)
        rules += [f"{x}' lookup {begin}" for x in fold.values()]
        c.lookup([f"sub {rule};" for rule in rules])
        c.lookup(
            [
                f"sub {digit}' lookup {begin} {digit}' lookup {extend} {digit}' lookup {extend};",
                f"sub {digit}' lookup {begin} {digit}' lookup {extend};",
                f"sub {digit}' lookup {begin};",
            ]
        )
        starts, inside = (c.group(draft[first].values()) for first in (True, False))
        gap = c.group(g for x, g in c.cmap.items() if x in string.punctuation + " ")
        turn, stay = (
            [
                c.mapping((draft[first][x], g) for x, g in shade[first].items())
                for shade in blocks
            ]
            for first in (True, False)
        )
        seen = [c.group([*b[True].values(), *b[False].values()]) for b in blocks]
        after = [turn[(k + 1) % len(blocks)] for k in range(len(blocks))]
        c.lookup(
            [
                *(f"sub {s} {starts}' lookup {t};" for s, t in zip(seen, after)),
                *(f"sub {s} {inside}' lookup {t};" for s, t in zip(seen, stay)),
                *(f"sub {s} {gap} {starts}' lookup {t};" for s, t in zip(seen, after)),
                f"sub {starts}' lookup {turn[0]};",
            ]
        )
        c.records[name]["blocks"] = [
            {"start": [*b[True].values()], "inside": [*b[False].values()]}
            for b in blocks
        ]

    palette = {f"block{k}": v for k, v in enumerate(PASTELS)}
    return SmartFontPlugin(name, 95, emit, palette, registers=True)


def block(c, ch, ink, first):
    """A gap at the left edge of a piece separates it from the one before."""
    left = 26 if first else 0
    return c.clone(
        ch,
        [
            (c.rect(left, -210, c.width(ch) - left + 8, 1010), ink),
            (c.cmap[ch], FOREGROUND),
        ],
    )
