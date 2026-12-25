"""Compile web/showcase.woff2, the one font behind the Showcase wall.

Run python -m geist_factory.showcase after any change to a font program.
"""

import json
import shutil
import tempfile
from pathlib import Path

from .compiler import ASSETS, build
from .recipes import SHOWCASE, SHOWCASE_SETS, network, recipe

WEB = ASSETS.parent / "web"


def compile_showcase(out):
    models = [
        network(
            {**json.loads((ASSETS / f"{model}-webgpu.json").read_text()), "name": name},
            chips=True,
        )
        for name, model in (("scope", "scope"), ("jargon", "corporate"))
    ]
    return build(
        [*map(recipe, SHOWCASE), *models],
        name="Neural Foundry Showcase",
        out=out,
        optional=SHOWCASE_SETS,
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as out:
        made = compile_showcase(out)
        shutil.copy(Path(out) / f"{made['slug']}.woff2", WEB / "showcase.woff2")
    print(made["woff2"], "bytes", made["lookups"], "lookups", made["sets"])
