"""Learn byte-pair pieces from the bundled word lists for the tokens recipe."""

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parents[1] / "geist_factory"
PIECES = 520


def corpus():
    lists = json.loads((ROOT / "web/demo.json").read_text())
    text = " ".join(
        t for d in lists for part in ("train", "unseen") for t in d[part].values()
    )
    scopes = json.loads((ROOT / "web/scopes.json").read_text())
    text += " ".join(scopes["groups"].values())
    text += " " + " ".join(json.loads((ROOT / "web/everyday.json").read_text()))
    return {tuple(w) for w in re.findall("[a-z]+", text.lower()) if len(w) > 1}


def learn(words):
    pieces = []
    while len(pieces) < PIECES:
        pairs = Counter(p for w in words for p in zip(w, w[1:]))
        (a, b), _ = max(pairs.items(), key=lambda item: (item[1], item[0]))
        pieces.append(a + b)
        joined = set()
        for w in words:
            out, i = [], 0
            while i < len(w):
                if w[i : i + 2] == (a, b):
                    out.append(a + b)
                    i += 2
                else:
                    out.append(w[i])
                    i += 1
            joined.add(tuple(out))
        words = joined
    return sorted(set(pieces))


if __name__ == "__main__":
    found = learn(corpus())
    (ROOT / "assets/tokens.json").write_text(json.dumps(found))
    print(len(found), "pieces", max(found, key=len))
