import json
from .codeshape import codeshape
from pathlib import Path
from ..compiler import ASSETS
from ..primitives.word_rules import word_rules
from ..primitives.delimiter_span import delimiter_span, keycaps
from ..primitives.pattern_fsm import sparkline, hex_swatches
from ..primitives.neural_fsm import neural_fsm

ALL = (
    "spoilers",
    "shortcuts",
    "sparkline",
    "hex",
    "redline",
    "codeshape",
    "neural_slop",
)
DEFAULT_WORDS = ("leverage", "circle back", "synergy")


def recipe(key, words=DEFAULT_WORDS, style="redline", case="fold"):
    if key.startswith("neural:"):
        path = Path(key[7:])
        if not path.exists():
            path = Path("plugins") / (key[7:] + ".json")
        return neural_fsm(json.loads(path.read_text()))
    if key == "neural_slop":
        return neural_fsm(json.loads((ASSETS / "neural_slop.json").read_text()))
    if key == "redline":
        return word_rules(words, style, case)
    return {
        "hex": hex_swatches,
        "codeshape": codeshape,
        "spoilers": delimiter_span,
        "shortcuts": keycaps,
        "sparkline": sparkline,
    }[key]()
