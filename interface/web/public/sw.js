// Service worker minimal : garde l'interface (HTML, JS, CSS, polices) pour l'ouvrir même quand le PC ne répond pas ;
// les données (/api) viennent toujours du PC.
const CACHE = 'studio-v1'
self.addEventListener('install', (e) => { self.skipWaiting() })
self.addEventListener('activate', (e) => { e.waitUntil(self.clients.claim()) })
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.pathname.startsWith('/api/')) return
  e.respondWith(
    fetch(e.request).then((r) => {
      const copie = r.clone()
      caches.open(CACHE).then((c) => c.put(e.request.mode === 'navigate' ? '/' : e.request, copie))
      return r
    }).catch(() => caches.match(e.request.mode === 'navigate' ? '/' : e.request))
  )
})
