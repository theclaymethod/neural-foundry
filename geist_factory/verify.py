"""Public, executable checks shared by the CLI and pytest."""

import json, random, re, string, tempfile
from functools import lru_cache
from pathlib import Path
from .browser import exported
from .compiler import ASSETS, build
from .recipes import ALL, DEFAULT_TYPOS, LAB, SHOWCASE_SETS, network, recipe
from .shaping import Shaper
from .showcase import WEB, compile_showcase
from .primitives.bionic import fixation
from .primitives.context_net import clauses, verdicts
from .primitives.heads import elect
from .primitives.inline import parse_typos, segment_word
from .primitives.machines import check, play_out
from .primitives.neural_fsm import neural_fsm, predict, train
from .primitives.vm import evaluate
from .primitives.worlds import (
    GEMS,
    GENERATIONS,
    KEYS,
    MOVES,
    PATROL,
    evolve,
    explore,
    reachable,
)


def parity(model, words=()):
    rng = random.Random(42)
    corpus = set(words) | {
        "".join(rng.choices(string.ascii_letters, k=rng.randint(1, 30)))
        for _ in range(512)
    }
    with tempfile.TemporaryDirectory() as out:
        m = build([neural_fsm(model)], out=out, write_woff2=False)
        s = Shaper(Path(out) / "geist-mega.ttf")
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
        return m, Shaper(Path(out) / "geist-mega.ttf")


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


def verify_bionic_anchors():
    """Bold letters arrive after the chips, which must still find their word."""
    spots = [
        inspect_plugins(*keys)[1].annotations("we leverage it")[0][1:]
        for keys in (("rewrites",), ("rewrites", "bionic"))
    ]
    if spots[0][0] != spots[1][0] or spots[0][2] != spots[1][2]:
        raise AssertionError(spots)
    if not -700 < spots[1][1] < 0:
        raise AssertionError(spots)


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


def shipped(name):
    """A model exported by the WebGPU trainer, checked like any upload."""
    model = json.loads((ASSETS / f"{name}-webgpu.json").read_text())
    exported(model)
    return model


@lru_cache
def inspect_plugins(*keys, base="sans"):
    plugins = [
        recipe(k) if k in (*ALL, *LAB) else network(shipped(k), chips=True)
        for k in keys
    ]
    with tempfile.TemporaryDirectory() as out:
        m = build(plugins, base=base, out=out)
        return m, Shaper(Path(out) / "geist-mega.ttf")


def curated(name):
    return json.loads((Path(__file__).parent / "web" / name).read_text())


def verify_voting_heads():
    """Every shipped word and random string must elect the reference class."""
    rng = random.Random(3)
    corpus = {
        w
        for dataset in curated("demo.json")
        for part in ("train", "unseen")
        for text in dataset[part].values()
        for w in re.findall("[a-z]+", text.lower())
    } | {
        "".join(rng.choices(string.ascii_lowercase, k=rng.randint(1, 20)))
        for _ in range(400)
    }
    for key in ("corporate", "code"):
        model = shipped(key)
        m, s = inspect_plugins(key)
        record = m["plugins"][model["name"]]
        styles = record.get("classes") or {"positive": record["styled"]}
        classes = [None, *(set(chars.values()) for chars in styles.values())]
        for w in sorted(corpus):
            label = elect(model, w)
            glyphs = set(s.shape(w))
            if label and not glyphs <= classes[label]:
                raise AssertionError((key, w, label))
            if not label and any(glyphs & forms for forms in classes[1:]):
                raise AssertionError((key, w, "painted plain"))
        # No vote may leak from one word into the next.
        spoken = rng.sample(sorted(corpus), 600)
        for start in range(0, len(spoken), 12):
            line = spoken[start : start + 12]
            glyphs, at = s.shape(" ".join(line)), 0
            for w in line:
                seen = {glyphs[at + i] for i in range(len(w))}
                want = {k for k, forms in enumerate(classes) if k and seen <= forms}
                if want != ({elect(model, w)} - {0}):
                    raise AssertionError((key, " ".join(line), w))
                at += len(w) + 1
        print(key, "voting heads parity", len(corpus), m["woff2"], "bytes")


def read_classes(shaper, record, text):
    glyphs = shaper.shape(text)
    painted = {g: k for k, chars in record["classes"].items() for g in chars.values()}
    return [
        painted.get(glyphs[w.end() - 1], "plain")
        for w in re.finditer("[a-z]+", text, re.I)
    ]


def verify_sentence_memory():
    """Compare every word of every unseen phrase, given all words before it."""
    model = shipped("scope")
    m, s = inspect_plugins("scope")
    record = m["plugins"]["scope"]
    phrases = [
        line
        for text in curated("scopes.json")["validation"].values()
        for line in text.splitlines()
    ]
    pairs = [f"{a}. {b}; {c}" for a, b, c in zip(phrases, phrases[60:], phrases[90:])]
    seen = 0
    for text in [*phrases, *pairs]:
        want = [
            model["classes"][k]
            for clause in clauses(text)
            for k in verdicts(model, clause)
        ]
        if read_classes(s, record, text) != want:
            raise AssertionError(text)
        seen += len(want)
    print("sentence memory parity", seen, "words", m["woff2"], "bytes")
    last = lambda text: read_classes(s, record, text)[-1]
    far = "the launch was not for our team by any measure "
    if (last(far + "reliable"), last("the launch was reliable")) != (
        "negated",
        "praise",
    ):
        raise AssertionError("Memory must cross word boundaries")
    if last(far.strip() + ". it was reliable") != "praise":
        raise AssertionError("A stop must clear the memory")


def printed(shaper, record, text):
    drawn = [
        (cluster, x, record["printed"][name])
        for name, cluster, x, _ in shaper.annotations(text)
        if record["printed"].get(name)
    ]
    ends = dict.fromkeys(cluster for cluster, _, _ in drawn)
    return ["".join(t for c, _, t in sorted(drawn) if c == at) for at in ends]


def verify_calculator():
    m, s = inspect_plugins("calculator")
    record = m["plugins"]["calculator"]
    rng = random.Random(5)
    number = lambda: rng.randint(0, 10 ** rng.randint(1, 4) - 1)
    cases = [f"{number()}{rng.choice('+-*x')}{number()}=" for _ in range(500)]
    cases += [
        f"{number()}{u}=" for u in ("km", "mi", "kg", "lb", "C") for _ in range(50)
    ]
    cases += ["9999+9999=", "9999*9999=", "0-9999=", "7-7=", "12 + 30 =", "9999C="]
    for case in cases:
        if printed(s, record, case) != [evaluate(case)]:
            raise AssertionError((case, evaluate(case), printed(s, record, case)))
    for quiet in ("1+2+3=", "12345+1=", "1.5+2=", "a12+3=", "12+=", "12+3", "3 4="):
        if s.annotations(quiet):
            raise AssertionError(quiet)
    print("calculator parity", len(cases), m["woff2"], "bytes")


def verify_task_counter():
    m, s = inspect_plugins("tasks")
    record = m["plugins"]["tasks"]
    rng = random.Random(6)
    for total in range(15):
        boxes = [rng.random() < 0.5 for _ in range(total)]
        text = " ".join("[x] done" if b else "[ ] open" for b in boxes) + " [=]"
        want = f"{sum(boxes)}/{total}" if total <= 12 else "12+"
        if printed(s, record, text) != [want]:
            raise AssertionError((text, want, printed(s, record, text)))


def shown(shaper, record, text):
    """What a reader sees where the font draws other letters than were typed."""
    glyphs = shaper.shape(text)
    return "".join(record["shown"].get(g, x) for g, x in zip(glyphs, text))


def verify_autocorrect():
    m, s = inspect_plugins("autocorrect")
    record = m["plugins"]["autocorrect"]
    for source, target in parse_typos(DEFAULT_TYPOS).items():
        for typed, want in ((source, target), (source.title(), target.capitalize())):
            for frame in ("{}", "a {}, b", "({})"):
                text = frame.format(typed)
                if shown(s, record, text) != frame.format(want):
                    raise AssertionError((text, shown(s, record, text)))
        for quiet in (source + "x", "x" + source, source + "2"):
            if shown(s, record, quiet) != quiet:
                raise AssertionError(quiet)


def verify_readouts():
    m, s = inspect_plugins("meter", "rgb")
    meter, rgb = (m["plugins"][k] for k in ("meter", "rgb"))
    for n in range(101):
        if printed(s, meter, f"at {n}% now") != [f"{n}%"]:
            raise AssertionError(n)
    rng = random.Random(8)
    colors = [bytes(rng.choices(range(256), k=3)) for _ in range(120)]
    for color in [*colors, b"\0\0\0", b"\xff\xff\xff"]:
        for text in (f"#{color.hex()}=", f"#{color.hex().upper()}="):
            if printed(s, rgb, text) != [",".join(map(str, color))]:
                raise AssertionError((text, printed(s, rgb, text)))
    for quiet in (
        "3.5%",
        "101%",
        "1234%",
        "%",
        "#ecd17a",
        "ecd17a=",
        "#ecd17=",
        "#ecd17ag=",
    ):
        if s.annotations(quiet):
            raise AssertionError(quiet)


def verify_tint():
    m, s = inspect_plugins("tint")
    shades = m["plugins"]["tint"]["shades"]
    kinds = {
        g: (word, part)
        for word, parts in shades.items()
        for part, forms in parts.items()
        for g in forms.values()
    }

    def read(text):
        glyphs = s.shape(text)
        return [kinds.get(glyphs[w.start()]) for w in re.finditer(r"\w+", text)]

    for word in shades:
        name, after = (word, "name"), (word, "next")
        for text, want in {
            f"{word} roses grow": [name, after, None],
            f"{word.title()} Android": [name, after],
            f"{word} and roses": [name, None, None],
            f"{word}, roses": [name, None],
            f"in{word} roses": [None, None],
        }.items():
            if read(text) != want:
                raise AssertionError((text, read(text)))


def verify_tokens():
    m, s = inspect_plugins("tokens")
    blocks = m["plugins"]["tokens"]["blocks"]
    kinds = {g: (k, part) for k, b in enumerate(blocks) for part in b for g in b[part]}
    pieces = set(json.loads((ASSETS / "tokens.json").read_text()))
    rng = random.Random(9)
    words = re.findall("[a-z]+", " ".join(curated("demo.json")[3]["unseen"].values()))
    words += ["supercalifragilistic", "Tokenization"]
    words += ["".join(rng.choices(string.ascii_lowercase, k=9)) for _ in range(200)]
    for word in words:
        want = [
            (k % len(blocks), "inside" if i else "start")
            for k, piece in enumerate(segment_word(word, pieces))
            for i, _ in enumerate(piece)
        ]
        if [kinds[g] for g in s.shape(word)] != want:
            raise AssertionError(word)
    starts = [kinds[g] for g in s.shape("an 1234 an") if g in kinds]
    if [k for k, part in starts if part == "start"] != [0, 1, 2, 3]:
        raise AssertionError("Colors must keep cycling across spaces")


def verify_invariants():
    m, s = inspect_plugins("invariants")
    record = m["plugins"]["invariants"]
    broken = set(record["broken"].values())
    rng = random.Random(10)
    for _ in range(500):
        steps = rng.choices(("inc", "dec", "reset"), (5, 2, 1), k=rng.randint(0, 9))
        head = f"inv {rng.choice(('n', 'count'))}<{rng.randint(1, 9)} | n={rng.randint(0, 9)}"
        text = head + "".join(f" -> {step}" for step in steps) + " ?"
        verdict, at = check(text)
        if printed(s, record, text) != [verdict.upper()]:
            raise AssertionError((text, verdict, printed(s, record, text)))
        red = {i for i, g in enumerate(s.shape(text)) if g in broken}
        states = [m.span() for m in re.finditer(r"n=\d|(?<=> )[a-z]+", text)]
        if red != (set() if at is None else set(range(*states[at]))):
            raise AssertionError((text, at, red))
    for quiet in ("is it ok ?", "inv n<3 ?", "n=0 -> inc ?", "inv n<3 | n=0 -> inc"):
        if printed(s, record, quiet):
            raise AssertionError(quiet)


def verify_pet():
    m, s = inspect_plugins("pet")
    record = m["plugins"]["pet"]
    rng = random.Random(11)
    for _ in range(300):
        text = "pet: " + " ".join(
            rng.choices(("feed", "play", "nap"), k=rng.randint(1, 12))
        )
        hearts, action, frame = play_out(text)
        drawn = [record["sprites"][a[0]] for a in s.annotations(text)]
        if drawn != [f"frame {frame}", action, f"{hearts} hearts"]:
            raise AssertionError((text, drawn))
        if len({x[2:] for x in s.annotations(text)}) != 1:
            raise AssertionError("Sprite layers must share one origin")
    if s.annotations("carpet: feed") or s.annotations("pet: feeding"):
        raise AssertionError("Whole words only")


def verify_automaton():
    """The font must grow the same rows as the reference for all 256 rules."""
    rng = random.Random(13)
    for base in ("sans", "mono"):
        m, s = inspect_plugins("automaton", base=base)
        record = m["plugins"]["automaton"]
        for rule in range(256):
            row = [rng.randint(0, 1) for _ in range(rng.randint(1, 24))]
            head = f"rule{rule}: "
            text = head + "".join(map(str, row))
            rows = [[0] * len(row) for _ in range(GENERATIONS)]
            for glyph, cluster, *_ in s.annotations(text):
                for generation in record["grid"][glyph]:
                    rows[generation][cluster - len(head)] = 1
            if rows != evolve(rule, row):
                raise AssertionError((base, text))
        wide = [int(i == 32) for i in range(65)]
        drawn = s.annotations("rule90: " + "".join(map(str, wide)))
        if sum(len(record["grid"][a[0]]) for a in drawn) != sum(
            map(sum, evolve(90, wide))
        ):
            raise AssertionError("A wide grid must grow every row")
        for text in ("rule256: 1", "rule: 1", "rule90 1", "rule90:1", "0101"):
            if s.annotations(text):
                raise AssertionError(text)


def verify_maze():
    """Play random games and every shortest path, and compare each board."""
    rng = random.Random(14)
    m, s = inspect_plugins("maze")
    sprites = m["plugins"]["maze"]["sprites"]
    routes = reachable()
    if "escaped" not in routes or "caught" not in routes:
        raise AssertionError("A game needs both endings")
    games = rng.sample([*routes.values()], 400)
    games += [routes["escaped"], routes["caught"], ""]
    games += ["".join(rng.choices([*KEYS], k=rng.randint(0, 60))) for _ in range(300)]
    games += ["ws" * (MOVES // 2 + 5)]
    for moves in games:
        text = "maze: " + moves
        state = explore(text)
        drawn = [sprites[a[0]] for a in s.annotations(text)]
        if state in ("escaped", "caught"):
            want = ["maze", state]
        else:
            at, key, gems, phase = state
            want = [
                "maze",
                *(["holding the key"] if key else ["locked door", "key"]),
                *("gem at {},{}".format(*g) for g in GEMS if g not in gems),
                *([f"{len(gems)} gems"] if gems else []),
                "cat at {},{}".format(*at),
                "ghost at {},{}".format(*PATROL[phase]),
            ]
        if drawn != want:
            raise AssertionError((text, drawn, want))
        if len({a[1:] for a in s.annotations(text)}) != 1:
            raise AssertionError("Every sprite must share one origin")
    if s.annotations("amaze: ss") or s.annotations("maze ss"):
        raise AssertionError("Whole words only")


def verify_showcase():
    """The shipped wall font must match its sources, and draw every exhibit."""
    with tempfile.TemporaryDirectory() as out:
        m = compile_showcase(out)
        path = Path(out) / f"{m['slug']}.woff2"
        if path.read_bytes() != (WEB / "showcase.woff2").read_bytes():
            raise AssertionError("Run python -m geist_factory.showcase")
        s = Shaper(path)
    page = (WEB / "wall.html").read_text()
    css = (WEB / "wall.css").read_text()
    for tag, name in m["sets"].items():
        if name in SHOWCASE_SETS and not re.search(
            rf"{name}[^{{}}]*\{{[^}}]*'{tag}' 1", css
        ):
            raise AssertionError(f"wall.css must open {name} with {tag}")
    fields = re.findall(r"<textarea[^>]*>\n(.*?)</textarea", page, re.S)
    if len(fields) != len(re.findall("<section", page)):
        raise AssertionError("Every exhibit needs one editable field")
    everything = dict.fromkeys(m["sets"], True)
    for line in "\n".join(fields).replace("&lt;", "<").split("\n"):
        if s.shape(line, **everything) == s.shape(line, calt=False):
            raise AssertionError(f"Nothing happens in {line!r}")
    print("showcase", m["woff2"], "bytes", m["lookups"], "lookups")


def verify_bionic():
    """Bold the right letters on every base, on plain and painted words alike."""
    rng = random.Random(12)
    words = ["".join(rng.choices(string.ascii_letters, k=k)) for k in range(1, 30)]
    text = "don't in-depth " + " ".join(words)
    for base in ("sans", "mono", ASSETS / "JetBrainsMono.ttf"):
        m, s = inspect_plugins("bionic", base=base)
        dark = set(m["plugins"]["bionic"]["bold"].values())
        got = {i for i, g in enumerate(s.shape(text)) if g in dark}
        want = {
            w.start() + i
            for w in re.finditer("[a-z]+(?:'[a-z]+)?", text, re.I)
            for i in range(fixation(len(w[0].split("'")[0])))
        }
        if got != want:
            raise AssertionError((base, got ^ want))
    m, s = inspect_plugins("bionic", "corporate", "code", "redline")
    dark = set(m["plugins"]["bionic"]["bold"].values())
    glyphs = s.shape("hyperalignment circle back return")
    ink = s.font["COLR"].ColorLayers
    if [g in dark for g in glyphs[:7]] != [True] * 5 + [False] * 2:
        raise AssertionError("Painted words must turn bold too")
    if not all(g in ink for g in glyphs[:14]):
        raise AssertionError("Bold letters must keep their paint")


def verify_annotation_layout():
    """Chips must float clear of the text and never move it."""
    m, s = inspect_plugins("scope", "rewrites", "calculator", "tasks")
    record = m["plugins"]["rewrites"]
    glyphs = s.font["glyf"]
    for text, plugin, above in (
        ("it was reliable", "scope", True),
        ("we leverage it", "rewrites", False),
    ):
        chip = next(
            a
            for a in s.annotations(text)
            if a[0] in m["plugins"][plugin]["chips"].values()
        )
        box = glyphs[chip[0]]
        low, high = box.yMin + chip[3], box.yMax + chip[3]
        if not (low >= 740 if above else high <= -200):
            raise AssertionError((text, low, high))
    chip, dot = s.annotations("leverage")
    if chip[0] != record["chips"]["leverage"] or dot[0] != record["dots"]["medium"]:
        raise AssertionError("A severity dot must hang on its chip")
    text = "It was never reliable, 12*14= [x] [=] circle back"
    ink = s.font["COLR"].ColorLayers
    hidden = [a for a in s.annotations(text) if a[0] not in ink]
    if hidden:
        raise AssertionError(("Registers left in the text", hidden))
    # Mono has no kerning, so any drift there would come from an annotation.
    _, mono = inspect_plugins("scope", *LAB, base="mono")
    advances = [
        [p.x_advance for *_, p in mono.layout(text, calt=calt) if p.x_advance]
        for calt in (True, False)
    ]
    if advances[0] != advances[1]:
        raise AssertionError("Annotations moved the text")
    if any(s.layout(text, calt=False)[i][1] != i for i in range(len(text))):
        raise AssertionError("Registers must not appear without calt")


def _verify_full_machine_base(base):
    m, s = inspect_plugins(
        "scope", "corporate", *LAB, "hex", "sparkline", base=base
    )
    text = "It was never reliable, so circle back. 26mi= #0a0 [2,5,8] [x] [=]"
    if read_classes(s, m["plugins"]["scope"], text)[3] != "negated":
        raise AssertionError(base)
    if printed(s, m["plugins"]["calculator"], text) != ["41.8km"]:
        raise AssertionError(base)
    if printed(s, m["plugins"]["tasks"], text) != ["1/1"]:
        raise AssertionError(base)
    if m["woff2"] > 220 * 1024:
        raise AssertionError((base, m["woff2"]))
    # Register lookups hide the text, and the browser prices that walk.
    walked = m["skips"]["GSUB"]
    if len(walked) != m["lookups"] or "3" not in walked or "2" in walked:
        raise AssertionError((base, walked))
    if not set(m["skips"]["GPOS"]) <= {"0", "1"}:
        raise AssertionError((base, m["skips"]["GPOS"]))
    print("full machine", base, m["woff2"], "bytes", m["lookups"], "lookups")


def verify_full_machine():
    """Two 32 head networks and every program share one font."""
    for base in ("sans", "mono", ASSETS / "JetBrainsMono.ttf"):
        _verify_full_machine_base(base)


def verify_largest_network():
    """A 64 head classifier must still fit beside sentence memory and the rest."""
    model = shipped("code")

    def rotated(heads):
        return [
            {**head, "next": [row[1:] + row[:1] for row in head["next"]]}
            for head in heads
        ]

    model = {
        **model,
        "forward": model["forward"] + rotated(model["forward"]),
        "backward": model["backward"] + rotated(model["backward"]),
    }
    with tempfile.TemporaryDirectory() as folder:
        m = build(
            [
                network(model),
                network(shipped("scope"), chips=True),
                *(recipe(key) for key in LAB if key not in ("tokens", "bionic")),
            ],
            out=folder,
        )
        s = Shaper(Path(folder) / "geist-mega.ttf")
    styles = m["plugins"][model["name"]]["classes"]
    for word in re.findall(
        "[a-z]+", " ".join(curated("demo.json")[1]["unseen"].values())
    ):
        label = elect(model, word)
        want = set(styles[model["classes"][label]].values()) if label else set()
        if label and not set(s.shape(word)) <= want:
            raise AssertionError((word, label))
    print("64 heads", m["woff2"], "bytes", m["lookups"], "lookups")


def _run_step(spec):
    import importlib
    mod = importlib.import_module("geist_factory.verify")
    if spec.startswith("full_machine:"):
        base_key = spec.split(":", 1)[1]
        base = mod.ASSETS / "JetBrainsMono.ttf" if base_key == "jetbrains" else base_key
        mod._verify_full_machine_base(base)
        return spec
    getattr(mod, spec)()
    return spec


def run():
    import concurrent.futures
    import os
    import time

    # Longest checks first so the parallel pool never idles on a straggler tail.
    steps = [
        "full_machine:sans",
        "full_machine:mono",
        "full_machine:jetbrains",
        "verify_annotation_layout",
        "verify_showcase",
        "verify_largest_network",
        "verify_budgets",
        "verify_sentence_memory",
        "verify_bionic",
        "verify_hex",
        "verify_voting_heads",
        "verify_maze",
        "verify_calculator",
        "verify_codeshape",
        "verify_automaton",
        "verify_webgpu_exports",
        "verify_bionic_anchors",
        "verify_task_counter",
        "verify_autocorrect",
        "verify_readouts",
        "verify_tint",
        "verify_tokens",
        "verify_invariants",
        "verify_pet",
        "verify_training",
        "verify_custom_font",
        "verify_palettes",
        "verify_styles",
        "verify_neural",
        "verify_mixer",
        "verify_boundaries",
    ]
    workers = 1 if os.environ.get("GEIST_VERIFY_SERIAL") == "1" else max(1, min(8, os.cpu_count() or 1))
    t0 = time.perf_counter()
    if workers == 1:
        for name in steps:
            _run_step(name)
            print(name, "passed")
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_run_step, name) for name in steps]
            for fut in concurrent.futures.as_completed(futures):
                print(fut.result(), "passed", flush=True)
    print(f"All {len(steps)} verify tasks passed in {time.perf_counter() - t0:.2f}s (workers={workers})")


def verify_webgpu_exports():
    """Actual Chrome Metal exports, independently replayed with uharfbuzz."""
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
