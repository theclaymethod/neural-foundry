const cacheReady = (async () => {
  if (!navigator.serviceWorker) throw Error('Offline cache unavailable')
  // The wider scope keeps a mount reachable offline without its trailing slash.
  // It needs a Service-Worker-Allowed header, so plain hosts use the default.
  const scope = new URL('.', location).pathname.replace(/(.)\/$/, '$1')
  await navigator.serviceWorker
    .register('./sw.js', { scope })
    .catch(() => navigator.serviceWorker.register('./sw.js'))
  await navigator.serviceWorker.ready
  if (!navigator.serviceWorker.controller)
    await new Promise((resolve) =>
      navigator.serviceWorker.addEventListener('controllerchange', resolve, {
        once: true,
      }),
    )
})()
await cacheReady.catch(() => {})
const worker = new Worker('./worker.js')
const pending = new Map()
let serial = 0
export const initialized = new Promise((resolve, reject) => {
  function failed(error) {
    reject(error)
    for (const job of pending.values()) job.reject(error)
    pending.clear()
  }
  worker.onerror = (e) => failed(Error(e.message))
  worker.onmessage = ({ data }) => {
    if (data.ready) return resolve()
    if (data.fatal) return failed(Error(data.fatal))
    const job = pending.get(data.id)
    pending.delete(data.id)
    if (data.error) job.reject(Error(data.error.trim().split('\n').at(-1)))
    else job.resolve(data.build)
  }
})
export const offlineReady = Promise.all([cacheReady, initialized])
export async function compileFont(config) {
  await initialized
  return new Promise((resolve, reject) => {
    const id = ++serial
    pending.set(id, { resolve, reject })
    worker.postMessage({ id, config })
  })
}
