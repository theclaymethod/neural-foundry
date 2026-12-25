import argparse, json, re
from pathlib import Path
from .compiler import build
from .recipes import ALL, DEFAULT_REWRITES, DEFAULT_TYPOS, DEFAULT_WORDS, LAB, recipe
from .primitives.word_rules import STYLES
from .primitives.neural_fsm import tokens, train, predict
from .verify import parity, run


def main():
    parser = argparse.ArgumentParser(description="Neural Foundry")
    cmd = parser.add_subparsers(dest="command", required=True)
    b = cmd.add_parser("build")
    b.add_argument(
        "--mix",
        nargs="+",
        default=ALL,
        help=f"{', '.join([*ALL, *LAB])} or neural:model.json",
    )
    b.add_argument(
        "--rewrites",
        nargs="+",
        default=DEFAULT_REWRITES,
        metavar="'WORD = SUGGESTION !!'",
    )
    b.add_argument(
        "--corrections", nargs="+", default=DEFAULT_TYPOS, metavar="'TYPO = WORD'"
    )
    b.add_argument("--words", nargs="+", default=DEFAULT_WORDS)
    b.add_argument("--case", choices=["fold", "exact", "title"], default="fold")
    b.add_argument("--style", choices=STYLES, default="redline")
    b.add_argument("--base", default="sans")
    b.add_argument("--name", default="Geist Mega")
    b.add_argument("--out", default="dist")
    t = cmd.add_parser("train")
    for flag in ("positive", "negative"):
        t.add_argument("--" + flag, type=Path)
    t.add_argument("--class", dest="classes", action="append", metavar="LABEL=FILE")
    t.add_argument("--name", required=True)
    t.add_argument("--states", type=int, default=64)
    t.add_argument("--style", choices=STYLES, default="highlight")
    t.add_argument("--out", type=Path, default=Path("plugins"))
    t.add_argument("--eval-positive", type=Path)
    t.add_argument("--eval-negative", type=Path)
    cmd.add_parser("test")
    cmd.add_parser("serve").add_argument("--port", type=int, default=8930)
    e = cmd.add_parser("export")
    e.add_argument("--base-path", default="")
    e.add_argument("--out", type=Path, default=Path("dist/site"))
    a = parser.parse_args()
    try:
        if a.command == "build":
            m = build(
                [
                    recipe(k, a.words, a.style, a.case, a.rewrites, a.corrections)
                    for k in a.mix
                ],
                a.base,
                a.name,
                a.out,
            )
            print(
                Path(a.out) / m["slug"],
                m["woff2"],
                "WOFF2 bytes",
                m["lookups"],
                "lookups",
                m["sets"],
            )
        elif a.command == "train":
            if not re.fullmatch("[a-zA-Z0-9_-]+", a.name):
                parser.error("Invalid plugin name")
            if a.classes:
                if a.positive or a.negative:
                    parser.error("Choose binary or syntax training")
                classes = {
                    k: Path(v).read_text()
                    for k, v in (arg.split("=", 1) for arg in a.classes)
                }
                model = train("", "", a.name, states=a.states, classes=classes)
                words = tokens(" ".join(classes.values()))
                if a.eval_positive or a.eval_negative:
                    parser.error("Evaluation flags require binary training")
            else:
                if not a.positive or not a.negative:
                    parser.error("Supply --positive and --negative or repeated --class")
                pos, neg = a.positive.read_text(), a.negative.read_text()
                model = train(pos, neg, a.name, a.style, a.states)
                words = tokens(pos) + tokens(neg)
            if a.eval_positive or a.eval_negative:
                if not (a.eval_positive and a.eval_negative):
                    parser.error("Supply both evaluation files")
                examples = [
                    (x, y)
                    for f, y in [(a.eval_positive, True), (a.eval_negative, False)]
                    for x in tokens(f.read_text())
                ]
                if not examples or set(words).intersection(x for x, y in examples):
                    parser.error("Use disjoint, nonempty evaluation words")
                print(
                    "Held out",
                    sum(predict(model, x) == y for x, y in examples),
                    "/",
                    len(examples),
                )
                words.extend(x for x, y in examples)
            print("Exact HarfBuzz parity on", parity(model, words), "words")
            a.out.mkdir(parents=True, exist_ok=True)
            path = a.out / (a.name + ".json")
            path.write_text(json.dumps(model))
            print(path)
        elif a.command == "test":
            run()
        elif a.command == "export":
            from .server import export

            print(export(a.base_path.rstrip("/"), a.out))
        else:
            from .server import serve

            serve(a.port)
    except (KeyError, ValueError, OSError) as err:
        parser.error(str(err))
