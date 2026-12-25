---
name: geist-foundry
description: Design, train, mix and verify smart OpenType fonts offline in Chromium through WebMCP or with the Geist Foundry CLI. Generate synthetic training data for voice filters, learned syntax colors, CodeShape prose readers and utility mega-fonts.
---

# Neural Foundry

Open [the workbench](http://127.0.0.1:8930/) in Chromium with hardware WebGPU. If needed, start it from the installed project with `geist-foundry serve --port 8930`. Wait for **Works offline** and an enabled **Download WOFF2**. After initial caching the page can train, compile, shape and export without a connection. Keep the same tab open. An external model host may need its own connection.

## Create a font via WebMCP

Pick one recipe per run. To create several, run each in turn and save its downloads before starting the next.

| Recipe | What to generate | What to compile |
| --- | --- | --- |
| `voice` | Equally many formal coinages and everyday words, with varied stems and endings | Binary highlighter on Sans |
| `syntax` | At least 20 unique words each for plain, keyword, constant, string, comment and entity | Learned highlighter on Mono |
| `prose` | Plain words, decisions, hedges and named objects | CodeShape plus a learned reader on Sans |
| `utility` | A binary voice model plus explicit words for redline | Six rule plugins plus the model in one font |
| `vm` | Phrases labeled by their last word, or the built-in negation set | Sentence memory plus five font programs |

1. Call `geist_factory_get_skill` with `{"recipe":"voice"}` or another recipe above. Read `templates[recipe]`. Call `geist_factory_list_plugins` with `{}` and check `offlineReady` and `webgpu`.
2. Start with the returned `train` object. For a custom prompt use [training data generation](references/training-data-generation.md) to replace **only the example strings**. Use balanced space-separated ASCII words, globally unique after lowercasing. Reserve the final fifth of each group for new examples. Keep all keys and the model name synchronized.
3. Call `geist_factory_train_webgpu` with the contents of `train` and `"compact":true`. For the `vm` recipe call `geist_factory_train_context` and reuse `contextName`. `depth` is `fast` (about 2 s), `standard` (12 s, the default) or `deep` (35 s). Await it. Check `backend`, loss and held-out accuracy. Reuse the returned `pluginName` directly.
4. Call `geist_factory_compile_megafont` with the contents of `compile`, including `pluginName`. Await it. Call `geist_factory_test_text` with the contents of `test`. Check both `verified` and `cursorPreserved`. Inspect individual predictions for meaning. Earlier plugins can claim a word first.
5. In Studio download the WOFF2 and copy its `@font-face` CSS from the button beside it. The TTF is under Advanced there, and the model JSON is under Advanced in Train. Save each font under a separate folder with its original filenames and license notices. Report bytes, held-out counts and shaping results separately. Spoiler covers are visual only.

Chrome's native registry takes the `Tool` object returned by `getTools()`, followed by the arguments. Passing a name string fails.

```js
const ctx = document.modelContext
const tool = (await ctx.getTools()).find(t => t.name === 'geist_factory_get_skill')
const raw = await ctx.executeTool(tool, { recipe: 'voice' })
const result = typeof raw === 'string' ? JSON.parse(raw) : raw
if (result.error) throw Error(result.error)
```

The live specimen editor is `textarea#editor`. Read, type into or screenshot that element to check the compiled font. `geist_factory_test_text` writes to it.

If native tools are unavailable, evaluate this **single expression in the page**. Change the final argument to `syntax`, `prose`, `utility` or `vm`. The browser bridge runs the identical handlers.

```js
(async recipe => {
  const call = (key, args = {}) =>
    window.__geistFactoryWebMCP.callTool('geist_factory_' + key, args)
  const { templates } = await call('get_skill', { recipe })
  const { train, compile, test } = templates[recipe]
  const info = await call('list_plugins')
  if (!info.offlineReady || !info.webgpu) throw Error('Check cache and hardware WebGPU')
  const trainer = recipe === 'vm' ? 'train_context' : 'train_webgpu'
  const fit = await call(trainer, { ...train, compact: true })
  const font = await call('compile_megafont', compile)
  const check = await call('test_text', test)
  return { fit, woff2: font.woff2Bytes, ttf: font.ttfBytes, ms: font.compileMs,
    downloads: font.downloadUrls, verified: check.verified, cursor: check.cursorPreserved,
    readings: check.words.map(w => [w.word, w.predicted, w.rendered]) }
})('voice')
```

See [browser troubleshooting and tool contracts](references/browser-training.md) for custom bases, validation and offline replay. Repeated builds revoke earlier download URLs. A refresh loses in-memory models.

## Use the CLI or SDK

From a Python 3.11+ virtual environment in the project, run `python -m pip install -e .`. Consult [recipes and CLI](references/recipes-and-cli.md) to train from labeled files or author a SmartFontPlugin. Choose Sans for prose, Mono for code or a licensed base with printable ASCII. For an exact marker and widgets, try this build.

```sh
geist-foundry build --base sans --name "Launch Notes" \
  --mix spoilers shortcuts hex sparkline redline codeshape neural_slop \
  --words "follow up" leverage
geist-foundry test
```

Read the manifest for the assigned sets and color roles. Shape custom exports with `geist_factory.shaping.Shaper`. Check mixed samples, false positives, malformed inputs and file size. Load the exported CSS in Chromium on an editable textarea, then verify typing, selection, palette changes, wrapping and the console. Deliver the files, manifest, applicable notices and reproducible command. See [OpenType limits](references/opentype-gotchas.md).
