/**
 * ClimaGuard USA — Base Leaflet Map
 *
 * Features:
 * - API-key-free Esri and USGS tile providers.
 * - Automatic provider fallback.
 * - Duplicate initialization protection.
 * - Failed tile handling.
 * - Manual retry.
 * - Clean error notification.
 * - Preserves existing Leaflet overlays.
 */

window.ClimaGuardBaseMap = (function () {

    let map = null;
    let baseLayer = null;

    let activeProvider = null;
    let providerIndex = 0;

    let tileErrorCount = 0;
    let tileLoadCount = 0;

    let fallbackInProgress = false;
    let retryAttempts = 0;

    const MAX_TILE_ERRORS = 5;
    const MAX_PROVIDER_RETRIES = 2;

    const DEFAULT_CENTER = [38.8, -96.5];
    const DEFAULT_ZOOM = 4;

    const TRANSPARENT_TILE =
        'data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=';

    // --------------------------------------------------
    // TILE PROVIDERS
    // --------------------------------------------------

    const TILE_PROVIDERS = [

        {
            name: 'Esri World Topographic',

            url:
                'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',

            attribution:
                'Tiles &copy; Esri, USGS, NOAA',

            maxZoom: 18
        },

        {
            name: 'USGS National Map',

            url:
                'https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}',

            attribution:
                'Tiles courtesy of the U.S. Geological Survey',

            maxZoom: 16
        }

    ];


    // --------------------------------------------------
    // ERROR UI
    // --------------------------------------------------

    function showTileError(show, message) {

        const banner = document.getElementById(
            'map-tile-error-banner'
        );

        if (!banner) return;

        banner.style.display = show ? 'flex' : 'none';

        banner.style.alignItems = 'center';

        const messageElement = banner.querySelector(
            '.map-tile-error-message'
        );

        if (messageElement && message) {
            messageElement.textContent = message;
        }
    }


    // --------------------------------------------------
    // CREATE TILE LAYER
    // --------------------------------------------------

    function createTileLayer(provider) {

        tileErrorCount = 0;
        tileLoadCount = 0;

        const layer = L.tileLayer(provider.url, {

            attribution: provider.attribution,

            maxZoom: provider.maxZoom,

            minZoom: 3,

            keepBuffer: 2,

            updateWhenIdle: true,

            updateWhenZooming: false,

            errorTileUrl: TRANSPARENT_TILE,

            crossOrigin: false,

            detectRetina: false

        });


        // Track successfully loaded tiles.

        layer.on('tileload', function () {

            tileLoadCount++;

        });


        // Track failed tiles.

        layer.on('tileerror', function () {

            tileErrorCount++;

            console.warn(
                `[ClimaGuard] Tile error from ${provider.name}`,
                {
                    errors: tileErrorCount,
                    loaded: tileLoadCount
                }
            );

            if (tileErrorCount >= MAX_TILE_ERRORS) {

                handleProviderFailure();

            }

        });


        return layer;

    }


    // --------------------------------------------------
    // PROVIDER SWITCHING
    // --------------------------------------------------

    function switchProvider() {

        if (fallbackInProgress) return;

        fallbackInProgress = true;

        console.warn(
            '[ClimaGuard] Switching map tile provider...'
        );

        if (baseLayer && map.hasLayer(baseLayer)) {

            map.removeLayer(baseLayer);

        }

        providerIndex++;

        // No more providers available.

        if (providerIndex >= TILE_PROVIDERS.length) {

            providerIndex = 0;

            retryAttempts++;

            if (retryAttempts > MAX_PROVIDER_RETRIES) {

                showTileError(
                    true,
                    'Unable to load map tiles. Please check your internet connection and retry.'
                );

                fallbackInProgress = false;

                return;

            }

        }

        loadProvider(providerIndex);

    }


    // --------------------------------------------------
    // HANDLE PROVIDER FAILURE
    // --------------------------------------------------

    function handleProviderFailure() {

        if (fallbackInProgress) return;

        console.error(
            '[ClimaGuard] Current tile provider is failing.'
        );

        switchProvider();

    }


    // --------------------------------------------------
    // LOAD PROVIDER
    // --------------------------------------------------

    function loadProvider(index) {

        const provider = TILE_PROVIDERS[index];

        if (!provider || !map) {

            fallbackInProgress = false;

            return;

        }

        activeProvider = provider;

        providerIndex = index;

        tileErrorCount = 0;
        tileLoadCount = 0;

        showTileError(false);

        console.info(
            `[ClimaGuard] Loading ${provider.name}`
        );

        baseLayer = createTileLayer(provider);

        baseLayer.addTo(map);

        baseLayer.once('load', function () {

            // A successful tile load confirms that
            // the provider is responding.

            if (tileLoadCount > 0) {

                retryAttempts = 0;

                showTileError(false);

                console.info(
                    `[ClimaGuard] ${provider.name} loaded successfully.`
                );

            }

            fallbackInProgress = false;

        });

        // Allow time for initial tiles to load.

        setTimeout(function () {

            if (!baseLayer || !map.hasLayer(baseLayer)) {
                return;
            }

            if (tileLoadCount === 0 && tileErrorCount > 0) {

                handleProviderFailure();

            } else {

                fallbackInProgress = false;

            }

        }, 12000);

    }


    // --------------------------------------------------
    // INITIALIZE MAP
    // --------------------------------------------------

    function init() {

        // Prevent duplicate initialization.

        if (map) {

            return map;

        }

        const container = document.getElementById('us-map');

        if (!container) {

            console.error(
                '[ClimaGuard] Map container #us-map not found.'
            );

            return null;

        }

        if (!window.L) {

            console.error(
                '[ClimaGuard] Leaflet is not loaded.'
            );

            return null;

        }

        // Prevent duplicate Leaflet instances.

        if (container._leaflet_id) {

            console.warn(
                '[ClimaGuard] Map container already has a Leaflet instance.'
            );

            return null;

        }


        map = L.map(container, {

            center: DEFAULT_CENTER,

            zoom: DEFAULT_ZOOM,

            minZoom: 3,

            maxZoom: 18,

            preferCanvas: true,

            zoomControl: true,

            attributionControl: true

        });


        // Load the first provider.

        loadProvider(0);


        // --------------------------------------------------
        // MANUAL RETRY BUTTON
        // --------------------------------------------------

        const retryBtn = document.getElementById(
            'btn-retry-map-tiles'
        );

        if (retryBtn) {

            retryBtn.addEventListener('click', function () {

                console.info(
                    '[ClimaGuard] Manual map retry requested.'
                );

                retryAttempts = 0;

                providerIndex =
                    (providerIndex + 1) % TILE_PROVIDERS.length;

                fallbackInProgress = false;

                if (baseLayer && map.hasLayer(baseLayer)) {

                    map.removeLayer(baseLayer);

                }

                loadProvider(providerIndex);

            });

        }


        return map;

    }


    // --------------------------------------------------
    // PUBLIC API
    // --------------------------------------------------

    return {

        init: init,

        getMap: function () {

            return map;

        },

        getActiveProvider: function () {

            return activeProvider
                ? activeProvider.name
                : null;

        },

        resetView: function () {

            if (map) {

                map.setView(
                    DEFAULT_CENTER,
                    DEFAULT_ZOOM
                );

            }

        },

        retry: function () {

            if (!map) return;

            retryAttempts = 0;

            fallbackInProgress = false;

            if (baseLayer) {

                map.removeLayer(baseLayer);

            }

            loadProvider(providerIndex);

        }

    };

})();