# Geist Factory

Compile inline charts, color swatches, shortcut keys, spoiler covers and word styles into one OpenType font. The original string stays editable. The browser needs only the font and CSS.

![Six plugins in a live textarea](proof/geist_factory_cli_and_gallery.png)

## Get started

Use Python 3.11 or later from the project root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest
geist-factory build
geist-factory test
pytest -q
geist-factory serve --port 8930
```

Open [the local workbench](http://127.0.0.1:8930/) to edit the text, switch palettes and download a live build. It binds only to loopback. The Python server compiles recipe settings locally. Playground text stays in the browser. The bundled UI requires no JavaScript build step. To rebuild its checkbox component, run `bun install --frozen-lockfile` followed by `bun build ui.js --outfile geist_factory/web/components.js --minify`.

## Make a family

```sh
geist-factory build --mix hex shortcuts sparkline redline \
  --words "next steps" urgent --style highlight --base mono --name "Field Notes"
```

Serve the four files from `dist/` together. Load `field-notes.css` and put the class `field-notes` on a textarea or paragraph. The JSON manifest includes the base feature remapping, switches, palette roles, byte count and lookup count. Use `--base path/to/font.otf` for another licensed, unpainted Latin font. Variable fonts are frozen at default axes. CFF outlines are converted to quadratic curves.

## Teach a new word style

```sh
d=examples/train_data/human_vs_corposlop
geist-factory train --positive "$d/positive.txt" --negative "$d/negative.txt" \
  --name slop-detector --style highlight --states 64 \
  --eval-positive "$d/unseen-positive.txt" --eval-negative "$d/unseen-negative.txt"
geist-factory build --mix spoilers hex shortcuts sparkline redline neural:slop-detector
```

A small NumPy recurrent network learns character sequences. Vector quantization converts hidden activations into discrete states. The plugin stores transitions and classification bits, with no word list or runtime inference library. Training exports JSON only after comparing the quantized predictions to HarfBuzz shaping. The synthetic demo contrasts mostly long formal coinages with everyday words. Its held-out score measures that narrow task. It cannot determine authorship or detect AI writing.

## Scope and extension

The built-in widgets target printable ASCII within one shaping run. Spoilers do not protect secrets. Three-digit colors and the pinned brand color are exact. Other six-digit swatches use 12-bit color. Read [OpenType limits](skill/references/opentype-gotchas.md) before deployment.

See [the SDK contract and CLI](skill/references/recipes-and-cli.md) for custom plugins. Install the [Agent Skill](skill/SKILL.md) by copying the complete `skill/` directory to your agent's skills folder as `geist-factory/`, keeping both references beside it. Keep the CLI available on PATH.

![Plugin sizes, commands and skill files](proof/geist_factory_architecture.png)

## Credits and licenses

Inspired by [smart-fonts](https://github.com/blakecyze/smart-fonts). Code is MIT licensed. [Geist](https://github.com/google/fonts/tree/main/ofl/geist) and [Geist Mono](https://github.com/google/fonts/tree/main/ofl/geistmono) are bundled from Google Fonts under the SIL Open Font License 1.1. Distribute the corresponding notices in `geist_factory/assets/` with derived fonts. The bundled UI SDK checkbox uses Apache 2.0, reproduced in `geist_factory/web/ui-sdk-LICENSE.txt`.
