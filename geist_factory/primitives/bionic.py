"""Bold the first letters of every word, by an amount that depends on its length."""

import string

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

from ..compiler import SmartFontPlugin

LONGEST = 9
SMEAR = 34


def fixation(length):
    """How many letters to bold. Longer words share the last amount."""
    return 1 if length <= 3 else (min(length, LONGEST) + 1) // 2


def heavy_letters(c):
    """Take real bold outlines from a variable base, or thicken a static one."""
    letters = [c.cmap[x] for x in string.ascii_letters]
    glyphs = c.heavy
    found = {}
    for g in letters:
        pen = TTGlyphPen(None)
        width = c.font["hmtx"][g][0]
        if glyphs:
            record = DecomposingRecordingPen(glyphs)
            glyphs[g].draw(record)
            record.replay(pen)
            width = round(glyphs[g].width)
        else:
            record = DecomposingRecordingPen(c.font.getGlyphSet())
            record.glyphSet[g].draw(record)
            shift = round(SMEAR * c.scale / 2)
            for x in (-shift, shift):
                record.replay(TransformPen(pen, (1, 0, 0, 1, x, 0)))
        found[g] = c.add(pen.glyph(), width)
    return found


def bionic():
    name = "bionic"

    def emit(c, ink, tags):
        heavy = heavy_letters(c)
        bold = dict(heavy)
        for g in c.words:
            layers = c.layers.get(g, [])
            letter = next((x for x, _ in layers if x in heavy), None)
            if letter:
                bold[g] = repaint(c, layers, heavy[letter], letter)
        c.records[name]["bold"] = bold
        plain = c.group(bold)
        inside = c.group([*bold, *bold.values()])
        strengthen = c.mapping(bold.items())
        c.lookup(
            [
                f"ignore sub {inside} {plain}';",
                f"ignore sub {inside} [{c.cmap[chr(39)]} {c.cmap.get('’', c.cmap[chr(39)])}] {plain}';",
                *(
                    "sub "
                    + " ".join([f"{plain}' lookup {strengthen}"] * fixation(size))
                    + f" {plain}" * (size - fixation(size))
                    + ";"
                    for size in range(LONGEST, 0, -1)
                ),
            ]
        )

    return SmartFontPlugin(name, 96, emit, heavy=True)


def repaint(c, layers, heavy, letter):
    """Keep the paint and swap the letter, stretching any block behind it."""
    metrics = c.font["hmtx"]
    old, new = metrics[letter][0], metrics[heavy][0]
    swapped = []
    for glyph, color in layers:
        if glyph == letter:
            glyph = heavy
        elif old != new:
            pen = TTGlyphPen(c.font["glyf"])
            pen.addComponent(glyph, (new / old, 0, 0, 1, 0, 0))
            glyph = c.add(pen.glyph(), 0)
        swapped.append((glyph, color))
    pen = TTGlyphPen(c.font["glyf"])
    pen.addComponent(heavy, (1, 0, 0, 1, 0, 0))
    name = c.add(pen.glyph(), new)
    c.layers[name] = swapped
    return name
