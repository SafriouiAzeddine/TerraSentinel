/**
 * ClimaGuard USA — Base Leaflet Map (USA-Only Vector Canvas)
 *
 * Uses US Census / ClimaGuard state, county, and city polygons on a plain
 * dashboard-palette background with no world tile layer, so no other country
 * is ever visible and offline mode works with cached state shapes.
 */
window.ClimaGuardBaseMap = (function () {
  let map = null;

  const CONUS_BOUNDS = [
    [24.4, -125.0],
    [49.4, -66.9],
  ];
  const ALASKA_BOUNDS = [
    [51.2, -179.1],
    [71.4, -129.9],
  ];
  const HAWAII_BOUNDS = [
    [18.9, -160.3],
    [22.3, -154.8],
  ];
  const US_MAX_BOUNDS = [
    [15.0, -179.9],
    [73.0, -64.0],
  ];

  function fitBoundsSafe(bounds) {
    if (!map) return;
    map.fitBounds(bounds, { padding: [12, 12], animate: true });
  }

  function init() {
    if (map) return map;

    const container = document.getElementById('us-map');
    if (!container || !window.L) return null;
    if (container._leaflet_id) return null;

    // Ensure any legacy tile error banner stays hidden (no external tiles used).
    const banner = document.getElementById('map-tile-error-banner');
    if (banner) banner.style.display = 'none';

    map = L.map(container, {
      center: [38.8, -96.5],
      zoom: 4,
      minZoom: 3,
      maxZoom: 18,
      maxBounds: US_MAX_BOUNDS,
      maxBoundsViscosity: 0.85,
      preferCanvas: true,
      zoomControl: true,
      attributionControl: true,
    });

    if (map.attributionControl) {
      map.attributionControl.setPrefix('US Census TIGER / ClimaGuard USA');
    }

    fitBoundsSafe(CONUS_BOUNDS);

    const akBtn = document.getElementById('btn-map-fit-ak');
    const hiBtn = document.getElementById('btn-map-fit-hi');
    if (akBtn) akBtn.addEventListener('click', () => fitBoundsSafe(ALASKA_BOUNDS));
    if (hiBtn) hiBtn.addEventListener('click', () => fitBoundsSafe(HAWAII_BOUNDS));

    return map;
  }

  return {
    init,
    getMap: () => map,
    getActiveProvider: () => 'US Vector Polygons (No World Tiles)',
    resetView: () => fitBoundsSafe(CONUS_BOUNDS),
    fitAlaska: () => fitBoundsSafe(ALASKA_BOUNDS),
    fitHawaii: () => fitBoundsSafe(HAWAII_BOUNDS),
    retry: () => {},
  };
})();
