// CACHE and FILES are supplied by the static snapshot at startup.
self.addEventListener('install', (event) =>
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE)
      await cache.addAll(FILES)
      await self.skipWaiting()
    })(),
  ),
)
self.addEventListener('activate', (event) =>
  event.waitUntil(
    (async () => {
      await Promise.all(
        (await caches.keys())
          .filter((k) => /^geist-(factory|foundry)-/.test(k) && k !== CACHE)
          .map((k) => caches.delete(k)),
      )
      await self.clients.claim()
    })(),
  ),
)
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url)
  if (url.origin !== location.origin || event.request.method !== 'GET') return
  event.respondWith(
    (async () => {
      const cached = await (await caches.open(CACHE)).match(url.pathname)
      return cached || new Response('Unknown local asset', { status: 404 })
    })(),
  )
})
