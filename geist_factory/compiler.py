"""Build a single static TrueType with a shared glyph and lookup namespace."""

import json, re, unicodedata
from io import BytesIO
import fontTools.merge.layout  # noqa: F401 - registers layout index remapping methods
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from pathlib import Path
from dataclasses import dataclass, field
from typing import Callable
from fontTools.ttLib import TTFont, newTable, woff2
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables.DefaultTable import DefaultTable
from fontTools.ttLib.tables.otBase import OTLOffsetOverflowError, OTTableWriter
from fontTools.otlLib.builder import buildMarkGlyphSetsDef
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from .primitives.colr_styler import Painter

ASSETS = Path(__file__).parent / "assets"


@dataclass
class SmartFontPlugin:
    name: str
    priority: int
    emit: Callable
    palette: dict = field(default_factory=dict)
    sets: tuple = ()
    model: dict | None = None
    registers: bool = False
    heavy: bool = False


def quadratic(font):
    """Convert an instantiated CFF base, preserving metrics and layout."""
    source = font.getGlyphSet()
    glyphs = {}
    for key in font.getGlyphOrder():
        pen = TTGlyphPen(source)
        source[key].draw(
            Cu2QuPen(pen, font["head"].unitsPerEm / 1000, reverse_direction=True)
        )
        glyphs[key] = pen.glyph()
    for tag in ("CFF ", "CFF2", "VORG"):
        if tag in font:
            del font[tag]
    font.sfntVersion = "\x00\x01\x00\x00"
    builder = FontBuilder(font=font)
    builder.isTTF = True
    builder.setupMaxp()
    builder.setupGlyf(glyphs)


def locate(base):
    return {"sans": ASSETS / "geist.ttf", "mono": ASSETS / "geistmono.ttf"}.get(
        base, base
    )


_BASE_CACHE = {}


def _base_key(path):
    p = Path(path).resolve()
    st = p.stat()
    return (str(p), st.st_mtime_ns, st.st_size)


def heavy_glyphs(base):
    """Outlines at weight 700, if the base is a variable font that reaches it."""
    font = TTFont(locate(base))
    axes = {a.axisTag: a for a in font["fvar"].axes} if "fvar" in font else {}
    if "glyf" in font and "wght" in axes and axes["wght"].maxValue >= 700:
        return font.getGlyphSet(location={"wght": 700})
    return None


def _build_base_bytes(path):
    font = TTFont(path, recalcTimestamp=False)
    missing = set(range(32, 127)) - font.getBestCmap().keys()
    if missing:
        raise ValueError(
            "Base lacks printable ASCII: " + repr("".join(map(chr, sorted(missing))))
        )
    if "COLR" in font:
        raise ValueError("Use an unpainted base font")
    if "fvar" in font:
        instantiateVariableFont(
            font, {a.axisTag: a.defaultValue for a in font["fvar"].axes}, inplace=True
        )
    if "glyf" not in font:
        quadratic(font)
    if "DSIG" in font:
        del font["DSIG"]
    if "post" in font and font["post"].formatType == 3.0:
        font["post"].formatType = 2.0
        font["post"].extraNames = []
        font["post"].mapping = {}
    font.flavor = None
    buf = BytesIO()
    font.save(buf)
    return buf.getvalue()


def load(base):
    path = locate(base)
    key = _base_key(path)
    data = _BASE_CACHE.get(key)
    if data is None:
        data = _build_base_bytes(path)
        if len(_BASE_CACHE) >= 8:
            _BASE_CACHE.clear()
        _BASE_CACHE[key] = data
    return TTFont(BytesIO(data), recalcTimestamp=False)


class Compiler(Painter):
    # Later plugins add glyphs, so this class is only filled in by layout().
    EVERY_BASE = "@EveryBase"

    def __init__(self, font):
        super().__init__(font)
        self.source = ["languagesystem DFLT dflt; languagesystem latn dflt;"]
        self.sets = {}
        self.records = {}
        self.serial = 0
        self.marks = []
        self.default_flag = ""
        self.heavy = None
        self.feature = "calt"
        gdef = font["GDEF"].table if "GDEF" in font else None
        classes = getattr(getattr(gdef, "GlyphClassDef", None), "classDefs", None)
        self.native_marks = (
            sorted((g for g, k in classes.items() if k == 3), key=font.getGlyphID)
            if classes
            else [g for x, g in self.cmap.items() if unicodedata.category(x) == "Mn"]
        )

    def ident(self):
        self.serial += 1
        return f"G{self.serial}"

    def group(self, names):
        names = list(names)
        if not names:
            raise ValueError("Empty class")
        label = "@" + self.ident()
        self.source.append(f"{label} = [{' '.join(names)}];")
        return label

    def chars(self, text):
        return self.group(self.cmap[c] for c in text)

    def use_registers(self):
        """Hide our registers from ordinary lookups, but not real accents."""
        self.default_flag = (
            self.beside([]) if self.native_marks else "lookupflag IgnoreMarks;"
        )

    def mark(self, glyph=None, layers=None):
        name = self.add(glyph or TTGlyphPen(None).glyph(), 0)
        if layers:
            self.layers[name] = layers
        self.marks.append(name)
        return name

    def beside(self, marks):
        """See text plus the given registers. Every other register is skipped."""
        visible = self.group([*self.native_marks, *marks])
        return f"lookupflag UseMarkFilteringSet {visible};"

    def tape(self, marks):
        """See only the given registers, however much text lies between them."""
        return (
            "lookupflag IgnoreBaseGlyphs IgnoreLigatures "
            f"UseMarkFilteringSet {self.group(marks)};"
        )

    def lookup(self, rules, feature="calt", flag=None):
        name = self.ident()
        if feature == "calt":
            feature = self.feature
        if flag is None:
            flag = self.default_flag if feature else ""
        self.source.append(
            f"lookup {name} useExtension {{{flag}" + "\n".join(rules) + f"}} {name};"
        )
        if feature:
            self.source.append(f"feature {feature} {{ lookup {name}; }} {feature};")
        return name

    def mapping(self, pairs, feature=None, flag=None):
        before, after = zip(*pairs)
        return self.lookup(
            [f"sub [{' '.join(before)}] by [{' '.join(after)}];"], feature, flag
        )

    def discard(self, marks):
        marks = [*marks]
        self.lookup([f"sub {g} by NULL;" for g in marks], flag=self.beside(marks))

    def anchor(self, x, y):
        return f"<anchor {round(x * self.scale)} {round(y * self.scale)}>"

    def assign_set(self, label):
        if len(self.sets) >= 10:
            raise ValueError("All stylistic sets assigned")
        tag = f"ss{len(self.sets) + 1:02}"
        self.sets[tag] = label
        return tag

    def install(self, plugin, optional=False):
        if plugin.name in self.records:
            raise ValueError(f"Duplicate plugin {plugin.name}")
        self.records[plugin.name] = {}
        ink = {
            k: self.color(plugin.name + "." + k, *v) for k, v in plugin.palette.items()
        }
        tags = {k: self.assign_set(f"{plugin.name}.{k}") for k in plugin.sets}
        self.feature = self.assign_set(plugin.name) if optional else "calt"
        plugin.emit(self, ink, tags)

    def layout(self):
        font = self.font
        if self.serial == 0:
            return {}
        old = {t: font[t].table for t in ("GSUB", "GPOS") if t in font}
        tables = ["GSUB"]
        if self.marks:
            ours = {*self.marks, *self.native_marks}
            bases = " ".join(g for g in self.order if g not in ours)
            self.source.insert(1, f"{self.EVERY_BASE} = [{bases}];")
            tables += ["GPOS", "GDEF"]
            gdef = font["GDEF"].table if "GDEF" in font else None
        addOpenTypeFeaturesFromString(font, "\n".join(self.source), tables=tables)
        if self.marks:
            offset = self.merge_gdef(gdef)
            for tag in ("GSUB", "GPOS"):
                if tag in font:
                    for lookup in font[tag].table.LookupList.Lookup:
                        if lookup.LookupFlag & 16:
                            lookup.MarkFilteringSet += offset
        moved = {}
        if "GSUB" in old:
            for f in old["GSUB"].FeatureList.FeatureRecord:
                if f.FeatureTag in self.sets or f.FeatureTag == "calt":
                    f.FeatureTag = moved.setdefault(
                        f.FeatureTag, self.free_set(old["GSUB"], moved)
                    )
            append_layout(old["GSUB"], font["GSUB"].table)
            font["GSUB"].table = old["GSUB"]
        if "GPOS" in old and self.marks and "GPOS" in font:
            new = font["GPOS"].table
            if new is not old["GPOS"]:
                append_layout(old["GPOS"], new)
                font["GPOS"].table = old["GPOS"]
        return moved

    def free_set(self, table, moved):
        used = {f.FeatureTag for f in table.FeatureList.FeatureRecord}
        used |= {*self.sets, *moved.values()}
        return next(f"ss{i:02}" for i in range(11, 100) if f"ss{i:02}" not in used)

    def merge_gdef(self, old):
        """Class every glyph and append our filtering sets after the base sets."""
        font = self.font
        sets = (
            [c.glyphs for c in font["GDEF"].table.MarkGlyphSetsDef.Coverage]
            if "GDEF" in font and font["GDEF"].table.MarkGlyphSetsDef
            else []
        )
        gdef = old or otTables.GDEF()
        if not old:
            gdef.Version = 0x00010002
            gdef.GlyphClassDef = gdef.AttachList = gdef.LigCaretList = None
            gdef.MarkAttachClassDef = gdef.MarkGlyphSetsDef = None
        gdef.Version = max(gdef.Version, 0x00010002)
        if not gdef.GlyphClassDef:
            gdef.GlyphClassDef = otTables.GlyphClassDef()
            gdef.GlyphClassDef.classDefs = {}
        classes = gdef.GlyphClassDef.classDefs
        # Register lookups skip text by class, so no glyph may stay unclassed.
        ours = {*self.marks, *self.native_marks}
        for g in self.order:
            if g in ours:
                classes[g] = 3
            elif not classes.get(g):
                classes[g] = 1
        base_sets = getattr(gdef, "MarkGlyphSetsDef", None)
        before = [c.glyphs for c in base_sets.Coverage] if base_sets else []
        gdef.MarkGlyphSetsDef = buildMarkGlyphSetsDef(
            before + sets, font.getReverseGlyphMap()
        )
        font["GDEF"] = newTable("GDEF")
        font["GDEF"].table = gdef
        return len(before)


def append_layout(old, new):
    """Append feature records to every base language system in tag order."""
    n = len(old.LookupList.Lookup)
    indices = {i: i + n for i in range(len(new.LookupList.Lookup))}
    new.LookupList.mapLookups(indices)
    new.FeatureList.mapLookups(indices)
    old.LookupList.Lookup.extend(new.LookupList.Lookup)
    old.LookupList.LookupCount = len(old.LookupList.Lookup)
    records = old.FeatureList.FeatureRecord
    first = len(records)
    records.extend(new.FeatureList.FeatureRecord)
    for script in old.ScriptList.ScriptRecord:
        s = script.Script
        for lang in [s.DefaultLangSys] + [l.LangSys for l in s.LangSysRecord]:
            if lang:
                add_features(lang, records, first)
    ids = sorted(range(len(records)), key=lambda i: records[i].FeatureTag)
    old.ScriptList.mapFeatures({j: i for i, j in enumerate(ids)})
    records[:] = [records[i] for i in ids]
    old.FeatureList.FeatureCount = len(records)


def add_features(lang, records, first):
    """A shaper reads one record per tag, so extend a tag the base already has."""
    present = {records[i].FeatureTag: records[i].Feature for i in lang.FeatureIndex}
    for i in range(first, len(records)):
        base = present.get(records[i].FeatureTag)
        if base is None:
            lang.FeatureIndex.append(i)
            continue
        extra = records[i].Feature.LookupListIndex
        base.LookupListIndex = sorted({*base.LookupListIndex, *extra})
        base.LookupCount = len(base.LookupListIndex)
    lang.FeatureCount = len(lang.FeatureIndex)


class LookupsFirst(OTTableWriter):
    """Place every lookup before the extension records they point at.

    Both offsets hold 16 bits. Interleaved, lookups and records share one 64 KiB
    window. Apart, each gets its own, which a large network needs. A record that
    several lookups share sits where the first of them expects it.
    """

    def _gatherTables(self, tables, extTables, done):
        super()._gatherTables(tables, extTables, done)
        if self.name != "<none>":
            return
        # The base class emits this list from the end.
        lookups = [t for t in reversed(tables) if not hasattr(t, "Extension")]
        users = {}
        for at, table in enumerate(lookups):
            for item in table.items:
                record = getattr(item, "subWriter", None)
                if hasattr(record, "Extension"):
                    users.setdefault(id(record), (record, []))[1].append(at)
        tables[:] = reversed(self.arrange(lookups, [*users.values()]))

    def arrange(self, lookups, records):
        return [*lookups, *(record for record, _ in records)]


class LookupsApart(LookupsFirst):
    """Reach further by filling the lookups' own window with early records.

    An offset only points forward, so a record moves up when every lookup that
    uses it still comes before it.
    """

    def arrange(self, lookups, records):
        room = 0xFFFF - sum(table.getDataLength() for table in lookups)
        last_use = sorted((users[-1], i) for i, (_, users) in enumerate(records))
        fit = last_use[: max(0, room // EXTENSION_SIZE)]
        cut = fit[-1][0] if fit else 0
        early = {id(records[i][0]) for at, i in fit if at < cut}
        moved = [r for r, _ in records if id(r) in early]
        late = [r for r, _ in records if id(r) not in early]
        return [*lookups[:cut], *moved, *lookups[cut:], *late]


EXTENSION_SIZE = 8


def packed(font, tag):
    def written(layout):
        writer = layout(tableTag=tag)
        font[tag].table.compile(writer, font)
        return writer.getAllData()

    table = DefaultTable(tag)
    try:
        table.data = written(LookupsFirst)
    except OTLOffsetOverflowError:
        table.data = written(LookupsApart)
    return table


ROOMY = """.{slug} {{ line-height: 2.4; white-space: pre; overflow-x: auto; }}
"""
# A soft wrap reshapes each line and clears its memory. WebKit can instead slice
# one unwrapped line into rows. Other engines keep the scrolling line.
ROWS = """.{slug}-rows {{ font-family: "{name}"; line-height: 2.4; }}
@supports (font: -apple-system-body) {{
  .{slug}-rows {{ writing-mode: vertical-lr; columns: {rows}; column-gap: 0; column-fill: auto; width: {columns}ch; height: {rows}lh; overflow: hidden; }}
  .{slug}-rows > .{slug} {{ box-sizing: content-box; writing-mode: horizontal-tb; width: {total}ch; height: 1lh; margin: 0; padding: 0; border: 0; resize: none; overflow: hidden; }}
}}
"""


# Lookup types that match a sequence, walking past the glyphs their flag ignores.
WALKS = {"GSUB": {4, 5, 6, 8}, "GPOS": {2, 3, 4, 5, 6, 7, 8}}


def skips(font, tag):
    """One digit per lookup for what its matching skips: 1 marks, 2 bases, 3 both.

    HarfRust charges a shaping run for every glyph a match skips. The browser
    prices each pass with these to estimate the share of Chromium's work limit
    that a text spends.
    """
    table = font[tag].table if tag in font else None
    digits = []
    for lookup in table.LookupList.Lookup if table and table.LookupList else ():
        first = lookup.SubTable[0] if lookup.SubTable else None
        kind = getattr(first, "ExtensionLookupType", lookup.LookupType)
        flag = lookup.LookupFlag if kind in WALKS[tag] else 0
        digits.append(str(bool(flag & 0xFF18) + 2 * bool(flag & 2)))
    return "".join(digits)


def annotated_css(font, name, slug, columns=48, rows=8):
    css = ROOMY.format(slug=slug)
    widths = {font["hmtx"][font.getBestCmap()[ord(x)]][0] for x in "il MW."}
    if len(widths) == 1:
        css += ROWS.format(
            slug=slug, name=name, columns=columns, rows=rows, total=columns * rows
        )
    return css


def rgba(hexcode):
    b = bytes.fromhex(hexcode.lstrip("#"))
    return tuple(x / 255 for x in (b + b"\xff" if len(b) == 3 else b))


def build(
    plugins,
    base="sans",
    name="Geist Mega",
    out="dist",
    *,
    write_woff2=True,
    optional=(),
):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,47}", name):
        raise ValueError("Invalid family name")
    if not {*optional} <= {p.name for p in plugins}:
        raise ValueError("Only an installed plugin can move to a stylistic set")
    folder = Path(out)
    folder.mkdir(exist_ok=True, parents=True)
    slug = name.lower().replace(" ", "-")
    font = load(base)
    c = Compiler(font)
    if any(p.heavy for p in plugins):
        c.heavy = heavy_glyphs(base)
    if any(p.registers for p in plugins):
        c.use_registers()
    for p in sorted(plugins, key=lambda p: p.priority):
        c.install(p, p.name in optional)
    font.setGlyphOrder(c.order)
    if len(c.order) > 65535:
        raise ValueError("Glyph budget exceeded")
    moved = c.layout()
    if c.layers:
        font["COLR"] = buildCOLR(
            c.layers, version=0, glyphMap=font.getReverseGlyphMap()
        )
        font["CPAL"] = buildCPAL(
            [[rgba(v[i]) for _, v in c.colors] for i in range(3)],
            paletteTypes=[1, 2, 0],
        )
    for r in font["name"].names:
        if r.nameID in (1, 3, 4, 6, 16, 21, 25):
            r.string = (name.replace(" ", "") if r.nameID in (6, 25) else name).encode(
                r.getEncoding()
            )
    css = f'@font-face {{ font-family: "{name}"; src: url("{slug}.woff2") format("woff2"), url("{slug}.ttf") format("truetype"); }}\n'
    if c.layers:
        for i, key in enumerate(["light", "dark", "reveal"]):
            css += f'@font-palette-values --{slug}-{key} {{ font-family: "{name}"; base-palette: {i}; }}\n'
    css += f'.{slug} {{ font-family: "{name}"; letter-spacing: 0; unicode-bidi: plaintext; font-feature-settings: "calt" 1, "liga" 0; }}\n'
    if c.marks:
        css += annotated_css(font, name, slug)
    (folder / f"{slug}.css").write_text(css)
    lookups = len(font["GSUB"].table.LookupList.Lookup) if "GSUB" in font else 0
    skipped = {tag: skips(font, tag) for tag in WALKS}
    if c.marks:
        font["GSUB"] = packed(font, "GSUB")
    ttf_path = folder / f"{slug}.ttf"
    font.save(ttf_path)
    if write_woff2:
        path = folder / f"{slug}.woff2"
        woff2.compress(str(ttf_path), str(path))
    manifest = dict(
        name=name,
        slug=slug,
        base=str(base),
        plugins=c.records,
        sets=c.sets,
        base_remap=moved,
        palette={
            k: c.colors[k, v] for k, v in c.roles.items() if not k.startswith("hex.")
        },
        glyphs=len(c.order),
        lookups=lookups,
        skips=skipped,
        woff2=path.stat().st_size if write_woff2 else None,
    )
    (folder / f"{slug}.json").write_text(json.dumps(manifest, indent=2))
    return manifest
