"""Build a single static TrueType with a shared glyph and lookup namespace."""

import json, re
import fontTools.merge.layout  # noqa: F401 - registers layout index remapping methods
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from pathlib import Path
from dataclasses import dataclass, field
from typing import Callable
from fontTools.ttLib import TTFont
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


def load(base):
    path = {"sans": ASSETS / "geist.ttf", "mono": ASSETS / "geistmono.ttf"}.get(
        base, base
    )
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
    return font


class Compiler(Painter):
    def __init__(self, font):
        super().__init__(font)
        self.source = ["languagesystem DFLT dflt; languagesystem latn dflt;"]
        self.sets = {}
        self.records = {}
        self.serial = 0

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

    def lookup(self, rules, feature="calt"):
        name = self.ident()
        self.source.append(
            f"lookup {name} useExtension {{" + "\n".join(rules) + f"}} {name};"
        )
        if feature:
            self.source.append(f"feature {feature} {{ lookup {name}; }} {feature};")
        return name

    def mapping(self, pairs, feature=None):
        return self.lookup([f"sub {a} by {b};" for a, b in pairs], feature)

    def install(self, plugin):
        if plugin.name in self.records:
            raise ValueError(f"Duplicate plugin {plugin.name}")
        self.records[plugin.name] = {}
        ink = {
            k: self.color(plugin.name + "." + k, *v) for k, v in plugin.palette.items()
        }
        tags = {}
        for label in plugin.sets:
            if len(self.sets) >= 10:
                raise ValueError("All stylistic sets assigned")
            tag = f"ss{len(self.sets) + 1:02}"
            self.sets[tag] = plugin.name + "." + label
            tags[label] = tag
        plugin.emit(self, ink, tags)

    def layout(self):
        font = self.font
        old = font["GSUB"].table if "GSUB" in font else None
        if self.serial == 0:
            return {}
        addOpenTypeFeaturesFromString(font, "\n".join(self.source), tables=["GSUB"])
        new = font["GSUB"].table
        if not old:
            return {}
        records = old.FeatureList.FeatureRecord
        used = {f.FeatureTag for f in records} | set(self.sets)
        moved = {}
        for f in records:
            if f.FeatureTag in self.sets or f.FeatureTag == "calt":
                tag = moved.setdefault(
                    f.FeatureTag,
                    next(
                        f"ss{i:02}" for i in range(11, 100) if f"ss{i:02}" not in used
                    ),
                )
                used.add(tag)
                f.FeatureTag = tag
        # Keep the base language systems and append our features to each one.
        n = len(old.LookupList.Lookup)
        indices = {i: i + n for i in range(len(new.LookupList.Lookup))}
        new.LookupList.mapLookups(indices)
        new.FeatureList.mapLookups(indices)
        old.LookupList.Lookup.extend(new.LookupList.Lookup)
        old.LookupList.LookupCount = len(old.LookupList.Lookup)
        first = len(records)
        records.extend(new.FeatureList.FeatureRecord)
        for script in old.ScriptList.ScriptRecord:
            s = script.Script
            for lang in [s.DefaultLangSys] + [l.LangSys for l in s.LangSysRecord]:
                if lang:
                    lang.FeatureIndex.extend(range(first, len(records)))
                    lang.FeatureCount = len(lang.FeatureIndex)
        ids = sorted(range(len(records)), key=lambda i: records[i].FeatureTag)
        old.ScriptList.mapFeatures({j: i for i, j in enumerate(ids)})
        records[:] = [records[i] for i in ids]
        old.FeatureList.FeatureCount = len(records)
        font["GSUB"].table = old
        return moved


def rgba(hexcode):
    b = bytes.fromhex(hexcode.lstrip("#"))
    return tuple(x / 255 for x in (b + b"\xff" if len(b) == 3 else b))


def build(plugins, base="sans", name="Geist Mega", out="dist", *, write_woff2=True):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,47}", name):
        raise ValueError("Invalid family name")
    folder = Path(out)
    folder.mkdir(exist_ok=True, parents=True)
    slug = name.lower().replace(" ", "-")
    font = load(base)
    c = Compiler(font)
    for p in sorted(plugins, key=lambda p: p.priority):
        c.install(p)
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
    css += f'.{slug} {{ font-family: "{name}"; letter-spacing: 0; font-feature-settings: "calt" 1, "liga" 0; }}\n'
    (folder / f"{slug}.css").write_text(css)
    font.save(folder / f"{slug}.ttf")
    if write_woff2:
        font.flavor = "woff2"
        path = folder / f"{slug}.woff2"
        font.save(path)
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
        lookups=len(font["GSUB"].table.LookupList.Lookup) if "GSUB" in font else 0,
        woff2=path.stat().st_size if write_woff2 else None,
    )
    (folder / f"{slug}.json").write_text(json.dumps(manifest, indent=2))
    return manifest
