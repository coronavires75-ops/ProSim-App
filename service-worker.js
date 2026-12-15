const CACHE_NAME = 'prosim-shell-v8';
const APP_SHELL = ['/', '/manifest.webmanifest', '/static/presets_all.js', '/static/symbols.js', '/static/schematic_pro.js', '/static/isis_theme.js', '/static/scope.js', '/static/instruments.js', '/static/editor.js', '/static/sketch_ui.js', '/static/proteus_ultra.js', '/static/vsm_engines.js', '/static/lecture_circuits.js', '/static/app_icon.png'];
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(APP_SHELL)));
  self.skipWaiting();
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (url.pathname === '/simulate') return;
  event.respondWith(fetch(event.request).then(response => {
    if (response.ok) {
      const copy = response.clone();
      caches.open(CACHE_NAME).then(cache => cache.put(event.request, copy));
    }
    return response;
  }).catch(() => caches.match(event.request).then(cached => cached || caches.match('/'))));
});
