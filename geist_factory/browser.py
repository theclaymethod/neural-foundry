"""Python entry point for the Pyodide compiler worker."""

import json
import re
from pathlib import Path

from fontTools.ttLib import TTFont

from .compiler import build
from .primitives.neural_fsm import neural_fsm
from .recipes import ALL, recipe


def exported(model):
    if (
        not isinstance(model, dict)
        or not re.fullmatch("[A-Za-z0-9_-]{1,48}", model.get("name", ""))
        or model["name"] in ALL
    ):
        raise ValueError("Use a unique model name")
    v = model.get("version")
    if v not in (1, 2) or set(model) != {
        "name",
        "version",
        "head",
        "transition",
        "style" if v == 1 else "classes",
    }:
        raise ValueError("Unexpected plugin schema")
    if v == 2 and not model["classes"]:
        raise ValueError("Missing classes")
    return neural_fsm(model)


def render(config):
    args = json.loads(config)
    if not set(args["mix"]) <= set(ALL):
        raise ValueError("Unknown recipe. Check geist_factory_list_plugins.")
    plugins = [recipe(k, args["words"], args["style"]) for k in args["mix"]]
    if args.get("plugin"):
        plugins.append(exported(args["plugin"]))
    base = args["base"]
    if base not in ("mono", "sans", "custom"):
        raise ValueError("Choose sans, mono or custom")
    meta = build(
        plugins,
        base="custom.font" if base == "custom" else base,
        out=".",
        write_woff2=False,
    )
    neural = next((p for p in plugins if p.model), None)
    glyphs = {}
    if neural:
        font = TTFont("geist-mega.ttf")
        info = meta["plugins"][neural.name]
        forms = info["classes"] if "classes" in info else {"positive": info["styled"]}
        glyphs = {
            k: {x: font.getGlyphID(g) for x, g in chars.items()}
            for k, chars in forms.items()
        }
    return json.dumps(
        {
            **{k: meta[k] for k in ("lookups", "sets", "palette")},
            "glyphs": glyphs,
            "model": neural.model if neural else None,
            "css": Path("geist-mega.css").read_text(),
        }
    )
