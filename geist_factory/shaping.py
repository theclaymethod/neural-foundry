import uharfbuzz as hb
from fontTools.ttLib import TTFont
from io import BytesIO


class Shaper:
    def __init__(self, path):
        self.font = TTFont(path)
        self.font.flavor = None
        stream = BytesIO()
        self.font.save(stream)
        self.hb = hb.Font(hb.Face(stream.getvalue()))

    def shape(self, text, **features):
        b = hb.Buffer()
        b.add_str(text)
        b.guess_segment_properties()
        hb.shape(self.hb, b, {"liga": False, "calt": True, **features})
        if [g.cluster for g in b.glyph_infos] != list(range(len(text))):
            raise AssertionError(f"Cursor mismatch on {text!r}")
        return [self.font.getGlyphName(g.codepoint) for g in b.glyph_infos]
