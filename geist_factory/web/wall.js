// The wall itself needs no script. This adds typing demos, downloads and a
// rebuild on the visitor's own GPU around the same scriptless markup.
const FAMILY = 'Neural Foundry Showcase'
const SETS = ['codeshape', 'tokens', 'bionic', 'jargon']
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const bytesOf = async (path) =>
  new Uint8Array(await (await fetch(path)).arrayBuffer())
const kib = (bytes) => (bytes.length / 1024).toFixed(1) + ' KiB'

function save(data, name, type) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([data], { type }))
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10000)
}
function toolbar(parent, entries) {
  const bar = document.createElement('div')
  bar.className = 'actions'
  const status = document.createElement('output')
  for (const [text, run] of entries) {
    const button = document.createElement('button')
    button.type = 'button'
    button.textContent = text
    button.onclick = async () => {
      button.disabled = true
      try {
        await run(status, button)
      } catch (e) {
        status.textContent = e.message
      } finally {
        button.disabled = false
      }
    }
    bar.append(button)
  }
  bar.append(status)
  parent.append(bar)
  return status
}

export async function hangWall(host, { compileFont, retrain }) {
  const [source, css] = await Promise.all(
    ['./wall.html', './wall.css'].map(async (path) =>
      (await fetch(path)).text(),
    ),
  )
  const wall = new DOMParser()
    .parseFromString(source, 'text/html')
    .querySelector('.wall')
  let fontBytes = bytesOf('./showcase.woff2')
  // Chrome can ask for a stylesheet font again, so the page keeps its own copy.
  let copies = 0
  async function wear(bytes) {
    const family = `${FAMILY} ${++copies}`
    document.fonts.add(await new FontFace(family, bytes).load())
    wall.style.setProperty('--face', `'${family}'`)
  }
  await wear(await fontBytes)
  host.append(document.adoptNode(wall))
  const exhibits = [...wall.querySelectorAll('.exhibit')]
  const field = (exhibit) => exhibit.querySelector('.type')
  const original = new Map(exhibits.map((x) => [x, field(x).value]))
  let models = Promise.all(
    ['scope', 'jargon'].map(async (name) => [
      name,
      await (await fetch(`./${name}.json`)).json(),
    ]),
  ).then(Object.fromEntries)

  let turn = 0
  const stop = () => turn++
  for (const event of ['beforeinput', 'pointerdown'])
    wall.addEventListener(event, (e) => {
      if (e.target.matches('.type')) stop()
    })
  async function type(exhibit) {
    const mine = ++turn
    const box = field(exhibit)
    const takes = exhibit.dataset.takes?.split(' ')
    const frames = []
    if (takes) {
      const line = original.get(exhibit)
      for (const take of takes)
        for (let i = 1; i <= take.length; i++)
          frames.push([
            line.replace(/^rule\d+/, 'rule' + take.slice(0, i)),
            i === take.length ? 1400 : 160,
          ])
    } else {
      const text = exhibit.dataset.play ?? original.get(exhibit)
      const start = exhibit.dataset.play ? text.indexOf(' ') + 1 : 1
      for (let i = start; i <= text.length; i++)
        frames.push([text.slice(0, i), exhibit.dataset.play ? 170 : 55])
    }
    for (const [text, delay] of frames) {
      if (turn !== mine) return false
      box.value = text
      await pause(delay)
    }
    return true
  }
  async function compile(mix, wanted, optional = []) {
    const trained = await models
    return compileFont({
      base: 'sans',
      mix,
      words: [],
      style: 'redline',
      chips: true,
      optional,
      ...(wanted.includes('jargon') ? { plugin: trained.jargon } : {}),
      ...(wanted.includes('scope') ? { context: trained.scope } : {}),
    })
  }
  const listed = (value) => (value ? value.split(' ') : [])
  for (const exhibit of exhibits) {
    const { mix, models: wanted } = exhibit.dataset
    const name = [...listed(mix), ...listed(wanted)].join('-')
    toolbar(exhibit.querySelector('.placard'), [
      ['Type it', () => type(exhibit)],
      [
        'Get font',
        async (status) => {
          status.textContent = 'Compiling'
          const { fonts } = await compile(listed(mix), listed(wanted))
          status.textContent = kib(fonts.woff2)
          save(fonts.woff2, `${name}.woff2`, 'font/woff2')
        },
      ],
    ])
  }

  const opening = wall.querySelector('.opening')
  const status = toolbar(opening, [
    [
      'Play the tour',
      async () => {
        const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
        for (const exhibit of exhibits) {
          exhibit.scrollIntoView({
            behavior: calm ? 'auto' : 'smooth',
            block: 'center',
          })
          await pause(calm ? 100 : 700)
          if (!(await type(exhibit))) return
          await pause(1200)
        }
      },
    ],
    [
      'Download WOFF2',
      async () =>
        save(await fontBytes, 'neural-foundry-showcase.woff2', 'font/woff2'),
    ],
  ])
  const advanced = document.createElement('details')
  advanced.className = 'advanced'
  advanced.innerHTML = '<summary>Advanced</summary>'
  opening.append(advanced)
  toolbar(advanced, [
    [
      'Save this page without scripts',
      async () => {
        const page = new DOMParser().parseFromString(source, 'text/html')
        page.querySelectorAll('.type').forEach((box, i) => {
          box.textContent = field(exhibits[i]).value
        })
        const style = page.createElement('style')
        const data = (await fontBytes).toBase64
          ? (await fontBytes).toBase64()
          : btoa(
              Array.from(await fontBytes, (b) => String.fromCharCode(b)).join(
                '',
              ),
            )
        style.textContent = css.replace(
          './showcase.woff2',
          'data:font/woff2;base64,' + data,
        )
        page.querySelector('link').replaceWith(style)
        save(
          '<!doctype html>\n' + page.documentElement.outerHTML,
          'neural-foundry-showcase.html',
          'text/html',
        )
      },
    ],
    [
      'Retrain and rebuild here',
      async (status) => {
        const started = performance.now()
        status.textContent = 'Training two networks'
        const { trained, summary } = await retrain()
        models = Promise.resolve(trained)
        status.textContent = 'Compiling one font'
        const mixes = exhibits.flatMap(({ dataset }) => listed(dataset.mix))
        const { fonts, lookups, compileMs } = await compile(
          mixes,
          ['scope', 'jargon'],
          SETS,
        )
        await wear(fonts.woff2)
        fontBytes = Promise.resolve(fonts.woff2)
        wall.dataset.rebuilt = JSON.stringify({
          ...summary,
          lookups,
          compileMs,
          woff2: fonts.woff2.length,
          totalMs: Math.round(performance.now() - started),
        })
        status.textContent = `${kib(fonts.woff2)}, ${lookups} lookups, ${summary.text}, compiled in ${(compileMs / 1000).toFixed(1)} s`
      },
    ],
  ])
  await models
  status.textContent = kib(await fontBytes)
}
