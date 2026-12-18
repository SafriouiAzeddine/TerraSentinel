/**
 * PWA registration + offline indicator.
 *
 * Registers /sw.js (root scope) so the app shell, My Storm Plan and the
 * emergency checklist page work with no internet, and shows the
 * "Offline — showing saved plan" badge whenever the connection drops.
 */
(function () {
  function updateOfflineBadge() {
    const badge = document.getElementById('offline-badge');
    if (badge) badge.style.display = navigator.onLine ? 'none' : 'inline-block';
  }

  window.addEventListener('online', updateOfflineBadge);
  window.addEventListener('offline', updateOfflineBadge);
  document.addEventListener('DOMContentLoaded', updateOfflineBadge);

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
        // Offline support is a progressive enhancement; the site still
        // works normally without it.
      });
    });
  }
})();
