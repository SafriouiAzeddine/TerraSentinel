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
    drought: '🏜',
    heatwave: '🌡',
    other: '⚠',
  };
  const POLL_INTERVAL_MS = 30000;

  let mainMap = null;
  let reportLayerGroup = null;
  let dataSourceMode = 'combined'; // 'official' | 'community' | 'combined'
  let allActiveReports = [];
  let reportsById = {};
  let markersById = {};
  let pickerMap = null;
  let pickerMarker = null;
  let selectedFiles = [];
  let pollTimer = null;
  let isSubmitting = false;
  let lastFocusedBeforeSuccess = null;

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

  function getActiveMapCategory() {
    const st = window.ClimaGuardState || {};
    return st.mapCategory || st.category || 'snowfall';
  }

  function shouldShowOfficialLayer() {
    const cat = getActiveMapCategory();
    const hasOfficial = !window.ClimaGuardCategoryMap || window.ClimaGuardCategoryMap.hasOfficialData(cat);
    if (!hasOfficial) return false;
    return dataSourceMode === 'official' || dataSourceMode === 'combined';
  }

  function updateSourceNote() {
    const noteEl = document.getElementById('map-source-note');
    if (!noteEl) return;
    const cat = getActiveMapCategory();
    const hasOfficial = !window.ClimaGuardCategoryMap || window.ClimaGuardCategoryMap.hasOfficialData(cat);
    if (!hasOfficial) {
      const label = window.ClimaGuardCategoryMap ? window.ClimaGuardCategoryMap.getLabel(cat) : cat;
      noteEl.textContent = `Showing community reports only — no official climate dataset for ${label}.`;
      noteEl.style.display = 'block';
    } else {
      noteEl.textContent = '';
      noteEl.style.display = 'none';
    }
  }

  function applyDataSourceMode(mode) {
    dataSourceMode = mode || 'combined';
    try { localStorage.setItem('cg_map_source', dataSourceMode); } catch (err) { /* ignore */ }
    document.querySelectorAll('.cg-source-btn').forEach((btn) => {
      const active = btn.dataset.sourceMode === dataSourceMode;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });

    if (!mainMap && window.ClimaGuardBaseMap) {
      mainMap = window.ClimaGuardBaseMap.getMap();
    }

    if (window.ClimaGuardStateLayer && mainMap) {
      window.ClimaGuardStateLayer.setVisible(mainMap, shouldShowOfficialLayer());
    }
    updateSourceNote();
    renderMapMarkers(allActiveReports);
  }

  function formatStars(stars) {
    const n = Math.max(0, Math.min(5, Number(stars) || 0));
    return '★'.repeat(n) + '☆'.repeat(5 - n);
  }

  function renderSolidStarsSvg(stars, color, size) {
    const count = Math.max(0, Math.min(5, Number(stars) || 0));
    const s = size || 16;
    if (count === 0) {
      return '<span class="cg-level-no-stars">No stars</span>';
    }
    let out = '<span class="cg-stars-row" aria-hidden="true">';
    for (let i = 0; i < count; i += 1) {
      out += `<svg viewBox="0 0 20 20" width="${s}" height="${s}"><path d="M10 1.8l2.47 5 5.53.8-4 3.9.94 5.5L10 14.4l-4.94 2.6.94-5.5-4-3.9 5.53-.8L10 1.8z" fill="${esc(color || '#B45309')}"/></svg>`;
    }
    out += '</span>';
    return out;
  }

  function renderShieldSvg(color, accent, stars, size) {
    const w = size || 18;
    const h = Math.round(w * 1.15);
    const label = `${Number(stars) || 0} stars`;
    return `<svg viewBox="0 0 40 44" width="${w}" height="${h}" role="img" aria-label="${esc(label)}" style="flex-shrink:0;vertical-align:middle;">
      <path d="M20 2L4 9v13c0 10.5 6.8 18.8 16 21 9.2-2.2 16-10.5 16-21V9L20 2z" fill="${esc(accent || '#E2E8F0')}" stroke="${esc(color || '#64748B')}" stroke-width="2" stroke-opacity="0.45"/>
      <path d="M20 12.2l2.35 4.76 5.25.76-3.8 3.7.9 5.23L20 24.18l-4.7 2.47.9-5.23-3.8-3.7 5.25-.76L20 12.2z" fill="${esc(color || '#64748B')}"/>
    </svg>`;
  }

  function renderAuthorBadge(badge, username) {
    const b = badge || {};
    const name = b.username || username || 'Community Member';
    const lvlName = b.level_name || 'Newcomer';
    const stars = Number(b.stars) || 0;
    const color = b.color || '#64748B';
    const accent = b.accent || '#E2E8F0';
    const pill = `<span class="cg-rep-badge-pill cg-rep-badge-sm" style="background:${esc(accent)};color:${esc(color)};border-color:${esc(color)};" title="${esc(lvlName)} — ${stars}/5 stars">${renderShieldSvg(color, accent, stars, 13)}<strong>${esc(lvlName)}</strong><span aria-hidden="true">${formatStars(stars)}</span></span>`;
    if (b.profile_url) {
      return `<a href="${esc(b.profile_url)}" class="cg-ca-author-link">${esc(name)}</a> ${pill}`;
    }
    return `<strong>${esc(name)}</strong> ${pill}`;
  }

  function updateNavbarBadge(rep) {
    const slot = document.getElementById('navbar-rep-badge-slot');
    if (!slot || !rep || !rep.level) return;
    const lvl = rep.level;
    slot.innerHTML = `
      <div style="display:flex;align-items:center;gap:0.35rem;flex-wrap:wrap;">
        <span class="cg-rep-badge-pill cg-rep-badge-sm" style="background:${esc(lvl.accent)};color:${esc(lvl.color)};border-color:${esc(lvl.color)};" aria-label="${esc(lvl.name)}, ${lvl.stars} of 5 stars">
          ${renderShieldSvg(lvl.color, lvl.accent, lvl.stars, 13)}
          <strong>${esc(lvl.name)}</strong>
          <span aria-hidden="true">${formatStars(lvl.stars)}</span>
        </span>
        <span style="font-size:0.72rem;color:var(--cg-text-muted);">${Number(rep.confirmed_xp) || 0} XP</span>
      </div>
    `;
  }

  function showLevelUpToast(levelUp) {
    if (!levelUp) return;
    const toast = document.getElementById('cg-levelup-toast');
    if (!toast) return;
    toast.style.borderColor = levelUp.color || 'var(--cg-forest)';
    toast.innerHTML = `
      <div class="cg-levelup-badge-anim" aria-hidden="true">
        ${renderShieldSvg(levelUp.color, levelUp.accent, levelUp.stars, 34)}
      </div>
      <div style="flex:1;min-width:0;">
        <strong style="color:var(--cg-forest);font-size:0.9rem;">${esc(levelUp.message)}</strong>
        <div style="font-size:0.76rem;color:var(--cg-text-muted);">
          New badge: ${esc(levelUp.new_level)} (${formatStars(levelUp.stars)})
        </div>
      </div>
      <button type="button" class="cg-icon-btn" id="cg-levelup-dismiss" aria-label="Dismiss notification">&times;</button>
    `;
    toast.style.display = 'flex';
    const dismiss = document.getElementById('cg-levelup-dismiss');
    if (dismiss) dismiss.onclick = () => { toast.style.display = 'none'; };
    setTimeout(() => { toast.style.display = 'none'; }, 9000);
  }

  async function refreshMyReputation() {
    const auth = window.CLIMAGUARD_AUTH || {};
    if (!auth.isAuthenticated) return;
    try {
      const resp = await fetch('/api/community-reports/reputation/me/');
      if (!resp.ok) return;
      const data = await resp.json();
      updateNavbarBadge(data);
      if (data.level_up) showLevelUpToast(data.level_up);
    } catch (err) {
      // Non-fatal offline
    }
  }

  function closeSuccessModal() {
    const m = document.getElementById('rh-success-modal');
    if (m) m.style.display = 'none';
    if (lastFocusedBeforeSuccess && typeof lastFocusedBeforeSuccess.focus === 'function') {
      lastFocusedBeforeSuccess.focus();
      lastFocusedBeforeSuccess = null;
    }
  }

  function trapFocusInSuccessModal(e) {
    const m = document.getElementById('rh-success-modal');
    if (!m || m.style.display !== 'flex') return;
    if (e.key === 'Escape') {
      closeSuccessModal();
      return;
    }
    if (e.key !== 'Tab') return;
    const focusables = Array.from(
      m.querySelectorAll('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])')
    ).filter((el) => el.offsetParent !== null);
    if (!focusables.length) return;
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  async function showSubmissionFeedback(data) {
    const modal = document.getElementById('rh-success-modal');
    const body = document.getElementById('rh-success-body');
    if (!modal || !body) return;

    const auth = window.CLIMAGUARD_AUTH || {};
    let rep = data && data.reputation ? data.reputation : null;
    if (!rep && auth.isAuthenticated) {
      try {
        const r = await fetch('/api/community-reports/reputation/me/', { credentials: 'same-origin' });
        if (r.ok) rep = await r.json();
      } catch (err) { /* ignore */ }
    }
    rep = rep || {};

    const lvl = rep.level || { name: 'Newcomer', stars: 0, color: '#64748B', accent: '#E2E8F0' };
    const nextLvl = rep.next_level || null;
    const prog = rep.progress || { percentage: 0, remaining_xp: 0 };
    const reward = (data && data.reward) || { pending_xp: 5, confirmed_xp: 0 };
    const confirmedXp = Number(rep.confirmed_xp) || 0;
    const pct = Math.max(0, Math.min(100, Number(prog.percentage) || 0));
    const pctDisplay = Math.round(pct);
    const stars = Number(lvl.stars) || 0;
    const starMemberText = stars === 0 ? 'Starter Member' : `${stars}-Star Member`;

    const progressSection = nextLvl
      ? `
        <div class="cg-fb-section">
          <div style="font-weight:700;font-size:0.95rem;color:var(--cg-text);margin-bottom:0.5rem;">
            Progress to ${esc(nextLvl.name)}
          </div>
          <div style="display:flex;justify-content:space-between;font-size:0.84rem;color:var(--cg-text-muted);margin-bottom:0.4rem;">
            <span>${confirmedXp} / ${Number(nextLvl.required_xp) || 0} XP</span>
            <span>${pctDisplay}%</span>
          </div>
          <div class="cg-rep-progress-track" role="progressbar" aria-valuenow="${pctDisplay}" aria-valuemin="0" aria-valuemax="100">
            <div class="cg-rep-progress-fill" style="width:${pct}%;background:${esc(lvl.color)};"></div>
          </div>
          <div style="font-size:0.8rem;color:var(--cg-text-muted);margin-top:0.5rem;">
            ${Number(prog.remaining_xp) || 0} XP remaining to reach ${esc(nextLvl.name)}. Pending points are shown separately and will count after validation.
          </div>
        </div>
      `
      : `
        <div class="cg-fb-section">
          <div style="font-weight:700;font-size:0.95rem;color:var(--cg-text);margin-bottom:0.45rem;">Maximum Tier Reached</div>
          <div class="cg-rep-progress-track" role="progressbar" aria-valuenow="100" aria-valuemin="0" aria-valuemax="100">
            <div class="cg-rep-progress-fill" style="width:100%;background:${esc(lvl.color)};"></div>
          </div>
          <div style="font-size:0.8rem;color:var(--cg-text-muted);margin-top:0.5rem;">
            ${confirmedXp} confirmed XP — Diamond (5-Star Member).
          </div>
        </div>
      `;

    body.innerHTML = `
      <div class="cg-fb-contrib" style="justify-content:space-between;">
        <div style="display:flex;align-items:center;gap:0.75rem;min-width:0;">
          <div class="cg-fb-loc-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 21s-6-5.3-6-10a6 6 0 1 1 12 0c0 4.7-6 10-6 10z"/>
              <path d="m9.5 11 1.7 1.7 3.3-3.4"/>
            </svg>
          </div>
          <div>
            <strong style="font-size:0.94rem;color:var(--cg-text);">Your contribution matters!</strong>
            <div style="font-size:0.82rem;color:var(--cg-text-muted);">
              Your ${esc(data && data.hazard_type_label ? data.hazard_type_label.toLowerCase() + ' ' : '')}report has been added to the community map.
            </div>
          </div>
        </div>
        ${(data && data.latitude && data.longitude) ? '<button type="button" class="cg-btn cg-btn-sm" id="rh-success-show-map" style="flex-shrink:0;">Show on map</button>' : ''}
      </div>

      <div class="cg-fb-section cg-fb-xp-row">
        <div>
          <div class="cg-fb-xp-num">+${Number(reward.pending_xp) || 0} XP</div>
          <div style="font-size:0.82rem;color:var(--cg-text-muted);">Pending XP</div>
        </div>
        <span class="cg-fb-awaiting-pill">Awaiting validation</span>
      </div>

      <div class="cg-fb-section">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.55rem;gap:0.5rem;">
          <strong style="font-size:0.95rem;color:var(--cg-text);">Your current badge</strong>
          <div aria-label="${stars} of 5 stars">${renderSolidStarsSvg(stars, lvl.color, 17)}</div>
        </div>
        <div style="display:flex;align-items:center;gap:0.65rem;">
          <svg viewBox="0 0 24 28" width="26" height="30" aria-hidden="true" style="flex-shrink:0;">
            <path d="M12 1.5L2.5 5.5v7.5c0 6.2 4.1 11.1 9.5 13.5 5.4-2.4 9.5-7.3 9.5-13.5V5.5L12 1.5z" fill="${esc(lvl.accent)}" stroke="${esc(lvl.color)}" stroke-width="2"/>
            <path d="m8.8 13.2 2.2 2.2 4.4-4.6" fill="none" stroke="${esc(lvl.color)}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          <div>
            <div style="font-weight:700;font-size:0.94rem;color:var(--cg-text);">${esc(lvl.name)} Contributor</div>
            <div style="font-size:0.8rem;color:var(--cg-text-muted);">${esc(starMemberText)}</div>
          </div>
        </div>
      </div>

      ${progressSection}

      <div class="cg-fb-actions">
        <a href="${esc(auth.profileUrl || '/profile/')}" class="cg-btn cg-btn-primary" style="text-decoration:none;">View My Profile</a>
        <a href="${esc(auth.myReportsUrl || '/my-reports/')}" class="cg-btn" style="text-decoration:none;">View My Reports</a>
        <button type="button" class="cg-btn" id="rh-success-continue">Continue Exploring</button>
      </div>
    `;

    lastFocusedBeforeSuccess = document.activeElement;
    modal.style.display = 'flex';
    const closeBtn = document.getElementById('rh-success-close');
    if (closeBtn) closeBtn.focus();
    const cont = document.getElementById('rh-success-continue');
    if (cont) cont.onclick = closeSuccessModal;
    const showMapBtn = document.getElementById('rh-success-show-map');
    if (showMapBtn && data) {
      showMapBtn.onclick = () => {
        closeSuccessModal();
        if (dataSourceMode === 'official') {
          applyDataSourceMode('combined');
        }
        const targetCat = window.ClimaGuardCategoryMap
          ? window.ClimaGuardCategoryMap.toMapCategory(data.hazard_type)
          : 'all';
        if (window.ClimaGuardApp && typeof window.ClimaGuardApp.selectMapCategory === 'function') {
          window.ClimaGuardApp.selectMapCategory(targetCat);
        }
        if (!mainMap && window.ClimaGuardBaseMap) {
          mainMap = window.ClimaGuardBaseMap.getMap();
        }
        if (mainMap && data.latitude && data.longitude) {
          mainMap.setView([data.latitude, data.longitude], 11, { animate: true });
          const m = markersById[data.id];
          if (m) m.openPopup();
        }
      };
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
        <div style="font-size:0.72rem;color:var(--cg-text-muted);margin-bottom:0.2rem;display:flex;align-items:center;flex-wrap:wrap;gap:0.25rem;">
          Reported by ${renderAuthorBadge(r.reporter_badge, r.reporter_username)}
        </div>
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

  function updateChipCounts(categoryCounts, reports) {
    const counts = categoryCounts || {};
    if (!categoryCounts && Array.isArray(reports)) {
      counts.all = reports.length;
      if (window.ClimaGuardCategoryMap) {
        Object.keys(window.ClimaGuardCategoryMap.CATEGORY_TO_HAZARD_TYPE).forEach((cat) => {
          if (cat !== 'all') {
            counts[cat] = reports.filter((r) => window.ClimaGuardCategoryMap.matchesCategory(r.hazard_type, cat)).length;
          }
        });
      }
    }
    document.querySelectorAll('[data-cat-count]').forEach((el) => {
      const cat = el.dataset.catCount;
      el.textContent = String(counts[cat] ?? 0);
    });
  }

  function updateEmptyState(filteredCount) {
    const wrap = document.getElementById('map-community-empty');
    const textEl = document.getElementById('map-community-empty-text');
    if (!wrap || !textEl) return;
    if (dataSourceMode === 'official' || filteredCount > 0) {
      wrap.style.display = 'none';
      return;
    }
    const cat = getActiveMapCategory();
    const label = window.ClimaGuardCategoryMap ? window.ClimaGuardCategoryMap.getLabel(cat) : cat;
    textEl.textContent = cat === 'all'
      ? 'No active community hazard reports.'
      : `No active ${label.toLowerCase()} reports.`;
    wrap.style.display = 'flex';
  }

  function renderMapMarkers(reports) {
    const group = getCommunityLayerGroup();
    if (!group) return;
    group.clearLayers();
    markersById = {};
    reportsById = {};

    (reports || []).forEach((r) => {
      reportsById[r.id] = r;
    });

    if (dataSourceMode === 'official') {
      if (mainMap && mainMap.hasLayer(group)) mainMap.removeLayer(group);
      updateEmptyState(0);
      return;
    }

    if (mainMap && !mainMap.hasLayer(group)) {
      mainMap.addLayer(group);
    }

    const activeCat = getActiveMapCategory();
    const filtered = (reports || []).filter((r) =>
      !window.ClimaGuardCategoryMap || window.ClimaGuardCategoryMap.matchesCategory(r.hazard_type, activeCat)
    );

    updateEmptyState(filtered.length);

    filtered.forEach((r) => {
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
            <div style="font-size:0.72rem;color:var(--cg-text-muted);margin-bottom:0.35rem;display:flex;align-items:center;flex-wrap:wrap;gap:0.25rem;">
              ${renderAuthorBadge(r.reporter_badge, r.reporter_username)}
            </div>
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
      allActiveReports = data.reports || [];
      updateStats(data.stats);
      updateChipCounts(data.category_counts, allActiveReports);
      renderMapMarkers(allActiveReports);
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
    const activeCat = getActiveMapCategory();
    const mappedType = window.ClimaGuardCategoryMap ? window.ClimaGuardCategoryMap.toHazardType(activeCat) : null;
    if (mappedType) {
      const typeInput = document.getElementById('rh-hazard-type');
      const targetBtn = document.querySelector(`#rh-type-grid .cg-rh-type-btn[data-type="${mappedType}"]`);
      if (typeInput && targetBtn) {
        typeInput.value = mappedType;
        document.querySelectorAll('#rh-type-grid .cg-rh-type-btn').forEach((b) => {
          b.classList.toggle('active', b === targetBtn);
        });
      }
    }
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
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (isSubmitting) return;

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
        const originalBtnText = submitBtn ? submitBtn.textContent : 'Submit Report';

        isSubmitting = true;
        if (fb) fb.textContent = '';
        if (progWrap) progWrap.style.display = 'block';
        if (progBar) progBar.style.width = '35%';
        if (submitBtn) {
          submitBtn.disabled = true;
          submitBtn.textContent = 'Submitting...';
        }

        try {
          const resp = await fetch('/api/community-reports/', {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'X-CSRFToken': getCookie('csrftoken') },
            body: fd,
          });
          if (progBar) progBar.style.width = '100%';

          let data = {};
          try { data = await resp.json(); } catch (err) { /* ignore */ }

          if (resp.ok) {
            selectedFiles = [];
            renderFilePreviews();
            form.reset();
            await refreshMap();
            refreshList();
            if (data.reputation) updateNavbarBadge(data.reputation);
            closeModal();
            await showSubmissionFeedback(data);
          } else {
            if (fb) {
              fb.style.color = '#B91C1C';
              fb.textContent = data.error || 'Could not submit report. Please check your inputs.';
            }
          }
        } catch (err) {
          if (fb) {
            fb.style.color = '#B91C1C';
            fb.textContent = 'Network error. Please try again.';
          }
        } finally {
          isSubmitting = false;
          if (progWrap) progWrap.style.display = 'none';
          if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.textContent = originalBtnText;
          }
        }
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
    try {
      const savedSource = localStorage.getItem('cg_map_source');
      if (savedSource && ['official', 'community', 'combined'].includes(savedSource)) {
        dataSourceMode = savedSource;
      }
    } catch (err) { /* ignore */ }

    bindModal();
    bindDashboardFilters();
    applyDataSourceMode(dataSourceMode);

    window.addEventListener('climaguard:filtersChanged', () => {
      applyDataSourceMode(dataSourceMode);
    });

    const sModal = document.getElementById('rh-success-modal');
    const sClose = document.getElementById('rh-success-close');
    if (sClose) sClose.addEventListener('click', closeSuccessModal);
    if (sModal) {
      sModal.addEventListener('click', (e) => {
        if (e.target === sModal) closeSuccessModal();
      });
    }
    document.addEventListener('keydown', trapFocusInSuccessModal);
    setTimeout(() => {
      refreshMap();
      refreshList();
      refreshMyReputation();
      startPolling();
    }, 600);
  }

  document.addEventListener('DOMContentLoaded', init);
  return { refreshMap, refreshList, openModal, applyDataSourceMode, shouldShowOfficialLayer };
})();
