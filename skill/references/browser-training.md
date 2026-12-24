# WebGPU and WebMCP

Run `geist-factory serve --port 8930`. Open http://127.0.0.1:8930/ in Chromium. Under Train in Browser, select Voice classifier or Syntax highlighter, load the demo or edit the examples, set 32 or 64 states and 1 to 500 epochs, then fit and mix. The loss chart tracks cross-entropy before quantization. The validation score uses the exported integer model. The custom font picker sends a selected TTF, OTF or WOFF2 of up to 8 MiB to the loopback compiler. Only choose a font you can modify.

A hardware WebGPU adapter runs the recurrent forward scan, backpropagation and gradient descent in WGSL. The page accepts descent steps with backtracking, then quantizes the hidden vectors in JavaScript. If the browser lacks navigator.gpu, the UI explicitly reports CPU fallback. With the API exposed, missing hardware or a device failure raises an error. Do not report a CPU run as GPU proof.

Raw training examples and playground text stay in browser memory. Fitting makes no network requests. Compilation separately sends the integer model, chosen recipes, explicit word rules and any selected custom base to loopback. Do not paste private training examples into an agent chat or remote tool. The inspector records tool names, timings and result summaries only.

## Agent calls

Native WebMCP registers four typed tools using navigator.modelContext when available. The page also exposes the same handlers through `window.__geistFactoryWebMCP`. Open WebMCP Inspector to review schemas and recent calls. A native handler returns MCP text content containing JSON. The bridge returns the JSON object directly.

```js
const bridge = window.__geistFactoryWebMCP
const call = (key, args = {}) => bridge.callTool('geist_factory_' + key, args)
const info = await call('list_plugins')
const demo = await (await fetch('/demo.json')).json()
const result = await call('train_webgpu', {
  name: 'syntax', classes: demo.syntax, states: 64, epochs: 120
})
if (result.backend !== 'webgpu') throw Error('Hardware WebGPU required')
const font = await call('compile_megafont', {
  mix: ['codeshape', 'shortcuts', 'sparkline', 'hex', 'spoilers', 'redline'],
  baseFont: info.customFont ? 'custom' : 'mono',
  plugin: result.plugin
})
const check = await call('test_text', {
  text: 'If the API is "ready", return false. Inspect the queryparser.',
  palette: 'light', ss01: false
})
console.log(font.woff2Bytes, check.words, check.cursorPreserved)
```

- `geist_factory_list_plugins` reports available and active recipes, base choices, selected custom filename, palette, class roles and hardware. For `baseFont: "custom"`, select the file in the browser first. The server accepts no arbitrary paths.
- `geist_factory_train_webgpu` accepts either `classes` or `positiveText` and `negativeText` plus optional binary `style`. Supply a unique `name`. For the binary demo use `demo.human_vs_corposlop.positive` and `.negative`. The inspector never stores the input values. Compare initial and final loss, adapter, backend, trainMs, validationCount and unseenAccuracy.
- `geist_factory_compile_megafont` builds and installs the font before returning size, lookups, CSS and temporary download URLs. Pass the fitted plugin explicitly. It replaces the bundled neural classifier. An explicit mix without a plugin clears the custom model. Download the JSON for reuse with `--mix neural:path/to/model.json`.
- `geist_factory_test_text` uses local HarfBuzz WebAssembly to shape the matching TTF and reports glyph IDs, cluster preservation and per-word comparisons. Earlier plugins can consume tokens before the classifier. These report a null verification result. Confirm independent WOFF2 parity with Python before release.

The browser splits input into unique ASCII words. It reserves the last fifth of each class with at least five words, except for the unchanged voice demo which has separate held-out files. With no validation words, accuracy is null. Use disjoint, contrasting labels. Avoid treating these small synthetic scores as evidence of authorship.
