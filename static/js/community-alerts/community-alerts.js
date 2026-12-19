/**
 * ClimaGuard Community Alerts — Waze-style real-time hazard reporting & map layer.
 *
 * Features:
 * - Official Climate Data / Community Reports / Combined View switcher
 * - Colored Waze-style markers (Yellow=Low, Orange=Moderate, Red=High)
 * - Localized impact ring or real road_geojson highlight (never colors whole state)
 * - Inline confirmations: Still Happening, No Longer Happening, Not Accurate
 * - Report a Hazard modal with GPS, mini Leaflet picker, Nominatim search, media preview & progress
 * - Near-real-time periodic polling (30s, pauses when tab hidden)
 */
window.ClimaGuardCommunityAlerts = (function () {
  const SEVERITY_COLORS = {
    low: '#EAB308',
    moderate: '#F97316',
    high: '#DC2626',
  };
  const HAZARD_ICONS = {
    earthquake: '🌎',
    flood: '💧',
    storm: '⛈',
    heavy_rainfall: '🌧',
    heavy_snowfall: '❄',
    other: '⚠',
  };
  const POLL_INTERVAL_MS = 30000;

  let mainMap = null;
  let reportLayerGroup = null;
  let dataSourceMode = 'combined'; // 'official' | 'community' | 'combined'
  let reportsById = {};
  let markersById = {};
  let pickerMap = null;
  let pickerMarker = null;
  let selectedFiles = [];
  let pollTimer = null;

  function esc(val) {
    const d = document.createElement('div');
    d.textContent = val == null ? '' : String(val);
    return d.innerHTML;
  }

  function getCookie(name) {
    const m = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
    return m ? decodeURIComponent(m[2]) : '';
  }

  function formatRelative(iso) {
    if (!iso) return '';
    const diff = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
    if (diff < 60) return `${diff}s ago`;
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    return `${Math.floor(diff / 86400)}d ago`;
  }

  function getCommunityLayerGroup() {
    if (!mainMap && window.ClimaGuardBaseMap) {
      mainMap = window.ClimaGuardBaseMap.getMap();
    }
    if (!mainMap) return null;
    if (!reportLayerGroup) {
      reportLayerGroup = L.layerGroup().addTo(mainMap);
    }
    return reportLayerGroup;
  }

  function applyDataSourceMode(mode) {
    dataSourceMode = mode || 'combined';
    document.querySelectorAll('.cg-source-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.sourceMode === dataSourceMode);
    });

    const showOfficial = dataSourceMode === 'official' || dataSourceMode === 'combined';
    const showCommunity = dataSourceMode === 'community' || dataSourceMode === 'combined';

    if (window.ClimaGuardStateLayer && mainMap) {
      window.ClimaGuardStateLayer.setVisible(mainMap, showOfficial);
    }
    const group = getCommunityLayerGroup();
    if (group && mainMap) {
      if (showCommunity && !mainMap.hasLayer(group)) mainMap.addLayer(group);
      if (!showCommunity && mainMap.hasLayer(group)) mainMap.removeLayer(group);
    }
  }

  function buildPopupHtml(r) {
    const color = SEVERITY_COLORS[r.severity] || '#F97316';
    const icon = HAZARD_ICONS[r.hazard_type] || '⚠';
    const c = r.confirmations || { still_happening: 0, no_longer_happening: 0, not_accurate: 0 };
    const cred = r.credibility || { score: 0, label: 'Low' };
    const loc = [r.address, r.city, r.state].filter(Boolean).join(', ') ||
      `${Number(r.latitude).toFixed(4)}, ${Number(r.longitude).toFixed(4)}`;

    const mediaHtml = (r.media && r.media.length)
      ? (r.media[0].media_type === 'video'
        ? `<video src="${esc(r.media[0].url)}" controls class="cg-ca-popup-media"></video>`
        : `<img src="${esc(r.media[0].url)}" alt="${esc(r.hazard_type_label)}" class="cg-ca-popup-media">`)
      : '';

    return `
      <div class="cg-ca-popup" data-report-id="${r.id}">
        <div class="cg-ca-popup-head">
          <span style="font-size:1.1rem;">${icon}</span>
          <strong>${esc(r.hazard_type_label)}</strong>
          <span class="cg-ca-sev-badge" style="background:${color};">${esc(r.severity_label)}</span>
        </div>
        <div class="cg-ca-popup-meta">
          <span class="cg-ca-source-pill">${esc(r.source_label)}</span>
          <span>${esc(formatRelative(r.created_at))}</span>
        </div>
        <div style="font-size:0.78rem;margin:0.25rem 0;"><strong>Location:</strong> ${esc(loc)}</div>
        <div style="font-size:0.72rem;color:var(--cg-text-muted);margin-bottom:0.2rem;">Reported by <strong>${esc(r.reporter_username || 'Community Member')}</strong></div>
        ${r.description ? `<div style="font-size:0.78rem;margin:0.25rem 0;">${esc(r.description)}</div>` : ''}
        ${mediaHtml}
        <div class="cg-ca-cred">
          <strong>Credibility:</strong> ${esc(cred.label)} (${cred.score}/100) ·
          ${c.still_happening} confirm · ${c.no_longer_happening} ended · ${c.not_accurate} flagged
        </div>
        <div class="cg-ca-popup-actions">
          <button type="button" class="cg-ca-vote-btn" data-vote="confirm" data-id="${r.id}">Still Happening</button>
          <button type="button" class="cg-ca-vote-btn" data-vote="resolve" data-id="${r.id}">No Longer Happening</button>
          <button type="button" class="cg-ca-vote-btn" data-vote="flag" data-id="${r.id}">Not Accurate</button>
        </div>
      </div>
    `;
  }

  function renderMapMarkers(reports) {
    const group = getCommunityLayerGroup();
    if (!group) return;
    group.clearLayers();
    markersById = {};

    (reports || []).forEach((r) => {
      reportsById[r.id] = r;
      const color = SEVERITY_COLORS[r.severity] || '#F97316';
      const icon = HAZARD_ICONS[r.hazard_type] || '⚠';

      // Localized impact ring (never colors an entire state/county)
      L.circle([r.latitude, r.longitude], {
        radius: r.severity === 'high' ? 18000 : r.severity === 'moderate' ? 12000 : 7500,
        color,
        weight: 1.5,
        fillColor: color,
        fillOpacity: 0.18,
      }).addTo(group);

      // Highlight real road segment if backend matched one
      if (r.road_geojson) {
        L.geoJSON(r.road_geojson, {
          style: { color, weight: 5, opacity: 0.85 },
        }).addTo(group);
      }

      const divIcon = L.divIcon({
        className: 'cg-ca-marker-wrap',
        html: `<div class="cg-ca-marker" style="background:${color};">${icon}</div>`,
        iconSize: [32, 32],
        iconAnchor: [16, 16],
        popupAnchor: [0, -16],
      });

      const marker = L.marker([r.latitude, r.longitude], { icon: divIcon }).addTo(group);
      marker.bindTooltip(`${icon} ${r.hazard_type_label} (${r.severity_label}) — ${r.source_label}`);
      marker.bindPopup(() => buildPopupHtml(reportsById[r.id] || r), { maxWidth: 300 });
      marker.on('popupopen', () => bindPopupVoteButtons(r.id));
      markersById[r.id] = marker;
    });

    applyDataSourceMode(dataSourceMode);
  }

  function bindPopupVoteButtons(reportId) {
    document.querySelectorAll(`.cg-ca-vote-btn[data-id="${reportId}"]`).forEach((btn) => {
      btn.onclick = async () => {
        const action = btn.dataset.vote;
        btn.disabled = true;
        try {
          const resp = await fetch(`/api/community-reports/${reportId}/${action}/`, {
            method: 'POST',
            headers: { 'X-CSRFToken': getCookie('csrftoken') },
          });
          const data = await resp.json();
          if (!resp.ok) {
            alert(data.error || 'Could not submit feedback.');
            btn.disabled = false;
            return;
          }
          reportsById[reportId] = data;
          const m = markersById[reportId];
          if (m && m.isPopupOpen()) {
            m.setPopupContent(buildPopupHtml(data));
            bindPopupVoteButtons(reportId);
          }
          refreshList();
        } catch (err) {
          btn.disabled = false;
        }
      };
    });
  }

  function updateStats(stats) {
    if (!stats) return;
    const set = (id, v) => {
      const el = document.getElementById(id);
      if (el) el.textContent = String(v ?? 0);
    };
    set('ca-kpi-active', stats.total_active);
    set('ca-kpi-high', stats.high_severity);
    set('ca-kpi-today', stats.reports_today);
    set('ca-kpi-confirmed', stats.confirmed_count);
  }

  function renderList(results) {
    const grid = document.getElementById('ca-reports-grid');
    if (!grid) return;
    if (!results || !results.length) {
      grid.innerHTML = '<div class="cg-empty-state">No community hazard reports match the current filters. Be the first to report a hazard!</div>';
      return;
    }

    grid.innerHTML = results.map((r) => {
      const color = SEVERITY_COLORS[r.severity] || '#F97316';
      const icon = HAZARD_ICONS[r.hazard_type] || '⚠';
      const c = r.confirmations || { still_happening: 0, no_longer_happening: 0, not_accurate: 0 };
      const loc = [r.city, r.state].filter(Boolean).join(', ') || r.address ||
        `${Number(r.latitude).toFixed(3)}, ${Number(r.longitude).toFixed(3)}`;
      const thumb = (r.media && r.media.length && r.media[0].media_type === 'image')
        ? `<img src="${esc(r.media[0].url)}" alt="${esc(r.hazard_type_label)}" class="cg-ca-card-thumb">`
        : '';
      return `
        <article class="cg-card cg-ca-card">
          ${thumb}
          <div class="cg-card-body">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:0.4rem;margin-bottom:0.35rem;">
              <strong style="color:var(--cg-forest);">${icon} ${esc(r.hazard_type_label)}</strong>
              <span class="cg-ca-sev-badge" style="background:${color};">${esc(r.severity_label)}</span>
            </div>
            <div class="cg-ca-popup-meta" style="margin-bottom:0.35rem;">
              <span class="cg-ca-source-pill">${esc(r.source_label)}</span>
              <span>${esc(formatRelative(r.created_at))}</span>
            </div>
            <div style="font-size:0.82rem;color:var(--cg-text-muted);margin-bottom:0.3rem;">📍 ${esc(loc)}</div>
            ${r.description ? `<p style="font-size:0.82rem;margin:0 0 0.45rem;">${esc(r.description)}</p>` : ''}
            <div style="font-size:0.75rem;color:var(--cg-text-muted);margin-bottom:0.55rem;">
              ${c.still_happening} confirm · ${c.no_longer_happening} ended · ${c.not_accurate} flagged · Status: ${esc(r.status_label)}
            </div>
            <button type="button" class="cg-btn cg-btn-sm cg-btn-primary ca-jump-map" data-id="${r.id}" style="width:100%;">
              View on Map
            </button>
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('.ca-jump-map').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = Number(btn.dataset.id);
        const r = reportsById[id] || results.find((x) => x.id === id);
        if (!r) return;
        if (window.ClimaGuardApp) window.ClimaGuardApp.switchView('map');
        applyDataSourceMode('combined');
        if (!mainMap && window.ClimaGuardBaseMap) mainMap = window.ClimaGuardBaseMap.getMap();
        setTimeout(() => {
          if (mainMap) {
            mainMap.setView([r.latitude, r.longitude], 11, { animate: true });
            const m = markersById[id];
            if (m) m.openPopup();
          }
        }, 250);
      });
    });
  }

  async function refreshMap() {
    try {
      const resp = await fetch('/api/community-reports/map/');
      if (!resp.ok) return;
      const data = await resp.json();
      updateStats(data.stats);
      renderMapMarkers(data.reports || []);
    } catch (err) {
      // Non-fatal offline
    }
  }

  async function refreshList() {
    const params = new URLSearchParams();
    const val = (id) => (document.getElementById(id) || {}).value || '';
    if (val('ca-filter-type') && val('ca-filter-type') !== 'all') params.set('hazard_type', val('ca-filter-type'));
    if (val('ca-filter-severity') && val('ca-filter-severity') !== 'all') params.set('severity', val('ca-filter-severity'));
    if (val('ca-filter-status') && val('ca-filter-status') !== 'all') params.set('status', val('ca-filter-status'));
    if (val('ca-filter-search').trim()) params.set('search', val('ca-filter-search').trim());
    if (val('ca-filter-date-from')) params.set('date_from', val('ca-filter-date-from'));

    try {
      const resp = await fetch(`/api/community-reports/?${params.toString()}`);
      if (!resp.ok) return;
      const data = await resp.json();
      updateStats(data.stats);
      renderList(data.results || []);
    } catch (err) {
      const grid = document.getElementById('ca-reports-grid');
      if (grid) grid.innerHTML = '<div class="cg-empty-state">Unable to load community reports right now.</div>';
    }
  }

  // --- Report Modal ---
  function setPickerCoords(lat, lon, label) {
    document.getElementById('rh-lat').value = Number(lat).toFixed(6);
    document.getElementById('rh-lon').value = Number(lon).toFixed(6);
    if (!pickerMap) return;
    if (pickerMarker) {
      pickerMarker.setLatLng([lat, lon]);
    } else {
      pickerMarker = L.marker([lat, lon], { draggable: true }).addTo(pickerMap);
      pickerMarker.on('dragend', () => {
        const pos = pickerMarker.getLatLng();
        setPickerCoords(pos.lat, pos.lng);
      });
    }
    pickerMap.setView([lat, lon], Math.max(pickerMap.getZoom(), 11));
    const status = document.getElementById('rh-loc-status');
    if (status) {
      status.textContent = label || `Selected: ${Number(lat).toFixed(4)}, ${Number(lon).toFixed(4)}`;
    }
  }

  function ensurePickerMap() {
    if (pickerMap || !window.L) return;
    const el = document.getElementById('rh-picker-map');
    if (!el) return;
    pickerMap = L.map(el, { center: [39.5, -98.35], zoom: 4 });
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
      attribution: 'Tiles &copy; Esri',
      maxZoom: 18,
    }).addTo(pickerMap);
    pickerMap.on('click', (e) => setPickerCoords(e.latlng.lat, e.latlng.lng));
  }

  function openModal() {
    const auth = window.CLIMAGUARD_AUTH || {};
    if (!auth.isAuthenticated) {
      const loginUrl = auth.loginUrl || '/login/';
      window.location.href = `${loginUrl}?next=${encodeURIComponent(window.location.pathname + window.location.hash)}`;
      return;
    }
    const modal = document.getElementById('report-hazard-modal');
    if (!modal) return;
    modal.style.display = 'flex';
    document.getElementById('rh-feedback').textContent = '';
    ensurePickerMap();
    setTimeout(() => { if (pickerMap) pickerMap.invalidateSize(); }, 120);
  }

  function closeModal() {
    const modal = document.getElementById('report-hazard-modal');
    if (modal) modal.style.display = 'none';
  }

  function renderFilePreviews() {
    const wrap = document.getElementById('rh-media-preview');
    if (!wrap) return;
    wrap.innerHTML = selectedFiles.map((f, idx) => {
      const url = URL.createObjectURL(f);
      const mediaEl = f.type.startsWith('video/')
        ? `<video src="${url}" muted></video>`
        : `<img src="${url}" alt="${esc(f.name)}">`;
      return `<div class="cg-rh-preview-item">${mediaEl}<button type="button" data-idx="${idx}" aria-label="Remove attachment">&times;</button></div>`;
    }).join('');
    wrap.querySelectorAll('button').forEach((b) => {
      b.onclick = () => {
        selectedFiles.splice(Number(b.dataset.idx), 1);
        renderFilePreviews();
      };
    });
  }

  function bindModal() {
    document.querySelectorAll('[data-open-report-modal]').forEach((btn) => {
      btn.addEventListener('click', openModal);
    });
    const closeBtn = document.getElementById('rh-close-btn');
    const cancelBtn = document.getElementById('rh-cancel-btn');
    if (closeBtn) closeBtn.addEventListener('click', closeModal);
    if (cancelBtn) cancelBtn.addEventListener('click', closeModal);

    document.querySelectorAll('#rh-type-grid .cg-rh-type-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('#rh-type-grid .cg-rh-type-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        document.getElementById('rh-hazard-type').value = btn.dataset.type;
      });
    });

    document.querySelectorAll('.cg-rh-sev-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.cg-rh-sev-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        document.getElementById('rh-severity').value = btn.dataset.sev;
      });
    });

    const gpsBtn = document.getElementById('rh-use-gps');
    if (gpsBtn) {
      gpsBtn.addEventListener('click', () => {
        const status = document.getElementById('rh-loc-status');
        if (!navigator.geolocation) {
          status.textContent = 'Geolocation is not supported in this browser.';
          return;
        }
        status.textContent = 'Detecting your current location...';
        navigator.geolocation.getCurrentPosition(
          (pos) => setPickerCoords(pos.coords.latitude, pos.coords.longitude, 'GPS location selected. Drag marker to adjust.'),
          () => { status.textContent = 'Location permission denied or unavailable. Click the map or search instead.'; },
          { timeout: 8000 }
        );
      });
    }

    const searchBtn = document.getElementById('rh-btn-search');
    if (searchBtn) {
      searchBtn.addEventListener('click', async () => {
        const q = (document.getElementById('rh-loc-search').value || '').trim();
        const status = document.getElementById('rh-loc-status');
        if (!q) return;
        status.textContent = 'Searching location...';
        try {
          const resp = await fetch(
            `https://nominatim.openstreetmap.org/search?format=jsonv2&countrycodes=us&addressdetails=1&limit=1&q=${encodeURIComponent(q)}`
          );
          const rows = await resp.json();
          if (!rows.length) {
            status.textContent = 'No matching US location found.';
            return;
          }
          const r = rows[0];
          const a = r.address || {};
          document.getElementById('rh-address').value = r.display_name || '';
          document.getElementById('rh-city').value = a.city || a.town || a.village || '';
          document.getElementById('rh-county').value = a.county || '';
          document.getElementById('rh-state').value = a.state || '';
          document.getElementById('rh-zip').value = a.postcode || '';
          setPickerCoords(parseFloat(r.lat), parseFloat(r.lon), r.display_name);
        } catch (err) {
          status.textContent = 'Search unavailable right now. Click the map instead.';
        }
      });
    }

    const fileInput = document.getElementById('rh-media-input');
    if (fileInput) {
      fileInput.addEventListener('change', () => {
        selectedFiles = Array.from(fileInput.files || []).slice(0, 4);
        renderFilePreviews();
      });
    }

    const form = document.getElementById('rh-form');
    if (form) {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        const fb = document.getElementById('rh-feedback');
        const lat = document.getElementById('rh-lat').value;
        const lon = document.getElementById('rh-lon').value;
        if (!lat || !lon) {
          fb.style.color = '#B91C1C';
          fb.textContent = 'Please select a location using GPS, search, or by clicking the map.';
          return;
        }

        const fd = new FormData();
        fd.append('hazard_type', document.getElementById('rh-hazard-type').value);
        fd.append('severity', document.getElementById('rh-severity').value);
        fd.append('description', document.getElementById('rh-description').value.trim());
        fd.append('latitude', lat);
        fd.append('longitude', lon);
        fd.append('address', document.getElementById('rh-address').value);
        fd.append('city', document.getElementById('rh-city').value);
        fd.append('county', document.getElementById('rh-county').value);
        fd.append('state', document.getElementById('rh-state').value);
        fd.append('zip_code', document.getElementById('rh-zip').value);
        selectedFiles.forEach((f) => fd.append('media', f));

        const progWrap = document.getElementById('rh-progress-wrap');
        const progBar = document.getElementById('rh-progress-bar');
        const submitBtn = document.getElementById('rh-submit-btn');
        progWrap.style.display = 'block';
        progBar.style.width = '10%';
        submitBtn.disabled = true;

        const xhr = new XMLHttpRequest();
        xhr.open('POST', '/api/community-reports/');
        xhr.setRequestHeader('X-CSRFToken', getCookie('csrftoken'));
        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable) {
            progBar.style.width = `${Math.round((ev.loaded / ev.total) * 100)}%`;
          }
        };
        xhr.onload = () => {
          submitBtn.disabled = false;
          progWrap.style.display = 'none';
          let data = {};
          try { data = JSON.parse(xhr.responseText || '{}'); } catch (err) { /* ignore */ }
          if (xhr.status >= 200 && xhr.status < 300) {
            fb.style.color = '#174D36';
            fb.textContent = 'Report submitted! It is now visible on the map.';
            selectedFiles = [];
            renderFilePreviews();
            form.reset();
            refreshMap();
            refreshList();
            setTimeout(() => {
              closeModal();
              if (data.latitude && data.longitude && mainMap) {
                mainMap.setView([data.latitude, data.longitude], 10);
              }
            }, 700);
          } else {
            fb.style.color = '#B91C1C';
            fb.textContent = data.error || 'Could not submit report. Please check your inputs.';
          }
        };
        xhr.onerror = () => {
          submitBtn.disabled = false;
          progWrap.style.display = 'none';
          fb.style.color = '#B91C1C';
          fb.textContent = 'Network error. Please try again.';
        };
        xhr.send(fd);
      });
    }
  }

  function bindDashboardFilters() {
    ['ca-filter-type', 'ca-filter-severity', 'ca-filter-status', 'ca-filter-date-from'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener('change', refreshList);
    });
    const search = document.getElementById('ca-filter-search');
    if (search) {
      let t = null;
      search.addEventListener('input', () => {
        clearTimeout(t);
        t = setTimeout(refreshList, 300);
      });
    }
    const reset = document.getElementById('ca-btn-reset');
    if (reset) {
      reset.addEventListener('click', () => {
        document.getElementById('ca-filter-type').value = 'all';
        document.getElementById('ca-filter-severity').value = 'all';
        document.getElementById('ca-filter-status').value = 'all';
        document.getElementById('ca-filter-search').value = '';
        document.getElementById('ca-filter-date-from').value = '';
        refreshList();
      });
    }
    document.querySelectorAll('.cg-source-btn').forEach((btn) => {
      btn.addEventListener('click', () => applyDataSourceMode(btn.dataset.sourceMode));
    });
  }

  function startPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(() => {
      if (document.visibilityState === 'visible') {
        refreshMap();
        if (document.getElementById('view-community')?.classList.contains('active')) {
          refreshList();
        }
      }
    }, POLL_INTERVAL_MS);
  }

  function init() {
    bindModal();
    bindDashboardFilters();
    setTimeout(() => {
      refreshMap();
      refreshList();
      startPolling();
    }, 600);
  }

  document.addEventListener('DOMContentLoaded', init);
  return { refreshMap, refreshList, openModal, applyDataSourceMode };
})();
