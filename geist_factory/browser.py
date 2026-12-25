"""Python entry point for the Pyodide compiler worker."""

import json
import re
from pathlib import Path

from fontTools.ttLib import TTFont

from .compiler import build
from .recipes import ALL, DEFAULT_REWRITES, DEFAULT_TYPOS, LAB, network, recipe

HEADS = {"forward", "backward", "bias"}
FIELDS = {
    1: {"head", "transition", "style"},
    2: {"head", "transition", "classes"},
    4: {"head", "phrases", "classes", *HEADS},
}


def exported(model, chips=False):
    if (
        not isinstance(model, dict)
        or not re.fullmatch("[A-Za-z0-9_-]{1,48}", model.get("name", ""))
        or model["name"] in (*ALL, *LAB)
    ):
        raise ValueError("Use a unique model name")
    v = model.get("version")
    kind = "classes" if "classes" in model else "style"
    fields = {3: {kind, *HEADS}, **FIELDS}.get(v)
    if not fields or set(model) != {"name", "version", *fields}:
        raise ValueError("Unexpected plugin schema")
    if "classes" in fields and not model["classes"]:
        raise ValueError("Missing classes")
    return network(model, chips)


def forms(record):
    return record["classes"] if "classes" in record else {"positive": record["styled"]}


def annotations(plugins):
    """Say in words what each zero-advance glyph shows."""
    found = {}
    for name, record in plugins.items():
        for text, glyph in record.get("chips", {}).items():
            found[glyph] = dict(plugin=name, kind="chip", text=text)
        for text, glyph in record.get("dots", {}).items():
            found[glyph] = dict(plugin=name, kind="severity", text=text)
        for bars in record.get("bars", {}).values():
            for level, glyph in enumerate(bars):
                found[glyph] = dict(plugin=name, kind="memory", text=str(level))
        for kind, key in (("result", "printed"), ("sprite", "sprites")):
            for glyph, text in record.get(key, {}).items():
                found[glyph] = dict(plugin=name, kind=kind, text=text)
    return found


def render(config):
    args = json.loads(config)
    if not set(args["mix"]) <= {*ALL, *LAB}:
        raise ValueError("Unknown recipe. Check geist_factory_list_plugins.")
    chips = bool(args.get("chips"))
    lines = dict(
        pairs=args.get("rewrites") or DEFAULT_REWRITES,
        typos=args.get("corrections") or DEFAULT_TYPOS,
    )
    plugins = [recipe(k, args["words"], args["style"], **lines) for k in args["mix"]]
    models = {}
    for slot in ("plugin", "context"):
        if args.get(slot):
            if (args[slot].get("version") == 4) != (slot == "context"):
                raise ValueError(
                    "Use word models as plugin and sentence models as context"
                )
            models[slot] = exported(args[slot], chips or slot == "context")
            plugins.append(models[slot])
    base = args["base"]
    if base not in ("mono", "sans", "custom"):
        raise ValueError("Choose sans, mono or custom")
    meta = build(
        plugins,
        base="custom.font" if base == "custom" else base,
        out=".",
        write_woff2=False,
        optional=args.get("optional") or (),
    )
    if "plugin" not in models:
        built_in = next((p for p in plugins if p.model and p.name in ALL), None)
        if built_in:
            models["plugin"] = built_in
    font = TTFont("geist-mega.ttf")

    def glyphs(slot):
        if slot not in models:
            return {}
        return {
            k: {x: font.getGlyphID(g) for x, g in chars.items()}
            for k, chars in forms(meta["plugins"][models[slot].name]).items()
        }

    return json.dumps(
        {
            **{k: meta[k] for k in ("lookups", "skips", "sets", "palette")},
            "glyphs": glyphs("plugin"),
            "model": models["plugin"].model if "plugin" in models else None,
            "contextGlyphs": glyphs("context"),
            "context": args.get("context"),
            "annotations": {
                font.getGlyphID(g): v for g, v in annotations(meta["plugins"]).items()
            },
            "bold": {
                font.getGlyphID(b): font.getGlyphID(g)
                for g, b in meta["plugins"].get("bionic", {}).get("bold", {}).items()
            },
            "css": Path("geist-mega.css").read_text(),
        }
    )
