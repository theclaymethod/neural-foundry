"""Painters use a 1000-unit design grid and real advances."""

import math

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen

FOREGROUND = 65535
# Neighboring backgrounds overlap so antialiasing leaves no seam between them.
# Visible text bleeds right, under the next glyph, so no ink is covered. Covers
# hide their text and bleed left, clear of any punctuation that follows.
BLEED = 24


class Painter:
    def __init__(self, font):
        self.font = font
        self.cmap = {chr(k): v for k, v in font.getBestCmap().items()}
        self.scale = font["head"].unitsPerEm / 1000
        self.layers = {}
        self.shapes = {}
        self.colors = {}
        self.roles = {}
        self.words = []
        self.order = font.getGlyphOrder().copy()
        self.names = set(self.order)

    def color(self, role, light, dark=None, reveal=None):
        value = (light, dark or light, reveal or light)
        if role in self.roles and self.roles[role] != value:
            raise ValueError(f"Conflicting color {role}")
        self.roles[role] = value
        return self.colors.setdefault((role, value), len(self.colors))

    def add(self, glyph, width):
        name = f"gf{len(self.order)}"
        while name in self.names:
            name += "x"
        self.names.add(name)
        self.order.append(name)
        self.font["glyf"][name] = glyph
        glyph.recalcBounds(self.font["glyf"])
        self.font["hmtx"][name] = (width, getattr(glyph, "xMin", 0))
        return name

    def clone(self, ch, layers=None):
        base = self.cmap[ch]
        pen = TTGlyphPen(self.font["glyf"])
        if getattr(self.font["glyf"][base], "numberOfContours", 0):
            pen.addComponent(base, (1, 0, 0, 1, 0, 0))
        name = self.add(pen.glyph(), self.font["hmtx"][base][0])
        if layers:
            self.layers[name] = layers
        if ch.isalnum() or ch == "_":
            self.words.append(name)
        return name

    def shape(self, *points):
        if points in self.shapes:
            return self.shapes[points]
        pen = TTGlyphPen(None)
        p = TransformPen(pen, (self.scale, 0, 0, self.scale, 0, 0))
        p.moveTo(points[0])
        for pt in points[1:]:
            p.lineTo(pt)
        p.closePath()
        self.shapes[points] = self.add(pen.glyph(), 0)
        return self.shapes[points]

    def rect(self, x, y, w, h):
        return self.shape((x, y), (x, y + h), (x + w, y + h), (x + w, y))

    def wave(self, w):
        """Whole periods per glyph, so the line stays continuous across letters."""
        turns = max(1, round(w / 170))
        steps = turns * 8 + 1
        line = [
            (
                round(i * w / (steps - 1), 1),
                round(-155 + 24 * math.sin(i * math.pi / 4), 1),
            )
            for i in range(steps)
        ]
        line.append((w + 8, line[0][1] + 5))
        return self.shape(
            *((x, y + 22) for x, y in line), *((x, y - 22) for x, y in reversed(line))
        )

    def width(self, ch):
        return self.font["hmtx"][self.cmap[ch]][0] / self.scale

    def paint(self, ch, style, ink):
        w = self.width(ch)
        text = (self.cmap[ch], FOREGROUND)
        if style == "ghost":
            layers = [(text[0], ink)]
        elif style == "foil":
            layers = [
                (text[0], ink["secret"]),
                (self.rect(-2 * BLEED, -125, w + 2 * BLEED, 890), ink["foil"]),
            ]
        elif style == "key":
            left, right = (38 if ch == "[" else 0), (38 if ch == "]" else -BLEED)
            layers = [
                (self.rect(left, -172, w - left - right, 1010), ink["shadow"]),
                (self.rect(left, -100, w - left - right, 938), ink["key"]),
            ]
            if ch not in "[]":
                layers.append(text)
        elif style == "bar":
            layers = [(self.rect(0, 0, w, 1), ink["empty"])]
            if ch.isdigit():
                layers = [(self.rect(0, 0, w, 65 + int(ch) * 79), ink["chart"])]
        elif style == "wavy":
            layers = [(self.wave(w), ink), text]
        elif style in ("highlight", "redline", "strike"):
            y, h = {
                "highlight": (-120, 885),
                "redline": (-158, 65),
                "strike": (275, 65),
            }[style]
            layers = [(self.rect(0, y, w + BLEED // 2, h), ink), text]
            if style == "strike":
                layers.reverse()
        else:
            raise ValueError(style)
        return self.clone(ch, layers)
