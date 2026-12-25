"""Zero-advance chips, dots and bars that GPOS floats around a word."""

import math
import re

from fontTools.pens.ttGlyphPen import TTGlyphPen

from ..compiler import SmartFontPlugin
from .word_rules import STYLES, word_rules

TOP, BOTTOM = 880, -230
HEIGHT, TEXT = 570, 0.58
PAD, BAR, GAP = 130, 72, 26
ON_CHIP = ("ffffff", "17181b")
SEVERITY = {
    "low": ("d69a00", "ffd35c"),
    "medium": ("e0670b", "ff9d57"),
    "high": ("d3232f", "ff7a7a"),
}


def rounded(c, x, y, w, h, r):
    points = []
    for cx, cy, start in (
        (x + r, y + r, 270),
        (x + r, y + h - r, 180),
        (x + w - r, y + h - r, 90),
        (x + w - r, y + r, 0),
    ):
        for step in range(7):
            a = math.radians(start - step * 15)
            points.append(
                (round(cx + r * math.cos(a), 1), round(cy + r * math.sin(a), 1))
            )
    return c.shape(*points)


def segment(c, w, left, right, r=130):
    """A piece of a chip, rounded only on the outer sides."""
    corners = [
        (0, 0, left, 270),
        (0, HEIGHT, left, 180),
        (w, HEIGHT, right, 90),
        (w, 0, right, 0),
    ]
    points = []
    for x, y, curved, start in corners:
        if not curved:
            points.append((x + 14 * bool(x), y))
            continue
        cx, cy = x + (r if x == 0 else -r), y + (r if y == 0 else -r)
        for step in range(7):
            a = math.radians(start - step * 15)
            points.append(
                (round(cx + r * math.cos(a), 1), round(cy + r * math.sin(a), 1))
            )
    return c.shape(*points)


def text_width(c, text, scale=TEXT):
    return sum(c.width(x) for x in text) * scale


def outline(c, text, x, y, scale=TEXT):
    """Draw a label as one glyph composed of the base font's own letters."""
    pen = TTGlyphPen(c.font["glyf"])
    for ch in text:
        glyph = c.cmap[ch]
        if getattr(c.font["glyf"][glyph], "numberOfContours", 0):
            pen.addComponent(
                glyph, (scale, 0, 0, scale, round(x * c.scale), round(y * c.scale))
            )
        x += c.width(ch) * scale
    return pen.glyph()


def chip(c, text, fill, ink, *, below=False, extra=0):
    """Return a chip mark and its width. Its origin is its near left corner."""
    w = text_width(c, text) + 2 * PAD + extra
    y = -HEIGHT if below else 0
    lift = 34 if {*text} & {*"gjpqy,"} else 0
    baseline = y + (HEIGHT - 710 * TEXT) / 2 + lift
    label = outline(c, text, PAD, baseline)
    glyph = c.mark(
        outline(c, text, PAD, baseline),
        [(rounded(c, 0, y, w, HEIGHT, 120), fill), (c.add(label, 0), ink)],
    )
    return glyph, w


def piece(c, ink, text, left=0, right=0):
    """Draw part of a chip that other parts complete. Returns its width too."""
    w = text_width(c, text) + left + right
    label = c.add(outline(c, text, left, (HEIGHT - 710 * TEXT) / 2), 0)
    body = segment(c, w, bool(left), bool(right))
    return c.mark(None, [(body, ink["chip"]), (label, ink["text"])]), w


def dot(c, fill, radius=110):
    return c.mark(
        None, [(rounded(c, -radius, -radius, 2 * radius, 2 * radius, radius), fill)]
    )


def above_words(c, marks):
    attach(c, marks, 0, TOP)


def below_words(c, marks):
    attach(c, marks, 0, BOTTOM)


def attach(c, marks, x, y, hosts=None):
    """Anchor marks to the left edge of whichever glyph they follow."""
    hosts = c.group(hosts) if hosts else c.EVERY_BASE
    slot = c.ident()
    for g in marks:
        c.source.append(f"markClass {g} {c.anchor(0, 0)} @{slot};")
    c.lookup(
        [f"pos base {hosts} {c.anchor(x, y)} mark @{slot};"],
        "mark",
        c.beside(marks),
    )


def chain(c, links, entries):
    """Hang marks on the mark before them: links give exits, entries origins."""
    slot = c.ident()
    for g, point in entries.items():
        c.source.append(f"markClass {g} {c.anchor(*point)} @{slot};")
    c.lookup(
        [
            f"pos mark {g} {c.anchor(*point)} mark @{slot};"
            for g, point in links.items()
        ],
        "mkmk",
        c.beside([*links, *entries]),
    )


def start_of_run(c, painted, marks):
    """Insert marks once, after the first glyph of each painted run."""
    run = c.group(painted)
    insert = c.lookup([f"sub {g} by {g} {' '.join(marks)};" for g in painted], None)
    c.lookup([f"ignore sub {run} {run}';", f"sub {run}' lookup {insert};"])


def severity_dots(c, ink):
    return {k: dot(c, ink[k]) for k in SEVERITY}


def parse_rewrites(lines):
    """Read lines such as "leverage = use !!" into source, target and severity."""
    found = {}
    for line in lines:
        if not line.strip():
            continue
        match = re.fullmatch(r"\s*([^=]+?)\s*=\s*([^=!]+?)\s*(!{0,3})\s*", line)
        if not match:
            raise ValueError(f"Write a rewrite as word = suggestion: {line.strip()}")
        source, target, marks = match.groups()
        if len(source) > 32 or len(target) > 32:
            raise ValueError("Use rewrites of 32 characters or fewer")
        found[source.lower()] = (target, [None, *SEVERITY][len(marks)])
    if not 1 <= len(found) <= 64:
        raise ValueError("Use 1 to 64 rewrites")
    return found


def rewrites(lines):
    """Underline each phrase and float its replacement below the first letter."""
    name = "rewrites"
    pairs = parse_rewrites(lines)

    def emit(c, ink, tags):
        for source, (target, _) in pairs.items():
            if not {*source, *source.upper(), *target} <= c.cmap.keys():
                raise ValueError("Missing glyph in a rewrite")
        word_rules(pairs, "wavy", name=name).emit(c, {"mark": ink["line"]}, tags)
        painted = c.records[name]["styled"]
        dots = severity_dots(c, ink)
        chips, corners = {}, {}
        run = c.group(painted.values())
        for source, (target, severity) in sorted(
            pairs.items(), key=lambda pair: (-len(pair[0]), pair[0])
        ):
            glyph, w = chip(c, target, ink["chip"], ink["text"], below=True)
            chips[source] = glyph
            marks = [glyph]
            if severity:
                corners[glyph] = (w - 40, -50)
                marks.append(dots[severity])
            first = {painted[x] for x in {source[0].lower(), source[0].upper()}}
            insert = c.lookup(
                [f"sub {g} by {g} {' '.join(marks)};" for g in sorted(first)], None
            )
            rest = " ".join(
                c.group(dict.fromkeys([painted[x.lower()], painted[x.upper()]]))
                for x in source[1:]
            )
            head = c.group(sorted(first))
            c.lookup(
                [
                    f"ignore sub {run} {head}' {rest};",
                    f"ignore sub {head}' {rest} {run};",
                    f"sub {head}' lookup {insert} {rest};",
                ]
            )
        below_words(c, chips.values())
        if corners:
            chain(c, corners, {g: (0, 0) for g in dots.values()})
        c.records[name].update(chips=chips, dots=dots)

    palette = {
        "line": STYLES["wavy"],
        "chip": ("26272b", "e9eaee"),
        "text": ON_CHIP,
        **SEVERITY,
    }
    return SmartFontPlugin(name, 42, emit, palette, registers=True)
