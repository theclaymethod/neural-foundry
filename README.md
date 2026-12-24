# Geist Foundry

Compile inline charts, color swatches, shortcut keys, spoiler covers and word styles into one OpenType font. The original string stays editable. The browser needs only the font and CSS.

**Train your own neural font. 100% offline in your browser.**

Try it at [claytonkim.com/geist-foundry](https://claytonkim.com/geist-foundry).

![The Geist Foundry specimen with all seven plugins live in one font](proof/geist_foundry_refined_hero.png)

## Get started

Use Python 3.11 or later from the project root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest
geist-foundry build
geist-foundry test
pytest -q
geist-foundry serve --port 8930
```

Open [the local workbench](http://127.0.0.1:8930/) to edit the specimen, set it from 16 to 64 px, switch plugins and palettes, and download a live build. Light and Dark studio modes change the page and the font's CPAL palette together. It binds only to loopback. Wait for **Offline Ready**. The Service Worker caches the static application, compiler and both Geist bases on the first visit. Training, custom font loading, compilation, shaping and downloads then work offline. The server has no upload or compilation endpoint. Clearing site storage removes the cached app. The bundled UI requires no JavaScript build step. To rebuild its interface controls, run `bun install --frozen-lockfile` followed by `bun build ui.js --outfile geist_factory/web/components.js --minify`.

## Names kept from Geist Factory

This project was called Geist Factory. The Python package is still `geist_factory`, the WebMCP tools are still `geist_factory_*`, and `geist-factory` still runs as an alias of the `geist-foundry` command. The page bridge answers to both `window.__geistFoundryWebMCP` and `window.__geistFactoryWebMCP`. Existing scripts and clients need no changes.

## Fit a model in the browser

![The WebGPU Training Studio after an offline fit of the code syntax dataset](proof/geist_foundry_refined_studio.png)

Open **WebGPU Training Studio** and pick an example dataset. Each keeps short everyday words such as `is`, `use` and `we` in its plain class and reserves an unseen list that never trains.

| Dataset | Classes | Unseen accuracy |
| --- | --- | --- |
| Corporate slop | jargon highlighted, human voice plain | 43/48 (89.6%) |
| Code syntax | keywords, constants, hedges, entities, plain | 55/64 (85.9%) |
| Prose as code | connectors, metrics, qualifiers, entities, plain | 52/64 (81.3%) |
| Legal redline | legalese redlined, everyday clauses plain | 81/96 (84.4%) |

Scores come from 120-epoch, 64-state Chrome WebGPU runs on Apple Metal. The word lists are in `examples/train_data/` for the CLI. Edit any list to fit your own words. An edited dataset holds out the last fifth of each class instead.

The GPU computes the forward pass, gradients and updates. The browser clusters the learned state space, refines the transitions against the training words, then passes the integer model to a browser worker running the same Python compiler and fontTools in Pyodide. WebAssembly encodes WOFF2. Models and custom fonts stay in the tab. Save your files before reloading. An explicit CPU fallback is available when the browser lacks WebGPU.

Link straight to a setup with a `preset` query. Dataset presets open the studio, fit on load and stay ready to edit and retrain.

| Link | Opens |
| --- | --- |
| `/?preset=mega` | the specimen with all seven plugins |
| `/?preset=codeshape` | the specimen with CodeShape alone |
| `/?preset=codeshape-neural` | the studio with CodeShape and the prose dataset |
| `/?preset=voice` | the studio with the corporate slop dataset |
| `/?preset=syntax` | the studio with the code syntax dataset |
| `/?preset=legal` | the studio with the legal redline dataset |

Use **CodeShape** to color logic words, metrics, quotes, identifiers and caveats directly in the font. Combine it with a learned model for individual word categories. Choose **Custom font** to compile onto a licensed base, including the JetBrains Mono example in `geist_factory/assets/`.

[Browser and WebMCP guide](skill/references/browser-training.md) · [Multiclass CLI](skill/references/recipes-and-cli.md#syntax-highlighters-and-custom-fonts)

A host model can start with `geist_factory_get_skill`. Its four ready-to-run templates cover a voice classifier, a six-class syntax highlighter, a CodeShape reader and a utility mega-font. Use the [training data guide](skill/references/training-data-generation.md) to replace the examples. Native WebMCP and the in-page bridge share the same five handlers.

## Host it anywhere

```sh
geist-foundry export --base-path /geist-foundry --out site
```

This writes `site/geist-foundry/`, a static copy for any web root. Leave out `--base-path` to serve it from the root. The Service Worker caches every file on the first visit. Serve HTTPS, redirect `/geist-foundry` to `/geist-foundry/` and map `/architecture` to `architecture.html`. Cloudflare static assets do both by default. Send `Service-Worker-Allowed: /geist-foundry` with `sw.js` so the address without its trailing slash also opens offline.

## Verify offline compilation

Install `python -m pip install -e '.[test]'` and use Chrome with hardware WebGPU. Run `pytest -q`. The Playwright check switches a fresh context offline, fits the four example datasets at the root and under a base path, exercises all four templates, verifies no requests during use, downloads both formats, loads a custom base and reloads from the Service Worker cache. It enables Chromium's WebMCP testing features and checks the registered tools against the page bridge where available. It compares HarfBuzz output and color tables against the Python build. Without Playwright the browser test skips. Set `GEIST_CHROME` for another installed Chromium channel. Set `GEIST_EXTRA_BASES` to additional local paths separated by the platform path separator.

## Make a family

```sh
geist-foundry build --mix hex shortcuts sparkline redline \
  --words "next steps" urgent --style highlight --base mono --name "Field Notes"
```

Serve the four files from `dist/` together. Load `field-notes.css` and put the class `field-notes` on a textarea or paragraph. The JSON manifest includes the base feature remapping, switches, palette roles, byte count and lookup count. Use `--base path/to/font.otf` for another licensed, unpainted Latin font. Variable fonts are frozen at default axes. CFF outlines are converted to quadratic curves.

## Teach a new word style

```sh
d=examples/train_data/human_vs_corposlop
geist-foundry train --positive "$d/positive.txt" --negative "$d/negative.txt" \
  --name slop-detector --style highlight --states 64 \
  --eval-positive "$d/unseen-positive.txt" --eval-negative "$d/unseen-negative.txt"
geist-foundry build --mix spoilers hex shortcuts sparkline redline neural:slop-detector
```

A small NumPy recurrent network learns character sequences. Vector quantization converts hidden activations into discrete states. The plugin stores transitions and classification bits, with no word list or runtime inference library. Training exports JSON only after comparing the quantized predictions to HarfBuzz shaping. The synthetic demo contrasts mostly long formal coinages with everyday words. Its held-out score measures that narrow task. It cannot determine authorship or detect AI writing.

## Scope and extension

The built-in widgets target printable ASCII within one shaping run. Spoilers do not protect secrets. Three-digit colors and the pinned brand color are exact. Other six-digit swatches use 12-bit color. Read [OpenType limits](skill/references/opentype-gotchas.md) before deployment.

See [the SDK contract and CLI](skill/references/recipes-and-cli.md) for custom plugins. Install the [Agent Skill](skill/SKILL.md) by copying the complete `skill/` directory to your agent's skills folder as `geist-foundry/`, keeping the references directory beside it. Keep the CLI available on PATH.

The [live architecture view](http://127.0.0.1:8930/architecture) pairs the seven plugin samples with CLI commands.

## Credits and licenses

Inspired by [smart-fonts](https://github.com/blakecyze/smart-fonts). Code is MIT licensed. [Geist](https://github.com/google/fonts/tree/main/ofl/geist) and [Geist Mono](https://github.com/google/fonts/tree/main/ofl/geistmono) are bundled from Google Fonts under the SIL Open Font License 1.1. Distribute the corresponding notices in `geist_factory/assets/` with derived fonts. The bundled UI SDK controls use Apache 2.0, reproduced in `geist_factory/web/ui-sdk-LICENSE.txt`.


[JetBrains Mono](https://github.com/google/fonts/tree/main/ofl/jetbrainsmono) is bundled with its OFL notice for custom-base verification. CodeShape is inspired by [codeshape](https://codeshape.vercel.app/). Browser shaping uses [harfbuzzjs](https://github.com/harfbuzz/harfbuzzjs) 1.6.4 with its bundled MIT license. To refresh the browser files after installing dependencies, copy `harfbuzz.js`, `harfbuzz.wasm` and `index.mjs` from `node_modules/harfbuzzjs/dist/` into `geist_factory/web/`. The two JSON examples ending in `-webgpu.json` were exported from 120-epoch Chrome WebGPU runs on Apple Metal with the original demos.


The browser bundles [Pyodide 0.29.3](https://github.com/pyodide/pyodide/tree/0.29.3), its Python standard library and [woff2-encoder](https://www.npmjs.com/package/woff2-encoder) 2.0.0. See the accompanying license files in `geist_factory/web/`. To refresh these assets run `sh scripts/vendor-browser.sh`. The local server packages installed fontTools sources and license alongside the Geist Foundry compiler at startup. Restart the server after editing the app, then refresh to activate the new cache.
