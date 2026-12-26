/**
 * TerraSentinel service worker (served from /sw.js, root scope).
 *
 * Strategy, kept deliberately simple:
 * - App shell (page, CSS, JS, icons, offline checklist): cached on install,
 *   so the dashboard and My Next Plan open with no internet. The last
 *   generated plan itself lives in localStorage (see storm-plan.js).
 * - Page navigations: network first, fall back to the cached shell, then
 *   to the offline emergency checklist.
 * - Same-origin static files: cache first, refresh in the background.
 * - API calls: network only. Live alerts/forecasts must never be served
 *   stale as if they were current; the UI falls back to the saved plan
 *   and says so.
 */
const CACHE_NAME = 'terrasentinel-v20';

const APP_SHELL = [
  '/',
  '/offline/',
  '/manifest.webmanifest',
  '/api/geospatial/states/',
  '/static/css/climaguard.css?v=20',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
  '/static/js/config/category-colors.js?v=20',
  '/static/js/filters/global-filters.js?v=20',
  '/static/js/maps/base-map.js?v=20',
  '/static/js/maps/state-boundaries.js?v=20',
  '/static/js/maps/county-boundaries.js?v=20',
  '/static/js/maps/city-boundaries.js?v=20',
  '/static/js/maps/boundary-manager.js?v=20',
  '/static/js/maps/map-filters.js?v=20',
  '/static/js/charts/dashboard-charts.js?v=20',
  '/static/js/predictions/seven-day.js?v=20',
  '/static/js/dashboard/app.js?v=20',
  '/static/js/alerts/winter-alerts.js?v=20',
  '/static/js/vendor/qrcode.min.js',
  '/static/js/storm-plan/storm-plan.js?v=20',
  '/static/js/community-alerts/community-alerts.js?v=20',
  '/static/js/pwa/register.js?v=20',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      // Cache each file individually so one failure cannot block install.
      Promise.all(APP_SHELL.map((url) => cache.add(url).catch(() => null)))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);

  // Cache static US state GeoJSON shapes for offline map rendering; all other APIs are network-only.
  if (url.pathname === '/api/geospatial/states/') {
    event.respondWith(
      caches.match(request).then((cached) => {
        const network = fetch(request)
          .then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
            }
            return response;
          })
          .catch(() => cached);
        return cached || network;
      })
    );
    return;
  }

  // API: network only (see header comment).
  if (url.pathname.startsWith('/api/')) return;

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok && !response.redirected) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put('/', copy));
          }
          return response;
        })
        .catch(() => caches.match('/').then((cached) => cached || caches.match('/offline/')))
    );
    return;
  }

  if (url.origin === self.location.origin) {
    // Network-first for HTML/JS/CSS so UI & navigation updates are never hidden by stale cache.
    if (url.pathname.endsWith('.js') || url.pathname.endsWith('.css')) {
      event.respondWith(
        fetch(request)
          .then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
            }
            return response;
          })
          .catch(() => caches.match(request))
      );
      return;
    }

    event.respondWith(
      caches.match(request).then((cached) => {
        const network = fetch(request)
          .then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
            }
            return response;
          })
          .catch(() => cached);
        return cached || network;
      })
    );
  }
  // Cross-origin (Leaflet/Chart.js CDN, map tiles): straight to network.
});
