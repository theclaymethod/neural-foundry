import { onTheme, theme } from './chrome.js'
import { compileFont, offlineReady } from './compiler.js'
import * as hb from './index.mjs'
import { fit, hardware, classify, words } from './trainer.js'
import { register } from './tools.js'
const datasets = await (await fetch('./demo.json')).json()
let dataset = datasets[0],
  activePlugin,
  latest,
  custom,
  hbFont,
  fitting = false

const $ = (id) => document.getElementById(id)
const editor = $('editor')
const models = new Map()
// Rack order is the order in which the compiler runs each plugin.
const recipes = [
  ['spoilers', 'Spoilers', '||launch date||'],
  ['shortcuts', 'Shortcuts', '[Cmd]+[K]'],
  ['sparkline', 'Sparkline', '[2,5,8,4,9]'],
  ['hex', 'Hex swatches', '#FF4F00'],
  ['redline', 'Word rules', 'circle back'],
  ['codeshape', 'CodeShape', 'If API is 95%'],
  ['neural_slop', 'Neural slop', 'hyperalignment'],
]
const samples = {
  Showcase:
    'If API usage rises 10x, ping @alex.\nSet links to #FF4F00 with [Cmd]+[K].\nWeekly visits [2,5,8,4,9] are up.\nKeep the date ||under wraps||.\nSkip synergy and hyperalignment.',
  'Release note':
    'Press [Cmd]+[Shift]+[K] to search.\nThe new accent is #0A84FF.\nBuilds finish 3x faster (roughly 40s).\nStatus is "ready" for @maria.',
  'Weekly report':
    'Signups [1,3,4,6,9] rose 38%.\nErrors [9,6,4,2,1] fell, but cost $240.\nNext quarter is ||not public||.\nWe will circle back on Monday.',
  'Style guide':
    'Never leverage a word like synergy.\nAvoid operationalization.\nWrite plainly, then stop.\nInk #171614 on paper #F5F3ED.',
  Characters:
    'Hamburgefonstiv\nabcdefghijklmnopqrstuvwxyz\n0123456789 $%&@#?!\n#F00 #FA0 #0A0 #06F #90C\n[0,1,2,3,4,5,6,7,8,9]',
}
for (const [i, [key, label, sample]] of recipes.entries()) {
  const row = document.createElement('label')
  row.className = 'plugin'
  row.innerHTML = `<header><span class="order">${i + 1}</span>
    <ui-switch id="${key}" default-checked aria-labelledby="${key}-name"><ui-switch-thumb></ui-switch-thumb></ui-switch></header>
    <span class="live" aria-hidden="true">${sample}</span>
    <b id="${key}-name">${label}</b><code>${sample}</code>`
  $('recipes').append(row)
  $(key).addEventListener('checkedchange', () => queueMicrotask(schedule))
}
for (const name of Object.keys(samples)) {
  const item = document.createElement('ui-segmented-control-item')
  item.setAttribute('value', name)
  item.textContent = name
  $('samples').append(item)
}
$('samples').value = 'Showcase'
editor.value = samples.Showcase
$('samples').addEventListener('valuechange', ({ detail }) => {
  editor.value = samples[detail.value]
  delete editor.dataset.edited
})
$('palette').value = theme()

// Each view remembers its own specimen size.
const sizes = {
  mix: Math.max(24, Math.min(64, Math.round(innerWidth / 22))),
  train: innerWidth < 760 ? 20 : 26,
}
let view = 'mix'
function resize() {
  $('size').value = sizes[view]
  editor.style.setProperty('--size', sizes[view] + 'px')
}
$('size').format = (value) => value + ' px'
$('size').addEventListener('valuechange', ({ detail }) => {
  sizes[view] = detail.value
  editor.style.setProperty('--size', detail.value + 'px')
})
function show(tab) {
  if (tab === 'inspect') return
  view = tab
  resize()
}
$('tabs').addEventListener('valuechange', ({ detail }) => show(detail.value))
resize()

let generation = 0,
  timer,
  build,
  urls = {},
  face,
  settings,
  useLine = false
const palettes = document.createElement('style')
document.head.append(palettes)
function restyle() {
  const palette = $('palette').value
  const ground = ['light', 'dark'].includes(palette) ? palette : theme()
  const dark = ground === 'dark'
  $('accent').hidden = palette !== 'custom'
  $('stage').dataset.ground = ground
  if (!build) return
  const block = (name, colors) =>
    `@font-palette-values --geist-mega-${name} {font-family: "Geist Mega"; base-palette: ${Number(dark)};${
      colors.length ? 'override-colors: ' + colors.join(',') + ';' : ''
    }}`
  const custom = block(
    'custom',
    Object.entries(build.palette)
      .filter(([key]) => key.endsWith('.mark') || key.endsWith('.chart'))
      .map(([, i]) => i + ' ' + $('accent').value),
  )
  // The reveal palette in the font uses dark ink, so a dark ground needs its own.
  const reveal = block(
    'reveal-dark',
    'spoilers.foil' in build.palette
      ? [
          build.palette['spoilers.foil'] + ' #00000000',
          build.palette['spoilers.secret'] + ' #f3f1ea',
        ]
      : [],
  )
  const extra = custom + (dark ? '\n' + reveal : '')
  palettes.textContent = build.css.slice(build.css.indexOf('\n')) + extra
  editor.style.fontPalette =
    '--geist-mega-' + palette + (palette === 'reveal' && dark ? '-dark' : '')
  const tag = Object.keys(build.sets)[0]
  editor.style.fontFeatureSettings =
    '"calt" 1, "liga" 0' + (tag && useLine ? ', "' + tag + '" 1' : '')
  document.documentElement.style.setProperty(
    '--mega-features',
    editor.style.fontFeatureSettings,
  )
  settings =
    build.css +
    extra +
    '\n.geist-mega { font-palette: ' +
    editor.style.fontPalette +
    '; font-feature-settings: ' +
    editor.style.fontFeatureSettings +
    '; }'
}
const announce = (e) => {
  if (e.message !== 'A newer mix replaced this build')
    $('status').textContent = e.message
}
function schedule() {
  clearTimeout(timer)
  generation++
  timer = setTimeout(() => compile().catch(announce), 220)
}
function mix() {
  return recipes.map(([key]) => key).filter((key) => $(key).checked)
}
async function compile(options = {}) {
  if (options.pluginName) {
    if (options.plugin) throw Error('Use pluginName or plugin, not both.')
    const model = models.get(options.pluginName)
    if (!model)
      throw Error(
        'Unknown pluginName. Use the name from geist_factory_train_webgpu in this tab first.',
      )
    options.plugin = model
  }
  if (options.baseFont === 'custom' && !custom)
    throw Error(
      'Choose a custom font in the file picker first, or use sans or mono.',
    )
  if (options.mix && new Set(options.mix).size !== options.mix.length)
    throw Error('Remove duplicate names in mix.')
  if (
    options.words &&
    (options.words.length > 16 ||
      options.words.some(
        (w) => !/^[ -~]{1,40}$/.test(w) || w.includes(',') || !w.trim(),
      ))
  )
    throw Error(
      'Use up to 16 nonempty ASCII phrases, each under 41 characters without commas.',
    )
  if (options.plugin && recipes.some(([key]) => key === options.plugin.name))
    throw Error('Give your model a name distinct from the built-in recipes.')

  const id = ++generation
  clearTimeout(timer)
  $('status').textContent = 'Compiling font…'
  $('copy').disabled = true
  for (const ext of ['woff2', 'ttf']) $(ext).removeAttribute('href')
  if (options.plugin) {
    activePlugin = options.plugin
  }
  if (options.mix) {
    for (const [key] of recipes) $(key).checked = options.mix.includes(key)
    if (!options.plugin) activePlugin = null
  }
  if (activePlugin) $('neural_slop').checked = false
  if (options.baseFont) {
    $('base').value = options.baseFont
  }
  if (options.style) $('style').value = options.style
  if (options.words) $('words').value = options.words.join(', ')

  const base = $('base').value
  const keys = mix()
  const words = $('words')
    .value.split(',')
    .map((x) => x.trim())
    .filter(Boolean)
  if (keys.includes('redline') && !words.length)
    throw Error('Enter a word to mark, or remove redline.')
  const next = await compileFont({
    base,
    mix: keys,
    words,
    style: $('style').value,
    plugin: activePlugin,
    font: base === 'custom' ? custom.data : undefined,
  })
  const bytes = (ext) => next.fonts[ext]
  const loaded = await new FontFace('Geist Mega', bytes('woff2')).load()
  if (id !== generation) throw Error('A newer mix replaced this build')
  if (face) document.fonts.delete(face)
  document.fonts.add(loaded)
  face = loaded
  build = next
  editor.style.fontFamily = '"Geist Mega"'
  hbFont = new hb.Font(new hb.Face(new hb.Blob(bytes('ttf').buffer)))
  $('active').replaceChildren()
  if (activePlugin) {
    const button = document.createElement('button')
    button.className = 'link'
    button.textContent = 'Remove model'
    button.onclick = () => {
      activePlugin = null
      schedule()
    }
    $('active').append(
      (keys.includes('codeshape') ? 'CodeShape + ' : '') +
        activePlugin.name +
        ' · ' +
        activePlugin.head.length +
        ' states',
      button,
    )
  }

  for (const ext of ['woff2', 'ttf']) {
    if (urls[ext]) URL.revokeObjectURL(urls[ext])
    urls[ext] = URL.createObjectURL(
      new Blob([bytes(ext)], { type: 'font/' + ext }),
    )
    $(ext).href = urls[ext]
  }
  $('sets').replaceChildren()
  for (const tag of Object.keys(build.sets)) {
    const toggle = document.createElement('ui-toggle')
    toggle.innerHTML = `<button><span class="tag">${tag}</span>Line chart</button>`
    toggle.pressed = useLine
    toggle.addEventListener('pressedchange', ({ detail }) => {
      useLine = detail.value
      restyle()
    })
    $('sets').append(toggle)
  }
  restyle()
  $('status').replaceChildren(
    ...[
      [(build.woff2 / 1024).toFixed(1), ' KiB WOFF2 · '],
      [build.lookups, ' lookups · '],
      [build.compileMs, ' ms'],
    ].flatMap(([figure, unit]) => {
      const strong = document.createElement('b')
      strong.textContent = figure
      return [strong, unit]
    }),
  )
  $('copy').disabled = false
  return {
    woff2Bytes: build.woff2,
    ttfBytes: build.fonts.ttf.length,
    compileMs: build.compileMs,
    lookups: build.lookups,
    css: settings,
    downloadUrls: { ...urls },
  }
}
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(settings)
    $('copy').textContent = 'Copied'
  } catch {
    $('copy').textContent = 'Clipboard unavailable'
  }
  setTimeout(() => ($('copy').textContent = 'Copy CSS'), 1800)
}
const onValue = (id, listener) =>
  $(id).addEventListener('valuechange', () => queueMicrotask(listener))
onValue('base', schedule)
onValue('style', schedule)
onValue('palette', restyle)
$('words').oninput = schedule
$('accent').oninput = restyle
onTheme((mode) => {
  if (['light', 'dark'].includes($('palette').value)) $('palette').value = mode
  restyle()
  plot()
})
$('neural_slop').addEventListener('checkedchange', (e) => {
  if (e.detail.value) activePlugin = null
})
$('file').onchange = async (e) => {
  const file = e.target.files[0]
  if (!file) return
  if (file.size > 8 * 1024 * 1024)
    return announce(Error('Choose a font up to 8 MiB'))
  const reader = new FileReader()
  reader.onload = () => {
    custom = { name: file.name, data: reader.result.split(',')[1] }
    $('custom').disabled = false
    $('custom').textContent = file.name
    $('custom').title = file.name
    $('base').value = 'custom'
    schedule()
  }
  reader.readAsDataURL(file)
}
const syntaxClasses = ['keyword', 'constant', 'string', 'comment', 'entity']
const captions = {
  plain: 'Plain',
  negative: 'Keep plain (negative)',
  positive: 'Apply style (positive)',
  keyword: 'Keyword',
  constant: 'Constant',
  string: 'String',
  comment: 'Comment',
  entity: 'Entity',
}
function fields(groups, labels = captions) {
  const syntax = !('positive' in groups)
  $('paint').hidden = syntax
  $('classes').className = syntax ? 'syntax' : ''
  $('classes').replaceChildren()
  for (const key of syntax ? Object.keys(groups) : ['positive', 'negative']) {
    const label = document.createElement('label'),
      input = document.createElement('textarea')
    const count = document.createElement('span')
    const tally = () => {
      const { size } = new Set(words(input.value))
      count.textContent = size + (size === 1 ? ' word' : ' words')
    }
    label.append(labels[key], count)
    if (syntaxClasses.includes(key)) label.style.color = `var(--${key})`
    input.value = groups[key]
    input.name = key
    input.spellcheck = false
    input.autocomplete = 'off'
    input.oninput = tally
    tally()
    label.append(input)
    $('classes').append(label)
  }
}
for (const { id, label, train, style } of datasets) {
  const item = document.createElement('ui-segmented-control-item')
  item.setAttribute('value', id)
  const detail = document.createElement('small')
  detail.textContent =
    'positive' in train
      ? 'Two classes, ' + style
      : 'Five syntax classes'
  item.append(label, detail)
  $('preset').append(item)
}
function loadDataset() {
  dataset = datasets.find(({ id }) => id === $('preset').value) || dataset
  $('preset').value = dataset.id
  fields(dataset.train, dataset.captions)
  $('name').value = dataset.name
  $('effect').value = dataset.style
}
onValue('preset', loadDataset)
$('demo').onclick = loadDataset
loadDataset()
let history = []
function plot(probe) {
  const canvas = $('curve'),
    { clientWidth: width, clientHeight: height } = canvas
  if (!width) return
  canvas.width = width * devicePixelRatio
  canvas.height = height * devicePixelRatio
  const ctx = canvas.getContext('2d'),
    ink = getComputedStyle(document.documentElement),
    color = (name) => ink.getPropertyValue('--' + name)
  ctx.scale(devicePixelRatio, devicePixelRatio)
  ctx.font = '12px Mono, monospace'
  ctx.textBaseline = 'middle'
  const left = 38,
    right = width - 5,
    top = 22,
    bottom = height - 32
  const epochs = Math.max(1, history.length ? history.length - 1 : +$('epochs').value)
  const step = history[0] > 1 ? 0.5 : 0.2,
    high = Math.ceil((history[0] || 0.8) / step) * step
  const x = (epoch) => left + (epoch / epochs) * (right - left),
    y = (loss) => bottom - (loss / high) * (bottom - top)
  const line = (x1, y1, x2, y2) => {
    ctx.beginPath()
    ctx.moveTo(x1, y1)
    ctx.lineTo(x2, y2)
    ctx.stroke()
  }
  ctx.lineWidth = 1
  ctx.fillStyle = color('tertiary')
  ctx.textAlign = 'right'
  for (let i = 0; i <= Math.round(high / step); i++) {
    const at = Math.round(y(i * step)) + 0.5
    ctx.strokeStyle = color(i ? 'rule' : 'ink')
    line(left, at, right, at)
    ctx.fillText((i * step).toFixed(1), left - 12, at)
  }
  ctx.strokeStyle = color('ink')
  for (let i = 0; i <= 4; i++) {
    const epoch = Math.round((i * epochs) / 4)
    line(x(epoch), bottom, x(epoch), bottom + 5)
    ctx.textAlign = i === 4 ? 'right' : i ? 'center' : 'left'
    ctx.fillText(epoch, x(epoch), bottom + 17)
  }
  if (!history.length) return
  ctx.beginPath()
  history.forEach((loss, epoch) => ctx.lineTo(x(epoch), y(loss)))
  ctx.strokeStyle = color('accent')
  ctx.lineWidth = 2
  ctx.lineJoin = 'round'
  ctx.stroke()
  const epoch = probe ?? history.length - 1
  if (probe !== undefined) {
    ctx.strokeStyle = color('edge')
    ctx.lineWidth = 1
    line(x(epoch), top, x(epoch), bottom)
  }
  ctx.beginPath()
  ctx.arc(x(epoch), y(history[epoch]), 4, 0, 7)
  ctx.fillStyle = color('accent')
  ctx.fill()
  ctx.fillStyle = color('ink')
  ctx.textAlign = x(epoch) > width / 2 ? 'right' : 'left'
  ctx.fillText(
    'epoch ' + epoch + '  loss ' + history[epoch].toFixed(3),
    x(epoch) + (x(epoch) > width / 2 ? -2 : 10),
    y(history[epoch]) - 15,
  )
}
$('curve').onpointermove = ({ offsetX }) => {
  if (!history.length) return
  const share = (offsetX - 38) / ($('curve').clientWidth - 43)
  plot(Math.round(Math.max(0, Math.min(1, share)) * (history.length - 1)))
}
$('curve').onpointerleave = () => plot()
new ResizeObserver(() => plot()).observe($('curve'))
document.fonts.load('12px Mono').then(() => plot())
function readout(id, text, detail) {
  $(id).textContent = text
  delete $(id).dataset.idle
  if (detail) {
    const small = document.createElement('small')
    small.textContent = detail
    $(id).append(small)
  }
}
function curve(losses, ms) {
  history = losses
  readout('loss', losses[0].toFixed(3) + ' → ' + losses.at(-1).toFixed(3))
  readout('epoch', losses.length - 1, 'of ' + $('epochs').value)
  readout('elapsed', Math.round(ms))
  plot()
}
function notify(message = 'Training data and font files stay on this device.') {
  $('notice').textContent = message
}
hardware.then(({ backend, adapter }) => {
  $('device').textContent =
    backend === 'webgpu'
      ? 'WebGPU · ' +
        adapter.replace('apple', 'Apple').replace('metal-', 'Metal ')
      : adapter
  if (backend === 'webgpu') $('device').dataset.ready = 'yes'
  if (backend === 'cpu')
    $('fit').textContent = 'Fit on CPU and mix into font'
  if (backend === 'unavailable') $('fit').disabled = true
})
async function train({
  name,
  compact = false,
  positiveText,
  negativeText,
  classes,
  style = 'highlight',
  states = 64,
  epochs = 120,
}) {
  if (fitting) throw Error('Training is already running')
  if (
    !/^[A-Za-z0-9_-]{1,48}$/.test(name) ||
    recipes.some(([key]) => key === name)
  )
    throw Error(
      'Choose a unique plugin name using letters, digits, underscores or hyphens',
    )
  if (!Number.isInteger(epochs) || epochs < 1 || epochs > 500)
    throw Error('Use 1 to 500 epochs')
  const syntax = !!classes
  if (syntax && (positiveText !== undefined || negativeText !== undefined))
    throw Error(
      'Use classes alone for syntax. Remove positiveText and negativeText.',
    )
  if (syntax && Object.keys(classes).length < 2)
    throw Error('Supply plain and at least one syntax class')
  const groups = syntax
    ? Object.fromEntries(
        ['plain', ...syntaxClasses]
          .filter((k) => k in classes)
          .map((k) => [k, classes[k]]),
      )
    : { negative: negativeText, positive: positiveText }
  const curated = datasets.find(
    ({ train }) =>
      Object.keys(train).length === Object.keys(groups).length &&
      Object.keys(train).every((k) => train[k] === groups[k]),
  )
  const validation =
    curated && Object.keys(groups).map((k) => curated.unseen[k])
  if (curated) dataset = curated
  $('preset').value = curated?.id ?? ''
  fields(groups, curated?.captions)
  $('name').value = name
  $('states').value = String(states)
  $('epochs').value = epochs
  $('effect').value = style
  fitting = true
  $('fit').disabled = true
  readout('validation', 'Fitting')
  notify()
  delete $('notice').dataset.failed
  try {
    const result = await fit(
      { name, groups, style, states, epochs, syntax, validation },
      curve,
    )
    latest = result.plugin
    models.set(name, latest)
    curve(result.losses, result.trainMs)
    if (result.validationCount)
      readout(
        'validation',
        (100 * result.unseenAccuracy).toFixed(1) + '%',
        result.correct + '/' + result.validationCount,
      )
    else readout('validation', 'No holdout')
    const link = $('export')
    if (link.href) URL.revokeObjectURL(link.href)
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(latest)], { type: 'application/json' }),
    )
    link.download = name + '.json'
    link.hidden = false
    const { plugin, losses, ...metrics } = result
    return {
      name,
      pluginName: name,
      states,
      initialLoss: losses[0],
      ...(compact ? metrics : result),
    }
  } catch (e) {
    readout('validation', 'Failed')
    notify(e.message)
    $('notice').dataset.failed = 'yes'
    throw e
  } finally {
    fitting = false
    $('fit').disabled = false
  }
}
async function fitAndMix() {
  const values = Object.fromEntries(
    Array.from($('classes').querySelectorAll('textarea'), (e) => [
      e.name,
      e.value,
    ]),
  )
  try {
    const { plugin } = await train({
      name: $('name').value,
      states: +$('states').value,
      epochs: +$('epochs').value,
      style: $('effect').value,
      ...('positive' in values
        ? { positiveText: values.positive, negativeText: values.negative }
        : { classes: values }),
    })
    const curated = !!$('preset').value
    if (curated) $('codeshape').checked = 'plain' in values
    await compile({ plugin })
    if (curated && !editor.dataset.edited) {
      editor.value = dataset.sample
      $('samples').value = ''
    }
  } catch (e) {
    announce(e)
  }
}
$('fit').onclick = fitAndMix
editor.addEventListener('input', () => {
  editor.dataset.edited = 'true'
  $('samples').value = ''
})
function testText({ text, palette, ss01 }) {
  if (!text.trim())
    throw Error(
      'Provide a nonempty text sample, for example: If the API is ready, return false.',
    )
  if (!hbFont || $('copy').disabled)
    throw Error('Await geist_factory_compile_megafont before testing text.')
  editor.value = text
  $('samples').value = ''
  editor.dataset.edited = 'true'
  if (palette) $('palette').value = palette
  if (ss01 !== undefined) {
    useLine = ss01
    const toggle = $('sets').querySelector('ui-toggle')
    if (toggle) toggle.pressed = useLine
  }
  restyle()
  const model = build.model
  const labels = model?.classes || ['plain', 'positive']
  const words = []
  let cursor = true
  for (const line of text.split('\n')) {
    const buffer = new hb.Buffer()
    buffer.addText(line)
    buffer.guessSegmentProperties()
    hb.shape(hbFont, buffer, [
      new hb.Feature('liga', 0),
      new hb.Feature('calt', 1),
      new hb.Feature('ss01', Number(useLine && !!build.sets.ss01)),
    ])
    const glyphs = buffer.getGlyphInfos()
    const map = new Map(glyphs.map((g) => [g.cluster, g.codepoint]))
    cursor &&=
      glyphs.length === line.length && glyphs.every((g, i) => g.cluster === i)
    for (const m of line.matchAll(/[A-Za-z]+/g)) {
      const word = m[0],
        ids = Array.from(word, (_, i) => map.get(m.index + i))
      const predicted = model ? labels[classify(model, word)] : null
      const rendered =
        Object.keys(build.glyphs).find((k) =>
          ids.every((g, i) => g === build.glyphs[k][word[i]]),
        ) || 'plain'
      const overridden =
        rendered === 'plain' &&
        ids.some((g, i) => g !== hbFont.nominalGlyph(word.charCodeAt(i)))
      words.push({
        word,
        predicted,
        rendered: overridden ? 'earlier plugin' : rendered,
        verified: overridden || !model ? null : predicted === rendered,
        glyphs: ids,
      })
    }
  }
  return {
    words,
    cursorPreserved: cursor,
    harfbuzz: hb.versionString(),
    palette: $('palette').value,
    ss01: useLine,
    verified: cursor && words.every((w) => w.verified !== false),
  }
}
const keys = recipes.map(([key]) => key)
register(keys, {
  list_plugins: async () => {
    const { backend, adapter } = await hardware
    return {
      plugins: keys,
      trained: [...models.keys()],
      offlineReady: $('offline').dataset.ready === 'yes',
      activeMix: [...mix(), ...(activePlugin ? [activePlugin.name] : [])],
      baseFont: $('base').value,
      baseFonts: ['sans', 'mono', 'custom'],
      customFont: custom?.name,
      palette: $('palette').value,
      webgpu: backend === 'webgpu',
      backend,
      adapter,
      classes: ['plain', ...syntaxClasses],
    }
  },
  train_webgpu: train,
  compile_megafont: async (options) => {
    try {
      return await compile(options)
    } catch (e) {
      announce(e)
      throw e
    }
  },
  test_text: testText,
})

// Links such as /?preset=codeshape-neural open a ready-made setup.
const presets = {
  mega: {},
  codeshape: {
    mix: ['codeshape'],
    text: 'If API usage is 95%, ping @alex.\nHowever, the queryParser is "ready".\nIt is probably 10x (roughly $40).',
  },
  'codeshape-neural': {
    mix: ['codeshape'],
    dataset: 'prose',
    text: 'If API usage is 95%, we use the resolver.\nThe decoder can ideally make 9 gigajoules.\nThereof "it" is purportedly quiet.',
  },
  voice: { dataset: 'corporate' },
  syntax: { dataset: 'code' },
  legal: { dataset: 'legal' },
}
async function openPreset() {
  const requested = new URLSearchParams(location.search).get('preset')
  const preset = Object.hasOwn(presets, requested) ? presets[requested] : {}
  if (preset.mix)
    for (const [key] of recipes) $(key).checked = preset.mix.includes(key)
  if (preset.dataset) {
    $('preset').value = preset.dataset
    loadDataset()
    $('tabs').value = 'train'
    show('train')
    if ((await hardware).backend !== 'unavailable') await fitAndMix()
  }
  if (preset.text) {
    editor.value = preset.text
    $('samples').value = ''
  }
  if (!build) await compile()
}
openPreset().catch(announce)

offlineReady.then(
  () => {
    $('offline').textContent = 'Offline Ready'
    $('offline').dataset.ready = 'yes'
    const since = performance.now()
    let requests = 0
    const update = () => {
      $('network').textContent =
        (navigator.onLine ? '' : 'Offline · ') +
        requests +
        ' requests since ready'
    }
    const observer = new PerformanceObserver((list) => {
      requests += list
        .getEntries()
        .filter((e) => e.startTime >= since && /^https?:/.test(e.name)).length
      update()
    })
    observer.observe({ type: 'resource' })
    addEventListener('offline', update)
    addEventListener('online', update)
    update()
  },
  (e) => {
    $('offline').textContent = 'Cache unavailable'
    announce(e)
  },
)
