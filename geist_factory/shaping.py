from io import BytesIO
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont


class Shaper:
    def __init__(self, path):
        raw = Path(path).read_bytes()
        self.font = TTFont(BytesIO(raw))
        if self.font.flavor is not None:
            self.font.flavor = None
            stream = BytesIO()
            self.font.save(stream)
            raw = stream.getvalue()
        self.hb = hb.Font(hb.Face(raw))

    def layout(self, text, **features):
        b = hb.Buffer()
        b.add_str(text)
        b.guess_segment_properties()
        hb.shape(self.hb, b, {"liga": False, "calt": True, **features})
        return [
            (self.font.getGlyphName(g.codepoint), g.cluster, p)
            for g, p in zip(b.glyph_infos, b.glyph_positions)
        ]

    def shape(self, text, **features):
        """Return one glyph per character, without the annotations between them."""
        placed = (
            [
                (name, cluster)
                for i, (name, cluster, position) in enumerate(run)
                if not i or position.x_advance or cluster != run[i - 1][1]
            ]
            if (run := self.layout(text, **features))
            else []
        )
        if [cluster for _, cluster in placed] != list(range(len(text))):
            raise AssertionError(f"Cursor mismatch on {text!r}")
        return [name for name, _ in placed]

    def annotations(self, text, **features):
        """Return the zero-advance glyphs drawn for each character position."""
        run = self.layout(text, **features)
        return [
            (name, cluster, position.x_offset, position.y_offset)
            for i, (name, cluster, position) in enumerate(run)
            if i and not position.x_advance and cluster == run[i - 1][1]
        ]
