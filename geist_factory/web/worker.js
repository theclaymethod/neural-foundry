importScripts('./pyodide.js')

async function initialize() {
  const bytes = async (path) =>
    new Uint8Array(await (await fetch(path)).arrayBuffer())
  const [py, codec, archive, sans, mono] = await Promise.all([
    loadPyodide({ indexURL: new URL('.', location).href }),
    import('./woff2.js'),
    bytes('./compiler.zip'),
    bytes('./sans.ttf'),
    bytes('./mono.ttf'),
  ])
  py.unpackArchive(archive, 'zip')
  py.FS.writeFile('geist_factory/assets/geist.ttf', sans)
  py.FS.writeFile('geist_factory/assets/geistmono.ttf', mono)
  const render = py.runPython(
    'from geist_factory.browser import render\nrender',
  )
  return async ({ font, ...options }) => {
    const start = performance.now()
    if (font) {
      const data = Uint8Array.from(atob(font), (c) => c.charCodeAt(0))
      const kind = String.fromCharCode(...data.subarray(0, 4))
      if (!['wOF2', 'OTTO', '\x00\x01\x00\x00'].includes(kind))
        throw Error('Choose a valid TTF, OTF or WOFF2 base.')
      py.FS.writeFile(
        'custom.font',
        kind === 'wOF2' ? await codec.decompress(data) : data,
      )
    }
    let meta
    try {
      meta = JSON.parse(render(JSON.stringify(options)))
    } finally {
      if (font) py.FS.unlink('custom.font')
    }
    const ttf = py.FS.readFile('geist-mega.ttf')
    const woff2 = await codec.compress(ttf)
    return {
      ...meta,
      fonts: { ttf, woff2 },
      woff2: woff2.length,
      compileMs: Math.round(performance.now() - start),
    }
  }
}
const initialized = initialize()
initialized.then(
  () => postMessage({ ready: true }),
  (e) => postMessage({ fatal: e.message }),
)
let queue = Promise.resolve()
onmessage = ({ data: { id, config } }) => {
  queue = queue.then(async () => {
    try {
      const build = await (await initialized)(config)
      postMessage({ id, build }, [
        build.fonts.ttf.buffer,
        build.fonts.woff2.buffer,
      ])
    } catch (e) {
      postMessage({ id, error: e.message || String(e) })
    }
  })
}
