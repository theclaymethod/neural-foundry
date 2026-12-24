import './components.js'
import * as hb from './index.mjs'
import { fit, hardware, classify } from './trainer.js'
import { register } from './tools.js'
const demo = await (await fetch('/demo.json')).json()
const voice = demo.human_vs_corposlop
let activePlugin,
  latest,
  custom,
  hbFont,
  fitting = false

const $ = (id) => document.getElementById(id)
const editor = $('editor')
const recipes = [
  ['hex', 'Hex swatches', '#RGB'],
  ['shortcuts', 'Shortcuts', '[K]'],
  ['sparkline', 'Sparkline', '[2,5,8]'],
  ['spoilers', 'Spoilers', '||…||'],
  ['redline', 'Word rules', 'redline'],
  ['codeshape', 'CodeShape', 'prose'],
  ['neural_slop', 'Neural slop', '64 states'],
]
function checkbox(label, on, change, hint = '') {
  const row = document.createElement('label')
  row.innerHTML =
    '<ui-checkbox ' +
    (on ? 'default-checked' : '') +
    '><ui-checkbox-indicator>✓</ui-checkbox-indicator></ui-checkbox>' +
    label +
    (hint ? '<small>' + hint + '</small>' : '')
  row.firstChild.addEventListener('checkedchange', () => queueMicrotask(change))
  return row
}
for (const [key, label, hint] of recipes) {
  const row = checkbox(label, true, schedule, hint)
  row.className = 'check'
  row.firstChild.id = key
  $('recipes').append(row)
}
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
  $('accent').hidden = palette !== 'custom'
  editor.classList.toggle('dark', palette === 'dark')
  if (!build) return
  const changes = Object.entries(build.palette)
    .filter(([key]) => key.endsWith('.mark') || key.endsWith('.chart'))
    .map(([, i]) => i + ' ' + $('accent').value)
  const custom =
    '@font-palette-values --geist-mega-custom {font-family: "Geist Mega"; base-palette: 0;' +
    (changes.length ? 'override-colors: ' + changes.join(',') + ';' : '') +
    '}'
  palettes.textContent = build.css.slice(build.css.indexOf('\n')) + custom
  editor.style.fontPalette = '--geist-mega-' + palette
  const tag = Object.keys(build.sets)[0]
  editor.style.fontFeatureSettings =
    '"calt" 1, "liga" 0' + (tag && useLine ? ', "' + tag + '" 1' : '')
  settings =
    build.css +
    custom +
    '\n.geist-mega { font-palette: ' +
    editor.style.fontPalette +
    '; font-feature-settings: ' +
    editor.style.fontFeatureSettings +
    '; }'
}
const announce = (e) => {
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
  const id = ++generation
  clearTimeout(timer)
  $('status').textContent = 'Compiling font…'
  $('copy').disabled = true
  for (const ext of ['woff2', 'ttf']) $(ext).removeAttribute('href')
  if (options.plugin) {
    if (recipes.some(([key]) => key === options.plugin.name))
      throw Error('Choose a unique model name')
    activePlugin = options.plugin
  }
  if (options.mix) {
    for (const [key] of recipes) $(key).checked = options.mix.includes(key)
    if (!options.plugin) activePlugin = null
  }
  if (activePlugin) $('neural_slop').checked = false
  if (options.baseFont) {
    if (options.baseFont === 'custom' && !custom)
      throw Error('Select a custom font file first')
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
  const response = await fetch('/compile', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      base,
      mix: keys,
      words,
      style: $('style').value,
      plugin: activePlugin,
      font: base === 'custom' ? custom.data : undefined,
    }),
  })
  const next = await response.json()
  if (!response.ok) throw Error(next.error)
  const bytes = (ext) =>
    Uint8Array.from(atob(next.fonts[ext]), (c) => c.charCodeAt(0))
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
    const row = checkbox('Line chart (' + tag + ')', useLine, () => {
      useLine = row.firstChild.checked
      restyle()
    })
    $('sets').append(row)
  }
  restyle()
  $('status').textContent =
    (build.woff2 / 1024).toFixed(1) +
    ' KiB WOFF2 · ' +
    build.lookups +
    ' lookups'
  $('copy').disabled = false
  return {
    woff2Bytes: build.woff2,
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
$('base').onchange = $('style').onchange = $('words').oninput = schedule
$('palette').onchange = $('accent').oninput = restyle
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
    const option = $('base').options[2]
    option.disabled = false
    option.textContent = file.name
    $('base').value = 'custom'
    schedule()
  }
  reader.readAsDataURL(file)
}
const colors = {
  keyword: '#7336cd',
  constant: '#a05400',
  string: '#168141',
  comment: '#676871',
  entity: '#00787e',
}
const captions = {
  plain: 'Plain',
  negative: 'Doesn’t sound like me',
  positive: 'Sounds like me',
  keyword: 'Keyword',
  constant: 'Constant',
  string: 'String',
  comment: 'Comment',
  entity: 'Entity',
}
function fields(groups, syntax) {
  $('preset').value = syntax ? 'syntax' : 'voice'
  $('paint').hidden = syntax
  $('classes').className = syntax ? 'syntax' : ''
  $('classes').replaceChildren()
  for (const key of syntax ? Object.keys(groups) : ['positive', 'negative']) {
    const label = document.createElement('label'),
      input = document.createElement('textarea')
    label.textContent = captions[key]
    label.style.color = colors[key] || ''
    input.value = groups[key]
    input.name = key
    input.spellcheck = false
    input.autocomplete = 'off'
    label.append(input)
    $('classes').append(label)
  }
}
function loadDemo() {
  const syntax = $('preset').value === 'syntax'
  fields(syntax ? { plain: demo.syntax.plain, ...demo.syntax } : voice, syntax)
  $('name').value = syntax ? 'syntax' : 'voice'
}
$('preset').onchange = $('demo').onclick = loadDemo
loadDemo()
function curve(losses, ms) {
  const canvas = $('curve'),
    ctx = canvas.getContext('2d')
  const width = (canvas.width = 1400),
    height = (canvas.height = 260)
  const high = losses[0] * 1.04 || 1
  ctx.strokeStyle = '#d2d5dc'
  ctx.lineWidth = 1
  for (let i = 1; i <= 4; i++) {
    ctx.beginPath()
    ctx.moveTo(0, (i * height) / 4)
    ctx.lineTo(width, (i * height) / 4)
    ctx.stroke()
  }
  if (!losses.length) return
  $('loss').textContent =
    losses[0].toFixed(3) + ' → ' + losses.at(-1).toFixed(3)
  $('progress').textContent =
    'Epoch ' +
    (losses.length - 1) +
    ' / ' +
    $('epochs').value +
    ' · ' +
    Math.round(ms) +
    ' ms'
  ctx.beginPath()
  losses.forEach((value, i) =>
    ctx.lineTo((i * width) / (losses.length - 1), height * (1 - value / high)),
  )
  ctx.strokeStyle = '#2654ef'
  ctx.lineWidth = 5
  ctx.stroke()
  ctx.lineTo(width, height)
  ctx.lineTo(0, height)
  ctx.closePath()
  const fill = ctx.createLinearGradient(0, 0, 0, height)
  fill.addColorStop(0, '#2654ef47')
  fill.addColorStop(1, '#2654ef09')
  ctx.fillStyle = fill
  ctx.fill()
}
curve([])
hardware.then(({ backend, adapter }) => {
  $('device').textContent =
    backend === 'webgpu'
      ? 'WebGPU · ' +
        adapter.replace('apple', 'Apple').replace('metal-', 'Metal ')
      : adapter
  if (backend === 'cpu')
    $('fit').textContent = 'Fit on CPU & Mix Into Mega-Font'
  if (backend === 'unavailable') $('fit').disabled = true
})
async function train({
  name,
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
  if (syntax && Object.keys(classes).length < 2)
    throw Error('Supply plain and at least one syntax class')
  const groups = syntax
    ? Object.fromEntries(
        ['plain', ...Object.keys(colors)]
          .filter((k) => k in classes)
          .map((k) => [k, classes[k]]),
      )
    : { negative: negativeText, positive: positiveText }
  const validation =
    !syntax &&
    negativeText === voice.negative &&
    positiveText === voice.positive
      ? [voice['unseen-negative'], voice['unseen-positive']]
      : null
  fields(groups, syntax)
  $('name').value = name
  $('states').value = states
  $('epochs').value = epochs
  $('effect').value = style
  fitting = true
  $('fit').disabled = true
  $('validation').textContent = 'Fitting…'
  try {
    const result = await fit(
      { name, groups, style, states, epochs, syntax, validation },
      curve,
    )
    latest = result.plugin
    curve(result.losses, result.trainMs)
    $('validation').textContent = result.validationCount
      ? 'Unseen accuracy ' +
        (100 * result.unseenAccuracy).toFixed(1) +
        '% (' +
        result.correct +
        '/' +
        result.validationCount +
        ')'
      : 'No held-out examples'
    const link = $('export')
    if (link.href) URL.revokeObjectURL(link.href)
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(latest)], { type: 'application/json' }),
    )
    link.download = name + '.json'
    link.hidden = false
    return result
  } catch (e) {
    $('validation').textContent = e.message
    throw e
  } finally {
    fitting = false
    $('fit').disabled = false
  }
}
$('fit').onclick = async () => {
  const values = Object.fromEntries(
    Array.from($('classes').querySelectorAll('textarea'), (e) => [
      e.name,
      e.value,
    ]),
  )
  const syntax = $('preset').value === 'syntax'
  try {
    const { plugin } = await train({
      name: $('name').value,
      states: +$('states').value,
      epochs: +$('epochs').value,
      style: $('effect').value,
      ...(syntax
        ? { classes: values }
        : { positiveText: values.positive, negativeText: values.negative }),
    })
    await compile({ plugin })
    if (!editor.dataset.edited)
      editor.value = syntax
        ? 'If the API is "ready", return false.\nInspect the queryparser and collect data.\nThe API is 10x (roughly $40).\nAsk @alex to check [Cmd]+[K].'
        : 'Skip the incentivization.\nTry synergization and workflowization.\nPress [Cmd]+[K] or choose #FF4F00.'
  } catch (e) {
    announce(e)
  }
}
editor.addEventListener('input', () => (editor.dataset.edited = 'true'))
function testText({ text, palette, ss01 }) {
  if (!hbFont || $('copy').disabled) throw Error('Compile a font first')
  editor.value = text
  editor.dataset.edited = 'true'
  if (palette) $('palette').value = palette
  if (ss01 !== undefined) {
    useLine = ss01
    const toggle = $('sets').querySelector('ui-checkbox')
    if (toggle) toggle.checked = useLine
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
      activeMix: [...mix(), ...(activePlugin ? [activePlugin.name] : [])],
      baseFont: $('base').value,
      baseFonts: ['sans', 'mono', 'custom'],
      customFont: custom?.name,
      palette: $('palette').value,
      webgpu: backend === 'webgpu',
      backend,
      adapter,
      classes: ['plain', ...Object.keys(colors)],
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
compile().catch(announce)
