"""Public, executable checks shared by the CLI and pytest."""

import random, string, tempfile
from functools import lru_cache
from pathlib import Path
from .compiler import build
from .recipes import ALL, recipe
from .shaping import Shaper
from .primitives.neural_fsm import neural_fsm, predict, train


def parity(model, words=()):
    rng = random.Random(42)
    corpus = set(words) | {
        "".join(rng.choices(string.ascii_letters, k=rng.randint(1, 30)))
        for _ in range(512)
    }
    with tempfile.TemporaryDirectory() as out:
        m = build([neural_fsm(model)], out=out)
        s = Shaper(Path(out) / "geist-mega.woff2")
        records = m["plugins"][model["name"]]
        for w in sorted(corpus):
            label = predict(model, w)
            styled = (
                records["classes"].get(model["classes"][label])
                if "classes" in model
                else records["styled"]
            )
            expected = [styled[x] if label else s.font.getBestCmap()[ord(x)] for x in w]
            if s.shape(w) != expected:
                raise AssertionError(f"Inference mismatch for {w}")
    return len(corpus)


@lru_cache
def inspect_mix(keys=ALL, base="sans"):
    with tempfile.TemporaryDirectory() as out:
        m = build([recipe(k) for k in keys], base=base, out=out)
        return m, Shaper(Path(out) / "geist-mega.woff2")


def verify_neural():
    parity(
        recipe("neural_slop").model,
        ["hyperalignment", "raincoat", "milk", "optimizable"],
    )


def verify_mixer():
    m, s = inspect_mix()
    samples = {
        "spoilers": "||hidden #FF4F00 [Cmd]||",
        "shortcuts": "[Cmd][K][Shift][Enter]",
        "sparkline": "[2,5,8,4,9]",
        "redline": "Circle Back",
        "neural_slop": "hyperalignment",
    }
    full = " ".join(samples.values())
    actual = s.shape(full)
    for plugin, w in samples.items():
        i = full.index(w)
        expected = [m["plugins"][plugin]["styled"][x] for x in w]
        if actual[i : i + len(w)] != expected:
            raise AssertionError(plugin)
    if s.shape("[2,5,8]", **{next(iter(m["sets"])): True}) == s.shape("[2,5,8]"):
        raise AssertionError("chart switch")


def verify_boundaries():
    from .primitives.word_rules import word_rules

    with tempfile.TemporaryDirectory() as out:
        m = build([word_rules(["bird", "bird song", "bird song book"])], out=out)
        sh = Shaper(Path(out) / "geist-mega.ttf")
        marks = m["plugins"]["redline"]["styled"]
        for w, span in [
            ("Bird song book", 14),
            ("bird song books", 9),
            ("bird songs", 4),
            ("birdie", 0),
            ("bluebird", 0),
            ("bird2", 0),
            ("bird_x", 0),
            ("bird!", 4),
        ]:
            if sh.shape(w) != [
                marks[x] if i < span else sh.font.getBestCmap()[ord(x)]
                for i, x in enumerate(w)
            ]:
                raise AssertionError(w)


def verify_hex():
    _, s = inspect_mix()
    for text, want in [
        ("#FF4F00", "ff4f00"),
        ("#0a0", "00aa00"),
        ("#AbC123", "aacc22"),
    ]:
        g = s.shape(text)[0]
        idx = s.font["COLR"].ColorLayers[g][0].colorID
        color = s.font["CPAL"].palettes[0][idx]
        if bytes([color.red, color.green, color.blue]).hex() != want:
            raise AssertionError(text)
    # The number highlighter intentionally paints digits in malformed widgets.
    _, s = inspect_mix(tuple(k for k in ALL if k != "codeshape"))
    for w in ["#1234", "#12", "#12345G", "#1234567", "||open", "[2,,3]"]:
        if s.shape(w) != s.shape(w, calt=False):
            raise AssertionError(w)


def verify_training():
    positive = "garden flowers sunlight apple green"
    negative = "network routing signals data packet"
    model = train(positive, negative, "demo", "strike", 16)
    if len(model["transition"]) != 16 or len(set(model["head"])) != 2:
        raise AssertionError("Small trainer failed to separate classes")
    parity(model, (positive + " " + negative).split())


def verify_palettes():
    m, s = inspect_mix()
    foil = m["palette"]["spoilers.foil"]
    secret = m["palette"]["spoilers.secret"]
    palettes = s.font["CPAL"].palettes
    if [(p[foil].alpha, p[secret].alpha) for p in palettes] != [
        (255, 0),
        (255, 0),
        (0, 255),
    ]:
        raise AssertionError("Reveal must exchange the foil and text")
    tags = [r.FeatureTag for r in s.font["GSUB"].table.FeatureList.FeatureRecord]
    if any(tags.count(k) != 1 for k in [*m["sets"], *m["base_remap"].values()]):
        raise AssertionError("Stylistic set collision")


def verify_styles():
    from .primitives.word_rules import word_rules, STYLES

    with tempfile.TemporaryDirectory() as out:
        items = [word_rules([w], w, case="exact", name=w) for w in STYLES]
        m = build(items, out=out)
        s = Shaper(Path(out) / "geist-mega.ttf")
        for word in STYLES:
            if s.shape(word) != [
                m["plugins"][word]["styled"][x] for x in word
            ] or s.shape(word.title()) != s.shape(word.title(), calt=False):
                raise AssertionError(word)


def verify_budgets():
    for k in ALL:
        m, s = inspect_mix((k,))
        if m["woff2"] > 130 * 1024:
            raise AssertionError(k)
        print(k, m["woff2"], "bytes")
        sample = dict(
            codeshape="because",
            hex="#FF4F00",
            redline="synergy",
            shortcuts="[Cmd]",
            sparkline="[2,3]",
            spoilers="||hidden||",
            neural_slop="hyperalignment",
        )[k]
        if s.shape(sample) == s.shape(sample, calt=False):
            raise AssertionError(f"Inactive recipe {k}")
        s.shape("||hidden|| [K] #0a0 [2,3] synergy hyperalignment")
    for base in ["sans", "mono"]:
        m, s = inspect_mix(ALL, base)
        print(base, "mega", m["woff2"], "bytes", m["lookups"], "lookups")
        if m["woff2"] > 200 * 1024:
            raise AssertionError(base)
        s.shape("||hidden|| [K] #0a0 [2,3] synergy hyperalignment")


def run():
    for check in [
        verify_training,
        verify_webgpu_exports,
        verify_codeshape,
        verify_custom_font,
        verify_palettes,
        verify_styles,
        verify_neural,
        verify_mixer,
        verify_boundaries,
        verify_hex,
        verify_budgets,
    ]:
        check()
        print(check.__name__, "passed")


def verify_webgpu_exports():
    """Actual Chrome Metal exports, independently replayed with uharfbuzz."""
    import json
    from .browser import exported

    for preset in ["voice", "syntax"]:
        model = json.loads(
            (Path(__file__).parent / "assets" / f"{preset}-webgpu.json").read_text()
        )
        exported(model)
        count = parity(
            model,
            [
                "queryparser",
                "collect",
                "milk",
                "synergization",
                "imagerenderer",
                "hyperalignment",
            ],
        )
        print(preset, "exact GPU export parity", count)
        if set(model["head"]) != set(range(len(model.get("classes", [0, 1])))):
            raise AssertionError("Missing learned class")


def verify_codeshape():
    for keys in [("codeshape",), ALL]:
        m, s = inspect_mix(keys)
        for key, examples in {
            "keyword": ["If", "however", "because", "unless", "must"],
            "comment": ["(try this)", "maybe", "note:", "roughly"],
            "constant": ["10x", "95%", "$40", "2026", "3.9s"],
            "entity": ["API_KEY", "@nick", "CamelCase"],
            "string": ['"hello there"', "`some code`"],
        }.items():
            for sample in examples:
                for glyph in s.shape(sample):
                    layers = s.font["COLR"].ColorLayers.get(glyph, [])
                    if (
                        not layers
                        or layers[0].colorID != m["palette"]["codeshape." + key]
                    ):
                        raise AssertionError((sample, glyph, key))
        if keys == ("codeshape",):
            for sample in ["butter", "gift", '"unfinished', "(unfinished"]:
                if s.shape(sample) != s.shape(sample, calt=False):
                    raise AssertionError(sample)


def verify_custom_font():
    base = Path(__file__).parent / "assets/JetBrainsMono.ttf"
    m, s = inspect_mix(("codeshape", "spoilers"), base)
    if not m["base_remap"].get("calt"):
        raise AssertionError("Base lookup precedence")
    for sample in ["||hidden||", "however", "API_KEY", "95%"]:
        if s.shape(sample) == s.shape(sample, calt=False):
            raise AssertionError(sample)
