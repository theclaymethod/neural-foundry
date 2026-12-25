# Neural Foundry

Build one OpenType font that calculates, corrects, remembers a sentence and runs small neural networks inside an ordinary textarea. The page that shows it needs the font and some CSS, and no JavaScript. The text underneath stays editable and copies as typed.

**Train your own neural font. 100% offline in your browser.**

![The Neural Foundry showcase, drawn by one font with JavaScript off](proof/neural_foundry_showcase.png)

## Get started

Use Python 3.11 or later from the project root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest
geist-foundry serve --port 8930
```

Open [the foundry](http://127.0.0.1:8930/) and wait for **Works offline**. The Service Worker caches the app, compiler and both Geist bases on the first visit. The server binds to loopback and has no upload or compile endpoint.

- **Showcase** is a wall of live specimens drawn by one WOFF2. Click any line and type.
- **Studio** is a specimen with a switch for every capability. Turn one on to type its sample, then download the WOFF2. Words, rewrites, palettes, CSS and TTF sit under Advanced.
- **Train** teaches the font your own words. Edit the classes, choose Fast, Standard or Deep, and press Train. The held-back words change color as the networks learn.

## Names kept from Geist Factory

This project was called Geist Factory, then Geist Foundry. The Python package is still `geist_factory`, the WebMCP tools are still `geist_factory_*`, and the `geist-foundry` and `geist-factory` commands both run. The page bridge answers to `window.__geistFoundryWebMCP` and `window.__geistFactoryWebMCP`.

## What one font can do

Every program works in any textarea or contenteditable that uses the font.

| Key | Type this | The font shows |
| --- | --- | --- |
| `calculator` | `12*14=`, `7+5=`, `26mi=`, `20C=`, `7kg=` | the result on a chip above |
| `tasks` | `[x] train [ ] ship [=]` | a running count at `[=]` |
| `rewrites` | a listed phrase | a wavy mark and a suggestion below |
| `autocorrect` | `teh` | the word drawn as `the` |
| `meter`, `rgb`, `tint` | `72%`, `#ecd17a=`, `red roses` | a meter, RGB values, tinted words |
| `invariants` | `inv n<3 \| n=0 -> inc -> inc ?` | OK, or the step that breaks the rule |
| `pet` | `pet: feed play nap` | a sprite with a mood and hearts |
| `automaton` | `rule90: 0001000` | 32 generations of any of the 256 elementary rules |
| `maze` | `maze: wwdd` | a board with a key, gems, a ghost and an exit |
| `tokens`, `bionic` | any words | subword blocks, bold word openings |
| `spoilers`, `shortcuts`, `sparkline`, `hex`, `redline`, `codeshape`, `neural_slop` | see [recipes](skill/references/recipes-and-cli.md) | covers, keycaps, charts, swatches, marks and colors |

Two trained networks add word classes and sentence memory. The sentence network carries “not” over any number of words and forgets it at `. , ; : ! ?`.

```sh
geist-foundry build --mix calculator tasks rewrites autocorrect \
  --rewrites "leverage = use !!" --corrections "teh = the" --name "Field Notes"
```

The shipped `showcase.woff2` holds all of it. Run `python -m geist_factory.showcase` to rebuild it after changing a font program.

### How it works

Registers are zero-width marks that follow a character. Lookups see only the marks they need through GDEF mark filtering sets, so state crosses words and spaces without moving a letter. Visible chips, digits and boards are marks too, placed in two dimensions with GPOS mark and mark-to-mark anchors.

## Training

| Time | What runs on WebGPU |
| --- | --- |
| Fast, about 2 s | 4 teachers, then one student |
| Standard, about 12 s | 16 teachers, then one longer student |
| Deep, about 35 s | 32 teachers, then the longest student on the largest batches |

Every network is a group of small binary state machines that read a word forwards and backwards and vote. They train with straight-through gradients, AdamW, cosine annealing and extra weight on misread words. The teachers label thousands of invented words, made by splicing, inflecting and misspelling your list. The student learns from those labels, and only its integer tables enter the font. Times are for an M-series Mac with an idle GPU. After each run the page shows how long yours took.

Accuracy on words that never train, averaged over three seeds:

| Dataset | Earlier trainer | Fast | Standard | Deep |
| --- | --- | --- | --- | --- |
| Corporate slop | 86.5% | 95.8% | 97.2% | 97.2% |
| Code syntax | 80.7% | 92.7% | 94.8% | 96.9% |
| Prose as code | 80.5% | 89.6% | 92.7% | 90.6% |
| Legal redline | 79.9% | 87.2% | 93.4% | 93.8% |
| All 272 words | 81.4% | 90.6% | 94.2% | 94.4% |

The earlier column averages eight seeds. Results move by two or three words from seed to seed, so Deep and Standard are level on average. Both sit near what the whole group of teachers scores, and more time does not add words the list never hinted at. The held-out words were visible while the settings were chosen, so expect somewhat less on a list of your own.

An edited word list holds out the last fifth of each class. Sentence memory trains several networks and keeps the best on its training phrases. The word lists are in `examples/train_data/`.

Link straight to a setup with `preset`: `mega`, `codeshape`, `vm`, `bionic` and `tokens` open the Studio. `voice`, `syntax`, `legal` and `codeshape-neural` open Train and start a run.

A host model can start with `geist_factory_get_skill`. Native WebMCP and the page bridge share six tools. See the [browser and WebMCP guide](skill/references/browser-training.md).

## Host it anywhere

```sh
geist-foundry export --base-path /geist-foundry --out site
```

This writes `site/geist-foundry/`, a static copy for any web root. Leave out `--base-path` to serve it from the root. The Service Worker caches every file on the first visit. Serve HTTPS, redirect `/geist-foundry` to `/geist-foundry/` and map `/architecture` to `architecture.html`. Cloudflare static assets do both by default. Send `Service-Worker-Allowed: /geist-foundry` with `sw.js` so the address without its trailing slash also opens offline.

## Limits to know

- Chromium stops shaping a run after a work limit of about 4,096 operations per character. The programs are packed to stay under it, and `tests/pixels.py` compares Chromium to HarfBuzz pixel by pixel. Test your own mix the same way before you ship it.
- Keep `letter-spacing: 0` and `"liga" 0`. Letter spacing breaks shaping and pulls the marks apart.
- Give text with chips a line height near 2.3.
- State lasts for one shaping run. Chromium starts a new run at a soft wrap, so use `white-space: pre` where memory matters.
- Set `unicode-bidi: plaintext` on editable fields. Without it Chromium can keep an old verdict while you type.
- Repainted letters on Geist Sans lose their kerning pairs.
- In WebKit, clicking the left half of a character that carries marks puts the caret after it.
- The word network judges spelling, not meaning, and can flag an unfamiliar ordinary word. It cannot tell who wrote a text.
- Token blocks use 520 pieces trained for this font. They do not match the tokenizer of any language model.
- Spoilers hide text visually. They do not protect secrets.

### Wrapped rows in Safari

[Shellvetica](https://eieio.games/shellvetica/) keeps memory across rows by laying one unwrapped line out in `writing-mode: vertical-lr` and turning its glyphs back with a stylistic set. The exported CSS includes a tested version for Geist Mono. Wrap the field in the generated class.

```html
<div class="geist-mega-rows"><textarea class="geist-mega">…</textarea></div>
```

`tests/verify_vm.py` checks the memory, the caret and typing in WebKit. It is a WebKit technique, so use an unwrapped line elsewhere.

## Verify

```sh
python -m pip install -e '.[test]'
geist-foundry test
pytest -q
```

The browser tests cut the network, train every dataset, compile, download both formats and fail on any request or console error. They compare browser fonts to the Python build, check the wall with JavaScript disabled, and compare Chromium to HarfBuzz on the CPU and GPU rasterizers. Set `GEIST_CHROME` for another Chromium channel, `GEIST_WEBKIT` for a WebKit binary and `GEIST_EXTRA_BASES` for more base fonts.

Extending the font: read [the SDK contract](skill/references/recipes-and-cli.md) and the [OpenType limits](skill/references/opentype-gotchas.md). Install the [Agent Skill](skill/SKILL.md) by copying `skill/` to your agent's skills folder as `geist-foundry/`.

## Credits and licenses

Inspired by [smart-fonts](https://github.com/blakecyze/smart-fonts), [Shellvetica](https://eieio.games/shellvetica/), [Fontemon](https://www.coderelay.io/fontemon.html) and [Moonotype](https://moonotype.jross.dev/). Code is MIT licensed. [Geist](https://github.com/google/fonts/tree/main/ofl/geist) and [Geist Mono](https://github.com/google/fonts/tree/main/ofl/geistmono) are bundled from Google Fonts under the SIL Open Font License 1.1. Distribute the corresponding notices in `geist_factory/assets/` with derived fonts. The bundled UI SDK controls use Apache 2.0, reproduced in `geist_factory/web/ui-sdk-LICENSE.txt`.


[JetBrains Mono](https://github.com/google/fonts/tree/main/ofl/jetbrainsmono) is bundled with its OFL notice for custom-base verification. CodeShape is inspired by [codeshape](https://codeshape.vercel.app/). Browser shaping uses [harfbuzzjs](https://github.com/harfbuzz/harfbuzzjs) 1.6.4 with its bundled MIT license. To refresh the browser files after installing dependencies, copy `harfbuzz.js`, `harfbuzz.wasm` and `index.mjs` from `node_modules/harfbuzzjs/dist/` into `geist_factory/web/`. The JSON models ending in `-webgpu.json` were exported from Chrome WebGPU runs on Apple Metal.


The browser bundles [Pyodide 0.29.3](https://github.com/pyodide/pyodide/tree/0.29.3), its Python standard library and [woff2-encoder](https://www.npmjs.com/package/woff2-encoder) 2.0.0. See the accompanying license files in `geist_factory/web/`. To refresh these assets run `sh scripts/vendor-browser.sh`. The local server packages installed fontTools sources and license alongside the Geist Foundry compiler at startup. Restart the server after editing the app, then refresh to activate the new cache.
