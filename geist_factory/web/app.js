import { onTheme, theme } from './chrome.js'
import { compileFont, offlineReady } from './compiler.js'
import * as hb from './index.mjs'
import {
  classify,
  fit,
  fitContext,
  hardware,
  holdout,
  parsePhrases,
  verdicts,
  words,
} from './trainer.js'
import { meter } from './telemetry.js'
import { register } from './tools.js'
import { hangWall } from './wall.js'
const [corpora, scope, shippedScope] = await Promise.all(
  ['./demo.json', './scopes.json', './scope.json'].map(async (path) =>
    (await fetch(path)).json(),
  ),
)
const datasets = [
  ...corpora,
  {
    ...scope,
    label: 'Sentence memory',
    train: scope.groups,
    unseen: scope.validation,
    phrases: true,
    sample:
      'The demo was fast.\nThe launch was not for our team fast.\nThe update is not simple but it is honest.\nThis page is hardly in any way useful.',
  },
]

const $ = (id) => document.getElementById(id)
const editor = $('editor')
const models = new Map()
// The order here is the order in which the compiler runs each plugin.
const plugins = [
  ['spoilers', 'Spoilers', '||launch date||'],
  ['shortcuts', 'Keycaps', '[Cmd]+[K]'],
  ['sparkline', 'Sparklines', '[2,5,8,4,9]'],
  ['hex', 'Hex swatches', '#FF4F00'],
  ['redline', 'Marked words', 'circle back'],
  ['codeshape', 'Code shapes', 'If API is 95%'],
  ['neural_slop', 'Jargon network', 'hyperalignment'],
  ['calculator', 'Calculator', '12*14= 26mi='],
  ['tasks', 'Task counter', '[x] [ ] [=]'],
  ['rewrites', 'Rewrites', 'circle back'],
  ['autocorrect', 'Autocorrect', 'teh, definately'],
  ['meter', 'Percent meter', '72%'],
  ['rgb', 'Hex to RGB', '#ecd17a='],
  ['tint', 'Color words', 'red roses'],
  ['invariants', 'Model checker', 'inv n<1 | n=0 -> inc ?'],
  ['pet', 'Pixel pet', 'pet: feed play nap'],
  ['tokens', 'Token blocks', 'internationalization'],
  ['automaton', 'Cellular automaton', 'rule90: 0000000100000000'],
  ['maze', 'Maze game', 'maze: wwdd'],
  ['bionic', 'Bold openings', 'guides the eye'],
]
const builtIn = plugins.map(([key]) => key)
const mega = builtIn.slice(0, 7)
const machines = builtIn.slice(7, 16)
const showcase =
  'If API usage rises 10x, ping @alex.\nSet links to #FF4F00 with [Cmd]+[K].\nWeekly visits [2,5,8,4,9] are up.\nKeep the date ||under wraps||.\nSkip synergy and hyperalignment.'
// Studio and Train each keep their own text, and note when you have edited it.
const texts = { studio: showcase, train: '' },
  edited = {}
let view = 'studio'
editor.value = showcase
function write(text, target = view) {
  texts[target] = text
  if (target !== view) return
  editor.value = text
  gauge()
}
$('palette').value = theme()

function cell(key, label, sample) {
  const row = document.createElement('label')
  row.className = 'plugin'
  row.innerHTML = `<b id="${key}-name"></b>
    <ui-switch id="${key}" aria-labelledby="${key}-name"><ui-switch-thumb></ui-switch-thumb></ui-switch>
    <span class="live" aria-hidden="true"></span>`
  row.querySelector('b').textContent = label
  row.querySelector('.live').textContent = sample
  $('plugins').append(row)
  $(key).addEventListener('checkedchange', ({ detail }) => {
    demonstrate(key, detail.value)
    if (detail.value && key === 'neural_slop') $('word').checked = false
    queueMicrotask(schedule)
  })
}
// Switching a plugin on types its sample, unless the text is already yours.
// The two that draw a whole picture below their line get the page to themselves.
const pictures = {
  automaton: ['rule90: ' + '0'.repeat(20) + '1' + '0'.repeat(20), 28],
  maze: ['maze: wwwwsssswddd', 64],
}
let picture = null
function demonstrate(key, on) {
  if (on) picture = key in pictures ? key : null
  else if (picture === key) picture = null
  if (edited.studio) return
  const extras = [...document.querySelectorAll('#plugins ui-switch')].filter(
    ({ id, checked }) =>
      !mega.includes(id) && !(id in pictures) && (id === key ? on : checked),
  )
  const [text, size] = pictures[picture] ?? [
    [showcase, ...extras.map(({ id }) => sampleOf(id).textContent)].join('\n'),
    defaultSize,
  ]
  write(text, 'studio')
  resize(size)
}
const sampleOf = (key) => $(key).closest('label').querySelector('.live')
const trained = { word: null, sentence: shippedScope }
cell('word', 'Your words', '')
cell('sentence', 'Sentence memory', 'not for us fast')
for (const plugin of plugins) cell(...plugin)
cell('chips', 'Class names above words', 'synergization')
$('word').closest('label').hidden = true
for (const key of mega) $(key).checked = true
const active = (slot) => ($(slot).checked ? trained[slot] : null)
function install(slot, model, sample) {
  trained[slot] = model
  const row = $(slot).closest('label')
  row.hidden = false
  row.querySelector('b').textContent = model.name
  if (sample) sampleOf(slot).textContent = sample
  $(slot).checked = true
}
const linesOf = (id) =>
  $(id)
    .value.split('\n')
    .filter((x) => x.trim())
$('rewrite-lines').value = scope.rewrites
$('typo-lines').value = scope.corrections

// Each view remembers its own specimen size.
const defaultSize = Math.max(24, Math.min(64, Math.round(innerWidth / 22)))
const sizes = {
  studio: defaultSize,
  train: innerWidth < 760 ? 22 : 34,
}
function resize(size) {
  sizes[view] = size
  $('size').value = size
  editor.style.setProperty('--size', size + 'px')
}
$('size').format = (value) => value + ' px'
$('size').addEventListener('valuechange', ({ detail }) => resize(detail.value))
function show(tab) {
  $('tabs').value = tab
  if (tab === 'show') return
  view = tab
  write(texts[tab])
  resize(sizes[tab])
}
$('tabs').addEventListener('valuechange', ({ detail }) => show(detail.value))
resize(sizes.studio)

let generation = 0,
  timer,
  build,
  hbFont,
  custom,
  urls = {},
  face,
  settings,
  load,
  gauging,
  useLine = false
const features = () => [
  new hb.Feature('liga', 0),
  new hb.Feature('calt', 1),
  new hb.Feature('ss01', Number(useLine && !!build.sets.ss01)),
]
function read() {
  const share = load(editor.value)
  $('ops').textContent = percent(share)
  $('ops').toggleAttribute('data-over', share > 1)
}
// Shaping a line with every pass reported is too slow for each keystroke.
function gauge() {
  clearTimeout(gauging)
  if (load) gauging = setTimeout(read, 120)
}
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
  load = meter(hbFont, features(), build.skips)
  read()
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
  return builtIn.filter((key) => $(key).checked)
}
function known(name, sentence) {
  const model = models.get(name)
  if (!model || (model.version === 4) !== sentence)
    throw Error(
      `Unknown ${sentence ? 'contextName. Train it with geist_factory_train_context' : 'pluginName. Use the name from geist_factory_train_webgpu'} in this tab first.`,
    )
  return model
}
async function compile(options = {}) {
  if (options.pluginName) {
    if (options.plugin) throw Error('Use pluginName or plugin, not both.')
    options.plugin = known(options.pluginName, false)
  }
  if (options.contextName) options.context = known(options.contextName, true)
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
  if (options.plugin && builtIn.includes(options.plugin.name))
    throw Error('Give your model a name distinct from the built-in recipes.')

  const id = ++generation
  clearTimeout(timer)
  $('status').textContent = 'Compiling'
  $('telemetry').hidden = true
  $('copy').disabled = true
  for (const ext of ['woff2', 'ttf']) $(ext).removeAttribute('href')
  if (options.mix) {
    for (const key of builtIn) $(key).checked = options.mix.includes(key)
    for (const slot of ['word', 'sentence']) $(slot).checked = false
  }
  if (options.plugin) install('word', options.plugin, options.sample)
  if (options.context) install('sentence', options.context, options.sample)
  if (options.chips !== undefined) $('chips').checked = options.chips
  if (options.rewrites) $('rewrite-lines').value = options.rewrites.join('\n')
  if (options.corrections)
    $('typo-lines').value = options.corrections.join('\n')
  if ($('word').checked) $('neural_slop').checked = false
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
    plugin: active('word'),
    context: active('sentence'),
    chips: $('chips').checked,
    rewrites: linesOf('rewrite-lines'),
    corrections: linesOf('typo-lines'),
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
  $('stage').dataset.picture =
    Object.keys(pictures).find((key) => keys.includes(key)) ?? ''
  $('stage').toggleAttribute(
    'data-annotated',
    Object.keys(build.annotations).length > 0,
  )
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
    toggle.innerHTML = `<button>Sparklines as lines</button>`
    toggle.pressed = useLine
    toggle.addEventListener('pressedchange', ({ detail }) => {
      useLine = detail.value
      restyle()
    })
    $('sets').append(toggle)
  }
  restyle()
  const count = (n) => n.toLocaleString('en-US')
  $('bytes').textContent = count(build.woff2) + ' bytes'
  $('lookups').textContent =
    `${count(build.lookups)} GSUB, ${count(build.skips.GPOS.length)} GPOS`
  $('telemetry').hidden = false
  $('status').textContent = `Built in ${(build.compileMs / 1000).toFixed(1)} s`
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
function copies(id, text) {
  const button = $(id),
    label = button.textContent
  button.onclick = async () => {
    button.style.minWidth = button.offsetWidth + 'px'
    try {
      await navigator.clipboard.writeText(text())
      button.textContent = 'Copied'
    } catch {
      button.textContent = 'Clipboard unavailable'
    }
    setTimeout(() => (button.textContent = label), 1800)
  }
}
copies('copy', () => settings)
copies('share', presetLink)
const onValue = (id, listener) =>
  $(id).addEventListener('valuechange', () => queueMicrotask(listener))
onValue('base', schedule)
onValue('style', schedule)
onValue('palette', restyle)
$('words').oninput = schedule
$('rewrite-lines').oninput = () => {
  if ($('rewrites').checked) schedule()
}
$('typo-lines').oninput = () => {
  if ($('autocorrect').checked) schedule()
}
$('accent').oninput = restyle
onTheme((mode) => {
  if (['light', 'dark'].includes($('palette').value)) $('palette').value = mode
  restyle()
})
$('file').onchange = async (e) => {
  const file = e.target.files[0]
  if (!file) return
  if (file.size > 8 * 1024 * 1024)
    return announce(Error('Choose a font up to 8 MiB'))
  const reader = new FileReader()
  reader.onload = () => {
    custom = { name: file.name, data: reader.result.split(',')[1] }
    $('custom').hidden = false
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
  negative: 'Plain',
  positive: 'Marked',
  keyword: 'Keywords',
  constant: 'Constants',
  string: 'Strings',
  comment: 'Hedges',
  entity: 'Entities',
}
// Sentence classes take their colors in order, as they do in the font.
const scopeColors = [
  'tertiary',
  'alert',
  'ready',
  'keyword',
  'constant',
  'entity',
]
const colorOf = (label, i) =>
  syntaxClasses.includes(label)
    ? label
    : dataset.phrases
      ? scopeColors[i]
      : label === 'positive'
        ? 'mark'
        : 'tertiary'
const percent = (share) => +(100 * share).toFixed(1) + '%'
let dataset = datasets[0]

const form = $('classes')
function addClass(label, text, i) {
  const row = document.createElement('label'),
    name = document.createElement('b'),
    count = document.createElement('small'),
    input = document.createElement('textarea')
  row.style.setProperty('--swatch', `var(--${colorOf(label, i)})`)
  name.textContent = dataset.captions?.[label] ?? captions[label] ?? label
  const tally = () => {
    const size = dataset.phrases
      ? parsePhrases(input.value).length
      : new Set(words(input.value)).size
    count.textContent = size
  }
  Object.assign(input, { value: text, name: label, spellcheck: false })
  input.autocomplete = 'off'
  input.oninput = () => {
    tally()
    examine()
  }
  tally()
  row.append(name, count, input)
  form.append(row)
  return input
}
function showClasses(groups) {
  form.replaceChildren()
  const labels = Object.keys(groups)
  if ('positive' in groups) labels.sort((a) => (a === 'positive' ? -1 : 1))
  labels.forEach((label, i) => addClass(label, groups[label], i))
  $('paint').hidden = !('positive' in groups)
  $('unused').replaceChildren()
  if (!dataset.phrases && 'plain' in groups)
    for (const label of syntaxClasses.filter((k) => !(k in groups))) {
      const button = document.createElement('button')
      button.className = 'link'
      button.textContent = 'Add ' + captions[label].toLowerCase()
      button.onclick = () => {
        button.remove()
        addClass(label, '').focus()
      }
      $('unused').append(button)
    }
  examine()
}
const groupsNow = () =>
  Object.fromEntries(
    Array.from(form.querySelectorAll('textarea'), (e) => [e.name, e.value]),
  )
const same = (a, b) =>
  Object.keys(a).length === Object.keys(b).length &&
  Object.keys(a).every((k) => a[k] === b[k])
const curatedFor = (groups) => datasets.find(({ train }) => same(train, groups))

for (const { id, label } of datasets) {
  const item = document.createElement('ui-segmented-control-item')
  item.setAttribute('value', id)
  item.textContent = label
  $('preset').append(item)
}
function loadDataset(id = $('preset').value) {
  dataset = datasets.find((d) => d.id === id) || dataset
  $('preset').value = dataset.id
  $('name').value = dataset.name
  if (dataset.style) $('effect').value = dataset.style
  edited.train = false
  write(dataset.sample, 'train')
  showClasses(dataset.train)
}
onValue('preset', loadDataset)
$('demo').onclick = () => loadDataset(dataset.id)

// The exam is every held-out word or phrase, colored as the font reads it.
let questions = []
function examine() {
  const groups = groupsNow(),
    unseen = curatedFor(groups)?.unseen,
    labels = Object.keys(groups)
  questions = labels.flatMap((label) => {
    const rows = dataset.phrases
      ? parsePhrases((unseen ?? groups)[label] ?? '')
      : [...new Set(words((unseen ?? groups)[label] ?? ''))]
    return (unseen ? rows : holdout(rows, dataset.phrases ? 10 : 5)).map(
      (text) => ({ text, label }),
    )
  })
  $('validation').textContent = questions.length || ''
  $('validation').dataset.idle = 'yes'
  $('verdict').textContent = questions.length
    ? `unseen ${unit()} held back to test the font`
    : 'List at least five examples per class to test the font'
  mark()
}
const unit = () => (dataset.phrases ? 'phrases' : 'words')
function mark(read) {
  const order = Object.keys(groupsNow())
  const labels = 'positive' in groupsNow() ? ['negative', 'positive'] : order
  const seen = questions.map(({ text, label }) => {
    const found = read && labels[read(text)]
    return { text, label, found, wrong: !!read && found !== label }
  })
  const shown = dataset.phrases
    ? [
        ...seen.filter(({ wrong }) => wrong),
        ...seen.filter(({ wrong }, i) => !wrong && i % 11 === 0),
      ].slice(0, 18)
    : seen
  $('unseen').className = dataset.phrases ? 'phrases' : ''
  $('unseen').replaceChildren(
    ...shown.map(({ text, found, wrong }) => {
      const item = document.createElement('span'),
        last = document.createElement('b')
      last.textContent = dataset.phrases ? text.at(-1) : text
      if (dataset.phrases)
        item.append(text.slice(0, -1).join(' ').replace(/n t\b/g, "n't") + ' ')
      item.append(last)
      const flagged = found && !['plain', 'negative'].includes(found)
      if (flagged)
        item.style.setProperty(
          '--swatch',
          `var(--${colorOf(found, order.indexOf(found))})`,
        )
      item.toggleAttribute('data-flagged', !!flagged)
      item.toggleAttribute('data-wrong', wrong)
      return item
    }),
  )
  const right = seen.filter(({ wrong }) => !wrong).length
  if (!read || !seen.length) return
  $('validation').textContent = percent(right / seen.length)
  delete $('validation').dataset.idle
  $('verdict').textContent =
    `${right} of ${seen.length} unseen ${unit()} read right` +
    (right < seen.length ? ', the rest are boxed' : '')
}

let running = null
function offer(model) {
  models.set(model.name, model)
  const link = $('export')
  if (link.href) URL.revokeObjectURL(link.href)
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(model)], { type: 'application/json' }),
  )
  link.download = model.name + '.json'
  link.hidden = false
}
// One run at a time shares the exam, the progress line and the GPU.
async function session({ epochs, depth }, run) {
  if (running) throw Error('Training is already running')
  if (
    epochs !== undefined &&
    (!Number.isInteger(epochs) || epochs < 1 || epochs > 2000)
  )
    throw Error('Use 1 to 2000 epochs')
  const started = performance.now()
  const mine = (running = { stopped: false })
  let drawn = 0
  $('fit').textContent = 'Stop'
  $('fit').classList.add('running')
  $('notice').textContent = 'Training'
  delete $('notice').dataset.failed
  const tick = ({ share, read }) => {
    if (mine.stopped) throw Error('Stopped')
    const now = performance.now(),
      left = ((now - started) / share) * (1 - share)
    $('fit').style.setProperty('--done', share)
    $('notice').textContent =
      share < 0.05 ? 'Training' : `About ${Math.ceil(left / 1000)} s left`
    if (!read || now - drawn < 250) return
    drawn = now
    mark(read)
  }
  try {
    const result = await run(tick)
    const { plugin } = result
    mark(
      plugin.version === 4
        ? (phrase) => verdicts(plugin, phrase).at(-1)
        : (word) => classify(plugin, word),
    )
    const seconds = result.trainMs / 1000
    $('notice').textContent = `Trained in ${seconds.toFixed(1)} s`
    // From now on the label tells how long this machine takes.
    $('depth').querySelector(`[value=${depth}] small`).textContent =
      Math.ceil(seconds) + ' s'
    offer(plugin)
    return result
  } catch (e) {
    $('notice').textContent = e.message
    $('notice').dataset.failed = 'yes'
    throw e
  } finally {
    running = null
    $('fit').textContent = 'Train'
    $('fit').classList.remove('running')
    $('fit').style.removeProperty('--done')
  }
}
function checkName(name) {
  if (!/^[A-Za-z0-9_-]{1,48}$/.test(name) || builtIn.includes(name))
    throw Error(
      'Choose a unique plugin name using letters, digits, underscores or hyphens',
    )
}
hardware.then(({ backend, adapter }) => {
  $('device').textContent =
    backend === 'webgpu'
      ? 'WebGPU on ' +
        adapter.replace('apple', 'Apple').replace('metal-', 'Metal ')
      : adapter
  if (backend !== 'webgpu') {
    $('depth').hidden = true
  }
  $('fit').disabled = backend === 'unavailable'
})
function prepare(name, chosen, groups, { heads, depth }) {
  dataset = chosen
  $('preset').value = curatedFor(groups)?.id ?? ''
  showClasses(groups)
  $('name').value = name
  $('heads').value = String(heads)
  $('depth').value = depth
}
// A run with its own epoch count is a quick one unless a depth is named too.
const tier = (epochs) => (epochs === undefined ? 'standard' : 'fast')
async function train({
  name,
  compact = false,
  positiveText,
  negativeText,
  classes,
  style = 'highlight',
  heads = 64,
  epochs,
  depth = tier(epochs),
}) {
  checkName(name)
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
  const curated = curatedFor(groups)
  const validation =
    curated && Object.keys(groups).map((k) => curated.unseen[k])
  prepare(name, curated ?? { phrases: false }, groups, { heads, depth })
  $('effect').value = style
  const result = await session({ epochs, depth }, (tick) =>
    fit(
      { name, groups, style, heads, epochs, depth, syntax, validation },
      tick,
    ),
  )
  return summary(result, { heads, depth, compact })
}
function summary(result, { heads, depth, compact }) {
  const { plugin, losses, ...metrics } = result
  return {
    name: plugin.name,
    [plugin.version === 4 ? 'contextName' : 'pluginName']: plugin.name,
    heads,
    depth,
    initialLoss: losses[0],
    ...(compact ? metrics : result),
  }
}
async function trainContext({
  name,
  classes = Object.entries(scope.groups).map(([label, phrases]) => ({
    label,
    phrases,
  })),
  compact = false,
  heads = 32,
  epochs,
  depth = tier(epochs),
}) {
  checkName(name)
  const groups = {}
  for (const { label, phrases } of classes) {
    if (label in groups) throw Error('Use each class label once')
    if (!/^[A-Za-z][A-Za-z0-9 ]{0,15}$/.test(label))
      throw Error('Use class labels of 1 to 16 letters, digits and spaces')
    groups[label] = phrases
  }
  const labels = Object.keys(groups)
  if (labels[0] !== 'plain' || labels.length < 2)
    throw Error('Put plain first, then at least one flagged class')
  const curated = curatedFor(groups)
  prepare(name, curated ?? { phrases: true }, groups, { heads, depth })
  const result = await session({ epochs, depth }, (tick) =>
    fitContext(
      { name, groups, heads, epochs, depth, validation: curated?.unseen },
      tick,
    ),
  )
  return summary(result, { heads, depth, compact })
}
async function trainAndCompile() {
  const values = groupsNow()
  const labels = Object.keys(values).filter(
    (k) => values[k].trim() || !syntaxClasses.includes(k),
  )
  const options = {
    name: $('name').value,
    heads: +$('heads').value,
    depth: $('depth').value,
  }
  try {
    const { plugin } = dataset.phrases
      ? await trainContext({
          ...options,
          classes: labels.map((label) => ({ label, phrases: values[label] })),
        })
      : await train({
          ...options,
          style: $('effect').value,
          ...('positive' in values
            ? { positiveText: values.positive, negativeText: values.negative }
            : {
                classes: Object.fromEntries(labels.map((k) => [k, values[k]])),
              }),
        })
    if (dataset.sample && !dataset.phrases)
      $('codeshape').checked = 'plain' in values
    const trained = $('notice').textContent
    $('notice').textContent = trained + ', compiling the font'
    await compile(
      dataset.phrases
        ? { context: plugin }
        : { plugin, sample: flaggedWord(plugin) },
    )
    $('notice').textContent = trained + ', font ready'
  } catch (e) {
    announce(e)
  }
}
const flaggedWord = (model) =>
  questions.find(({ text }) => classify(model, text))?.text ?? model.name
$('fit').onclick = () => {
  if (running) running.stopped = true
  else trainAndCompile()
}
loadDataset(datasets[0].id)
editor.addEventListener('input', () => {
  texts[view] = editor.value
  edited[view] = true
  gauge()
})
function testText({ text, palette, ss01 }) {
  if (!text.trim())
    throw Error(
      'Provide a nonempty text sample, for example: If the API is ready, return false.',
    )
  if (!hbFont || $('copy').disabled)
    throw Error('Await geist_factory_compile_megafont before testing text.')
  write(text)
  edited[view] = true
  if (palette) $('palette').value = palette
  if (ss01 !== undefined) {
    useLine = ss01
    const toggle = $('sets').querySelector('ui-toggle')
    if (toggle) toggle.pressed = useLine
  }
  restyle()
  const { model, context } = build
  const labels = model?.classes || ['plain', 'positive']
  const words = [],
    annotations = []
  let cursor = true
  for (const line of text.split('\n')) {
    const buffer = new hb.Buffer()
    buffer.addText(line)
    buffer.guessSegmentProperties()
    hb.shape(hbFont, buffer, features())
    const glyphs = buffer.getGlyphInfos()
    const map = new Map(),
      drawn = new Map()
    for (const { cluster, codepoint } of glyphs) {
      if (!map.has(cluster)) {
        map.set(cluster, codepoint)
        continue
      }
      const mark = build.annotations[codepoint]
      if (!mark) continue
      const key = cluster + mark.plugin + mark.kind
      if (!drawn.has(key))
        drawn.set(key, {
          ...mark,
          anchor: line.slice(cluster).match(/^\w+|^./)[0],
          parts: [],
        })
      drawn.get(key).parts.push(mark.text)
    }
    // Results chain from right to left, so their last digit comes first.
    for (const { parts, ...mark } of drawn.values())
      annotations.push({
        ...mark,
        text:
          mark.kind === 'sprite'
            ? parts.join(', ')
            : (mark.kind === 'result' ? parts.reverse() : parts).join(''),
      })
    cursor &&=
      map.size === line.length && [...map.keys()].every((c, i) => c === i)
    const scopes = context && readScopes(context, line)
    for (const m of line.matchAll(/[A-Za-z]+/g)) {
      const word = m[0],
        ids = Array.from(word, (_, i) => map.get(m.index + i)).map(
          (g) => build.bold[g] ?? g,
        )
      const styled = (forms) =>
        Object.keys(forms).find((k) =>
          ids.every((g, i) => g === forms[k][word[i]]),
        ) || 'plain'
      const inContext = styled(build.contextGlyphs)
      const sentence = context && {
        predicted: scopes.get(m.index) ?? 'hidden',
        rendered: inContext,
      }
      const predicted = model ? labels[classify(model, word)] : null
      const rendered = styled(build.glyphs)
      const overridden =
        rendered === 'plain' &&
        ids.some((g, i) => g !== hbFont.nominalGlyph(word.charCodeAt(i)))
      words.push({
        word,
        predicted,
        rendered: overridden ? 'earlier plugin' : rendered,
        ...(sentence && { sentence }),
        verified:
          sentence && sentence.predicted !== 'hidden'
            ? sentence.predicted === sentence.rendered &&
              (overridden || !model || predicted === rendered)
            : overridden || !model
              ? null
              : predicted === rendered,
        glyphs: ids,
      })
    }
  }
  return {
    words,
    annotations,
    cursorPreserved: cursor,
    harfbuzz: hb.versionString(),
    palette: $('palette').value,
    ss01: useLine,
    verified: cursor && words.every((w) => w.verified !== false),
  }
}
// Follow the same resets as the font. A spoiler hides its text from the network.
function readScopes(model, line) {
  const open = $('spoilers').checked
    ? line.replace(/\|\|.+?\|\|/g, (hidden) => ' '.repeat(hidden.length))
    : line
  const found = new Map()
  for (const clause of open.matchAll(/[^.,;:!?]+/g)) {
    const spans = [...clause[0].matchAll(/[A-Za-z]+/g)]
    verdicts(
      model,
      spans.map(([word]) => word.toLowerCase()),
    ).forEach((k, i) =>
      found.set(clause.index + spans[i].index, model.classes[k]),
    )
  }
  return found
}
register(builtIn, {
  list_plugins: async () => {
    const { backend, adapter } = await hardware
    return {
      plugins: builtIn,
      trained: [...models.keys()],
      offlineReady: $('offline').dataset.ready === 'yes',
      activeMix: [
        ...mix(),
        ...['word', 'sentence']
          .map(active)
          .filter(Boolean)
          .map(({ name }) => name),
      ],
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
  train_context: trainContext,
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

// Links such as /?preset=codeshape-neural open a ready-made setup. The copied
// link holds your own setup in the same shape, as base64url JSON.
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
  vm: { mix: machines, sentence: true, text: scope.sample, size: 34 },
  bionic: {
    mix: ['bionic', 'codeshape', 'neural_slop'],
    text: 'Bold openings guide the eye.\nEach word starts bold, however\nlong it is. If API usage is 95%,\nskip the hyperalignment.',
  },
  tokens: {
    mix: ['tokens'],
    text: 'supercalifragilistic\nEvery word splits into pieces.\nTokenization of 1234567',
  },
}
// A copied link also carries these controls, the mix, the text and its size.
// A trained word list reopens only from a curated dataset, by training again.
const carried = {
  base: 'base',
  style: 'style',
  words: 'words',
  rewrites: 'rewrite-lines',
  corrections: 'typo-lines',
}
const defaults = Object.fromEntries(
  Object.entries(carried).map(([key, id]) => [key, $(id).value]),
)
function presetLink() {
  const state = { mix: mix(), text: texts[view], size: sizes[view] }
  for (const slot of ['sentence', 'chips'])
    if ($(slot).checked) state[slot] = true
  const curated = view === 'train' && curatedFor(groupsNow())
  if (curated) state.dataset = curated.id
  for (const [key, id] of Object.entries(carried))
    if ($(id).value !== defaults[key]) state[key] = $(id).value
  const link = new URL(location.pathname, location.origin)
  link.searchParams.set(
    'preset',
    new TextEncoder()
      .encode(JSON.stringify(state))
      .toBase64({ alphabet: 'base64url', omitPadding: true }),
  )
  return link.href
}
// A link that does not decode opens the default setup, as an unknown name does.
function unpacked(link) {
  try {
    const state = JSON.parse(
      new TextDecoder().decode(
        Uint8Array.fromBase64(link, { alphabet: 'base64url' }),
      ),
    )
    if (!Array.isArray(state.mix)) return null
    const preset = {
      mix: builtIn.filter((key) => state.mix.includes(key)),
      sentence: state.sentence === true,
      chips: state.chips === true,
      size: Math.min(96, Math.max(16, Math.round(state.size))) || undefined,
    }
    for (const key of ['text', ...Object.keys(carried)])
      if (typeof state[key] === 'string') preset[key] = state[key]
    if (datasets.some(({ id }) => id === state.dataset))
      preset.dataset = state.dataset
    return preset
  } catch {
    return null
  }
}
// A segmented control takes only a choice it shows, so a custom base font,
// which stays on the machine that loaded it, opens as the default.
const offered = (id, value) =>
  typeof value === 'string' &&
  (!$(id).matches('ui-segmented-control') ||
    [...$(id).children].some(
      (item) => !item.hidden && item.getAttribute('value') === value,
    ))
async function openPreset() {
  const requested = new URLSearchParams(location.search).get('preset')
  const preset = Object.hasOwn(presets, requested)
    ? presets[requested]
    : requested && unpacked(requested)
  if (preset) {
    show(preset.dataset ? 'train' : 'studio')
    if (preset.size) resize(preset.size)
    if (preset.mix)
      for (const key of builtIn) $(key).checked = preset.mix.includes(key)
    $('sentence').checked = !!preset.sentence
    $('chips').checked = !!preset.chips
    for (const [key, id] of Object.entries(carried))
      if (offered(id, preset[key])) $(id).value = preset[key]
    if (preset.dataset) {
      loadDataset(preset.dataset)
      if ((await hardware).backend !== 'unavailable') await trainAndCompile()
    }
    if (preset.text) write(preset.text)
  }
  if (!build) await compile()
}
openPreset().catch(announce)

// The Train tab shows the same two runs afterwards.
async function retrain() {
  const { train: corpus, style } = datasets.find(({ id }) => id === 'corporate')
  const quick = { heads: 32, depth: 'fast' }
  const jargon = await train({
    name: 'jargon',
    positiveText: corpus.positive,
    negativeText: corpus.negative,
    style,
    ...quick,
  })
  const memory = await trainContext({ name: 'scope', ...quick })
  const ms = jargon.trainMs + memory.trainMs
  return {
    trained: { jargon: jargon.plugin, scope: memory.plugin },
    summary: {
      trainMs: ms,
      jargon: `${jargon.correct}/${jargon.validationCount}`,
      scope: `${memory.correct}/${memory.validationCount}`,
      text: `trained in ${(ms / 1000).toFixed(1)} s, unseen accuracy ${percent(jargon.unseenAccuracy)} and ${percent(memory.unseenAccuracy)}`,
    },
  }
}
const wallReady = hangWall($('wall'), { compileFont, retrain })

Promise.all([offlineReady, wallReady]).then(
  () => {
    $('offline').dataset.ready = 'yes'
    const since = performance.now()
    let requests = 0
    const update = () => {
      $('offline').textContent = navigator.onLine
        ? 'Works offline'
        : `Offline, ${requests} requests`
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
    $('offline').textContent = 'Not saved for offline use'
    announce(e)
  },
)
