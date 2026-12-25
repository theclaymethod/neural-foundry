"""Compare what Chromium paints with what HarfBuzz says the font means.

Browsers stop a shaper that does too much work, so a font can pass in HarfBuzz
and still fail on screen. This draws HarfBuzz's own glyph list as plain SVG
paths beside the real text and compares the two pictures.
"""

import base64
import html
from io import BytesIO

from fontTools.pens.svgPathPen import SVGPathPen
from PIL import Image, ImageChops

SIZE, LEFT, BASELINE = 40, 60, 80


def features(tags):
    return {"calt": True, "liga": False, **dict.fromkeys(tags, True)}


def outline(shaper, text, tags):
    font, x, parts = shaper.font, 0, []
    glyphs, ascii = font.getGlyphSet(), font["COLR"].ColorLayers
    palette = font["CPAL"].palettes[0]

    def path(name, at, y, fill):
        pen = SVGPathPen(glyphs)
        glyphs[name].draw(pen)
        parts.append(
            f'<path transform="translate({at} {y})" d="{pen.getCommands()}" fill="{fill}"/>'
        )

    for name, _, position in shaper.layout(text, **features(tags)):
        at, y = x + position.x_offset, position.y_offset
        if name in ascii:
            for layer in ascii[name]:
                c = palette[layer.colorID] if layer.colorID != 0xFFFF else None
                path(
                    layer.name,
                    at,
                    y,
                    f"rgb({c.red} {c.green} {c.blue} / {c.alpha / 255})"
                    if c
                    else "#000",
                )
        else:
            path(name, at, y, "#000")
        x += position.x_advance
    scale = SIZE / font["head"].unitsPerEm
    return f'<g transform="translate({LEFT} {BASELINE}) scale({scale} {-scale})">{"".join(parts)}</g>'


def mismatches(page, shaper, woff2, cases, height=480, width=3000):
    """Return each text whose two pictures differ by more than edge pixels."""
    source = base64.b64encode(woff2).decode()
    page.set_viewport_size(dict(width=width, height=height))
    page.set_content(
        f"<style>@font-face{{font-family:G;src:url(data:font/woff2;base64,{source})}}"
        f"body{{margin:0;background:#fff}}#t{{position:absolute;left:{LEFT}px;top:0;"
        f"font:{SIZE}px/1 G;white-space:pre;unicode-bidi:plaintext;font-palette:light}}"
        "svg{position:absolute;inset:0;overflow:visible}</style><div id=t>x</div><svg></svg>"
    )
    page.evaluate("document.fonts.load('40px G')")
    page.evaluate(
        f"""() => {{ const r = document.createRange(); const t = document.querySelector('#t');
        const mark = document.createElement('span'); mark.style.display = 'inline-block';
        t.append(mark); const at = mark.getBoundingClientRect().bottom; mark.remove();
        t.style.top = ({BASELINE} - at) + 'px' }}"""
    )

    def picture():
        return Image.open(BytesIO(page.screenshot())).convert("RGB")

    wrong = []
    for text, tags in cases:
        settings = ",".join(f"'{k}' {int(v)}" for k, v in features(tags).items())
        page.evaluate(
            """([text, settings]) => { const t = document.querySelector('#t');
            t.textContent = text; t.style.fontFeatureSettings = settings;
            document.querySelector('svg').innerHTML = '' }""",
            [text, settings],
        )
        real = picture()
        page.evaluate(
            "s => { document.querySelector('#t').textContent = ''; document.querySelector('svg').innerHTML = s }",
            outline(shaper, text, tags),
        )
        drawn = picture()
        gap = ImageChops.difference(real, drawn).convert("L").reduce(4)
        bad = sum(gap.histogram()[90:])
        if bad > 2:
            wrong.append((html.unescape(text), bad, real, drawn))
    return wrong
