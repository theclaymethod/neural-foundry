# Neural Foundry

**A font that computes.** Neural Foundry compiles calculators, checkers, games and small trained neural networks into one ordinary OpenType font. A page needs the font file and a few lines of CSS. It needs no JavaScript. The text underneath stays plain, editable and copies exactly as typed.

**[Open the live demo](https://claytonkim.com/neural-foundry/)** and type into any specimen. Everything runs in your browser, and it keeps working with the network off.

![One font draws every specimen on this wall, with JavaScript off](proof/neural_foundry_showcase.png)

- **One file.** The showcase font is a single 230 KB WOFF2 holding 22 capabilities, 2,547 substitution lookups and 35 positioning lookups.
- **No runtime.** The shaping engine already inside every browser and editor runs the programs. Nothing executes on the page.
- **Trained on your GPU.** WebGPU fits sixteen networks on your word list and distills them into one that fits in the font, in about 12 seconds.
- **Offline.** Training, compiling, shaping and export run locally. The test suite fails on a single network request.
- **Built for agents.** Six WebMCP tools let a model train, compile and verify a font in the same tab.

## Quickstart

Python 3.11 or later.

```sh
git clone https://github.com/theclaymethod/neural-foundry
cd neural-foundry
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e .
neural-foundry serve --port 8930
```

Open [127.0.0.1:8930](http://127.0.0.1:8930/) and wait for **Works offline**. The server binds to loopback, serves static files only and has no upload or compile endpoint.

| Tab | What it is for |
| --- | --- |
| **Showcase** | A wall of live specimens drawn by one WOFF2. Click any line and type. |
| **Studio** | A switch for every capability. Turn one on, type its sample, download the font. |
| **Train** | Teach the font your own words. Edit the lists, pick a depth, press Train. |

## Showcase: 22 capabilities in one font

Each row works in any `textarea` or `contenteditable` that uses the font. The key is the name you pass to `--mix`.

| # | Key | Type this | The font draws |
| ---: | --- | --- | --- |
| 1 | `spoilers` | `\|\|launch date\|\|` | a cover over the hidden text |
| 2 | `shortcuts` | `[Cmd]+[K]` | keycaps |
| 3 | `sparkline` | `[2,5,8,4,9]` | a bar chart, or a line chart with `ss01` |
| 4 | `hex` | `#FF4F00` | a color swatch in place of the hash |
| 5 | `redline` | `circle back` | a mark on each phrase you list |
| 6 | `codeshape` | `If API usage is 95%` | syntax colors for prose |
| 7 | `neural_slop` | `hyperalignment` | a highlight on corporate jargon, judged by a network |
| 8 | `calculator` | `12*14=`, `26mi=`, `20C=` | the result on a chip above |
| 9 | `tasks` | `[x] train [ ] ship [=]` | a running count at `[=]` |
| 10 | `rewrites` | a listed phrase | a wavy mark and a suggestion below |
| 11 | `autocorrect` | `teh` | the word drawn as `the` |
| 12 | `meter` | `72%` | a filled meter |
| 13 | `rgb` | `#ecd17a=` | the red, green and blue values |
| 14 | `tint` | `red roses` | the color word in its own color |
| 15 | `invariants` | `inv n<3 \| n=0 -> inc -> inc ?` | OK, or the step that breaks the rule |
| 16 | `pet` | `pet: feed play nap` | a pixel sprite with a mood and hearts |
| 17 | `tokens` | any words | subword blocks |
| 18 | `automaton` | `rule90: 0001000` | 32 generations of any of the 256 elementary rules |
| 19 | `maze` | `maze: wwdd` | a board with a key, gems, a ghost and an exit |
| 20 | `bionic` | any words | bold word openings |
| 21 | word network | words from your own lists | each word in the color of its class |
| 22 | sentence memory | `not for us fast` | a verdict that carries "not" across words |

Rows 21 and 22 are the networks you train. Sentence memory keeps "not" over any number of words and forgets it at `. , ; : ! ?`.

### How a font computes

Registers are zero-width marks that follow a character. Each lookup sees only the marks it needs through GDEF mark filtering sets, so state crosses words and spaces without moving a letter. Chips, digits and boards are marks too, placed in two dimensions with GPOS mark and mark-to-mark anchors. The [architecture page](https://claytonkim.com/neural-foundry/architecture) walks through it.

## WebGPU distillation

A network small enough for a font cannot learn much from 30 words. So the trainer spends GPU time on an ensemble and ships only what the ensemble taught.

1. **Teach.** Standard depth trains 16 teacher networks from different seeds. Each has 32 voting heads and reads a word forwards and backwards.
2. **Invent.** The trainer splices, inflects and misspells your list into 6,000 new words. The 16 teachers vote on every one.
3. **Distill.** One student learns from those votes and from your own labels. Words it still misreads gain weight.
4. **Compile.** Only the student's integer tables enter the font, as a state machine in GSUB.

| Depth | Time | Teachers | Invented words |
| --- | --- | ---: | ---: |
| Fast | about 2 s | 4 | 2,000 |
| Standard | about 12 s | 16 | 6,000 |
| Deep | about 35 s | 32 | 12,000 |

The forward scan, backpropagation and AdamW steps run in WGSL with straight-through gradients and cosine annealing. Times are for an M-series Mac with an idle GPU. After each run the page shows how long yours took.

Accuracy on words that never train, averaged over three seeds:

| Dataset | Earlier trainer | Fast | Standard | Deep |
| --- | --- | --- | --- | --- |
| Corporate slop | 86.5% | 95.8% | 97.2% | 97.2% |
| Code syntax | 80.7% | 92.7% | 94.8% | 96.9% |
| Prose as code | 80.5% | 89.6% | 92.7% | 90.6% |
| Legal redline | 79.9% | 87.2% | 93.4% | 93.8% |
| All 272 words | 81.4% | 90.6% | 94.2% | 94.4% |

The earlier column averages eight seeds. Results move by two or three words from seed to seed, so Deep and Standard are level on average. The held-out words were visible while the settings were chosen, so expect somewhat less on a list of your own. An edited list holds out the last fifth of each class. The word lists are in `examples/train_data/`.

## Telemetry and export

A bar beside the download reads out the font you just built.

![The telemetry bar beside the WOFF2 download in the Studio](proof/neural_foundry_telemetry.png)

| Reading | Meaning |
| --- | --- |
| **WOFF2** | The exact size of the compiled file in bytes. |
| **Lookups** | How many GSUB and GPOS lookups the font holds. |
| **HarfRust ops budget** | An estimate of how much of Chromium's shaping work limit your heaviest line spends. It updates as you type. |
| **Copy @font-face CSS** | The `@font-face` rule, the palettes and the class to put on your text. |
| **Copy preset link** | A `?preset=` link that reopens this mix, base, text and size. |

The copied CSS carries the two properties the programs depend on:

```css
@font-face { font-family: "Geist Mega"; src: url("geist-mega.woff2") format("woff2"), url("geist-mega.ttf") format("truetype"); }
.geist-mega { font-family: "Geist Mega"; letter-spacing: 0; unicode-bidi: plaintext; font-feature-settings: "calt" 1, "liga" 0; }
```

**About the ops budget.** Chromium shapes with HarfRust, which stops a run that does too much work and silently drops the lookups it had left. HarfRust 0.16.0 allows 4,096 operations per character and never fewer than 65,536 per run. HarfBuzz has no such charge, so a font can pass there and still break on screen. The bar prices every pass HarfBuzz reports the way HarfRust would. It assumes a matching pass skips each glyph hidden from it once, so treat the figure as an estimate. Stress lines on the showcase font that Chromium 159 and 161 paint correctly all read under 100%, the heaviest at 87%. None of them overflows, so the top of the scale is untested. Later HarfRust releases raise the limit, which only adds headroom. Confirm a heavy mix with `tests/pixels.py` before you ship it.

**Preset links.** `mega`, `codeshape`, `vm`, `bionic` and `tokens` open the Studio. `voice`, `syntax`, `legal` and `codeshape-neural` open Train and start a run. A copied link holds your own setup as base64url JSON in the same parameter. It carries the mix, base font, text, size and Advanced settings. A trained word list reopens from its curated dataset by training again, and a custom base font stays on the machine that loaded it.

## CLI

```sh
neural-foundry build --mix calculator tasks rewrites autocorrect \
  --rewrites "leverage = use !!" --corrections "teh = the" --name "Field Notes"
```

This writes `dist/field-notes.woff2`, a TTF, the CSS and a JSON manifest. Train a classifier and mix it in:

```sh
d=examples/train_data/human_vs_corposlop
neural-foundry train --positive "$d/positive.txt" --negative "$d/negative.txt" \
  --eval-positive "$d/unseen-positive.txt" --eval-negative "$d/unseen-negative.txt" \
  --name slop-detector
neural-foundry build --mix spoilers hex shortcuts neural:slop-detector --base mono
```

| Command | Does |
| --- | --- |
| `neural-foundry build` | Compile a mix into WOFF2, TTF, CSS and a manifest. |
| `neural-foundry train` | Fit a word classifier with NumPy and check it against HarfBuzz. |
| `neural-foundry serve` | Serve the app on loopback. |
| `neural-foundry export` | Write a static copy for any host. |
| `neural-foundry test` | Run the compiler checks. |

Write your own font program with the [SDK contract](skill/references/recipes-and-cli.md). Read the [OpenType limits](skill/references/opentype-gotchas.md) first.

## Agents and WebMCP

The page registers six tools with Chrome's native WebMCP and mirrors them on a page bridge. An agent starts with `geist_factory_get_skill`, which returns copy-ready arguments for every step.

```js
const mcp = window.__geistFactoryWebMCP
const { templates } = await mcp.callTool('geist_factory_get_skill', { recipe: 'voice' })
const { train, compile, test } = templates.voice
await mcp.callTool('geist_factory_train_webgpu', { ...train, compact: true })
const font = await mcp.callTool('geist_factory_compile_megafont', compile)
const proof = await mcp.callTool('geist_factory_test_text', test)
console.log(font.woff2Bytes, font.lookups, proof.verified, proof.cursorPreserved)
```

| Tool | Does |
| --- | --- |
| `geist_factory_get_skill` | Returns training data and arguments for the voice, syntax, prose, utility and vm recipes. |
| `geist_factory_list_plugins` | Reports recipes, the active mix, trained models, hardware and offline readiness. |
| `geist_factory_train_webgpu` | Fits binary words or syntax classes on the GPU. |
| `geist_factory_train_context` | Fits sentence memory from labeled phrases. |
| `geist_factory_compile_megafont` | Builds and applies a font, with an optional model. |
| `geist_factory_test_text` | Shapes text with HarfBuzz and compares predicted classes to rendered ones. |

With native WebMCP, fetch the tools from `document.modelContext.getTools()` and pass the tool object, not its name, to `executeTool`. The [browser and WebMCP guide](skill/references/browser-training.md) has the contracts. To give an agent the whole workflow, copy `skill/` into its skills folder as `geist-foundry/`. It is an [Agent Skill](skill/SKILL.md).

## Host it anywhere

```sh
neural-foundry export --base-path /neural-foundry --out site
```

This writes `site/neural-foundry/`, a static copy for any web root. Leave out `--base-path` to serve it from the root. The Service Worker caches every file on the first visit. Serve HTTPS, redirect `/neural-foundry` to `/neural-foundry/` and map `/architecture` to `architecture.html`. Cloudflare static assets do both by default. Send `Service-Worker-Allowed: /neural-foundry` with `sw.js` so the address without its trailing slash also opens offline.

## Limits to know

- Keep `letter-spacing: 0` and `"liga" 0`. Letter spacing breaks shaping and pulls the marks apart.
- Set `unicode-bidi: plaintext` on editable fields. Without it Chromium can keep an old verdict while you type.
- Give text with chips a line height near 2.3.
- State lasts for one shaping run. Chromium starts a new run at a soft wrap, so use `white-space: pre` where memory matters.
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
neural-foundry test
pytest -q
```

The browser tests cut the network, train every dataset, compile, download both formats and fail on any request or console error. They compare browser fonts to the Python build, check the wall with JavaScript disabled, and compare Chromium to HarfBuzz on the CPU and GPU rasterizers. Set `GEIST_CHROME` for another Chromium channel, `GEIST_WEBKIT` for a WebKit binary and `GEIST_EXTRA_BASES` for more base fonts.

Run `python -m geist_factory.showcase` to rebuild `showcase.woff2` after changing a font program. Run `sh scripts/vendor-browser.sh` to refresh the bundled Pyodide and WOFF2 encoder. Restart the server after editing the app, then refresh to activate the new cache.

## Names

This project was called Geist Factory, then Geist Foundry. The Python package is still `geist_factory` and the WebMCP tools are still `geist_factory_*`. The `neural-foundry`, `geist-foundry` and `geist-factory` commands all run. The page bridge answers to `window.__geistFoundryWebMCP` and `window.__geistFactoryWebMCP`.

## Credits and licenses

Inspired by [smart-fonts](https://github.com/blakecyze/smart-fonts), [Shellvetica](https://eieio.games/shellvetica/), [Fontemon](https://www.coderelay.io/fontemon.html), [Moonotype](https://moonotype.jross.dev/) and [codeshape](https://codeshape.vercel.app/).

Code is MIT licensed. Bundled work keeps its own license:

| Bundled | License | Notice |
| --- | --- | --- |
| [Geist](https://github.com/google/fonts/tree/main/ofl/geist), [Geist Mono](https://github.com/google/fonts/tree/main/ofl/geistmono), [JetBrains Mono](https://github.com/google/fonts/tree/main/ofl/jetbrainsmono) | SIL Open Font License 1.1 | `geist_factory/assets/` |
| [harfbuzzjs](https://github.com/harfbuzz/harfbuzzjs) 1.6.4 | MIT | `geist_factory/web/harfbuzz-LICENSE.txt` |
| [Pyodide](https://github.com/pyodide/pyodide/tree/0.29.3) 0.29.3 and the Python standard library | MPL 2.0 and PSF | `geist_factory/web/pyodide-LICENSE.txt`, `python-LICENSE.txt` |
| [woff2-encoder](https://www.npmjs.com/package/woff2-encoder) 2.0.0 | MIT | `geist_factory/web/woff2-LICENSE.txt`, `google-woff2-LICENSE.txt` |
| UI SDK controls | Apache 2.0 | `geist_factory/web/ui-sdk-LICENSE.txt` |

Distribute the OFL notices in `geist_factory/assets/` with any font you derive. The local server also packages the installed fontTools sources and license with the compiler at startup. The JSON models ending in `-webgpu.json` were exported from Chrome WebGPU runs on Apple Metal.
