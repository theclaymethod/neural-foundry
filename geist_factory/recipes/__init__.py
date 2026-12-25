import json
from .codeshape import codeshape
from pathlib import Path
from ..compiler import ASSETS
from ..primitives.word_rules import word_rules
from ..primitives.delimiter_span import delimiter_span, keycaps
from ..primitives.pattern_fsm import sparkline, hex_swatches
from ..primitives.neural_fsm import neural_fsm
from ..primitives.annotations import rewrites
from ..primitives.bionic import bionic
from ..primitives.context_net import context_net
from ..primitives.heads import voting_net
from ..primitives.inline import autocorrect, hex_rgb, meter, tint, tokens
from ..primitives.machines import invariants, pet
from ..primitives.vm import calculator, task_counter
from ..primitives.worlds import automaton, maze

ALL = (
    "spoilers",
    "shortcuts",
    "sparkline",
    "hex",
    "redline",
    "codeshape",
    "neural_slop",
)
# The capability lab adds zero-advance registers, so it stays opt in.
LAB = (
    "rewrites",
    "calculator",
    "tasks",
    "autocorrect",
    "meter",
    "rgb",
    "tint",
    "tokens",
    "invariants",
    "pet",
    "bionic",
    "automaton",
    "maze",
)
# The showcase puts every capability in one font. Four of them restyle ordinary
# words, so each waits behind its own stylistic set.
SHOWCASE_SETS = ("codeshape", "tokens", "bionic", "jargon")
SHOWCASE = (
    "spoilers",
    "shortcuts",
    "sparkline",
    "hex",
    "codeshape",
    *LAB,
)
DEFAULT_TYPOS = (
    "teh = the",
    "adn = and",
    "wich = which",
    "thier = their",
    "recieve = receive",
    "definately = definitely",
    "seperate = separate",
    "becuase = because",
    "occured = occurred",
    "enviroment = environment",
    "goverment = government",
    "recomend = recommend",
    "tommorow = tomorrow",
    "alot = a lot",
)
DEFAULT_REWRITES = ("leverage = use !!", "circle back = reply !", "synergy = teamwork")
DEFAULT_WORDS = ("leverage", "circle back", "synergy")


def network(model, chips=False):
    """Lower any exported model. Versions 1 and 2 predate voting heads."""
    if model["version"] == 4:
        return context_net(model, chips)
    if model["version"] == 3:
        return voting_net(model, chips)
    return neural_fsm(model)


def recipe(
    key,
    words=DEFAULT_WORDS,
    style="redline",
    case="fold",
    pairs=DEFAULT_REWRITES,
    typos=DEFAULT_TYPOS,
):
    if key.startswith("neural:"):
        path = Path(key[7:])
        if not path.exists():
            path = Path("plugins") / (key[7:] + ".json")
        return network(json.loads(path.read_text()), chips=True)
    if key == "neural_slop":
        return neural_fsm(json.loads((ASSETS / "neural_slop.json").read_text()))
    if key == "redline":
        return word_rules(words, style, case)
    if key == "rewrites":
        return rewrites(pairs)
    if key == "autocorrect":
        return autocorrect(typos)
    return {
        "calculator": calculator,
        "tasks": task_counter,
        "meter": meter,
        "rgb": hex_rgb,
        "tint": tint,
        "tokens": tokens,
        "invariants": invariants,
        "pet": pet,
        "bionic": bionic,
        "automaton": automaton,
        "maze": maze,
        "hex": hex_swatches,
        "codeshape": codeshape,
        "spoilers": delimiter_span,
        "shortcuts": keycaps,
        "sparkline": sparkline,
    }[key]()
