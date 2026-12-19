/**
 * ClimaGuard USA — Redesigned Frontend Orchestrator (Forest Green & Warm Cream UI).
 * Preserves all existing backend API contracts without modifying backend logic.
 */
(function () {
  const VIEW_TITLES = {
    overview: 'Winter Emergency Services',
    plan: 'My Storm Plan',
    'cold-clock': 'Cold Clock — Indoor Cooling Countdown',
    responder: 'First-Responder Briefing',
    map: 'Intelligence Map Explorer',
    categories: 'Environmental Categories',
    historical: 'Historical Climate Analysis',
    predictions: 'Predictions & 7-Day Forecasts',
    'ghost-storm': 'Ghost Storm — Historical Backtest',
    risk: 'National Risk Assessment',
    news: 'Environmental News & Official Alerts',
    reports: 'Reports & Model Governance',
    settings: 'Platform Settings & Preferences',
  };

  const CATEGORY_EVIDENCE_LABELS = {
    drought: ['30-Day Water Deficit & Rainfall Anomalies', 'FAO-56 Evapotranspiration (ET0)', 'Thermal Stress & Dry-Spell Persistence'],
    snowfall: ['Daily & 3-Day Snowfall Accumulation', 'Sub-Freezing Minimum Temperatures', 'Blizzard Wind Gusts & Cover Conditions'],
    floods: ['NOAA Flood Severity & Impact Score', 'Event Duration & Hydrological Reports', 'County/Zone Flood Concentration'],
    precipitation: ['Daily Rainfall Intensity (mm/day)', 'Multi-Day Precipitation Accumulation', 'Storm Wind Gusts & Saturation'],
    storms: ['NOAA Severe Storm Magnitude (kt / EF)', 'Damaging Wind, Hail & Tornado Events', 'Casualty & Property Impact Indicators'],
    heatwaves: ['Daily Maximum Temperature (°C)', 'Apparent Heat Index & Thermal Anomalies', 'Multi-Day Consecutive Heat Persistence'],
  };

  const SAT_IMAGERY_META = {
    drought: { title: 'Vegetation Health (NDVI) & Moisture Deficit', desc: 'Monitor US vegetation stress, soil dryness, and drought anomalies.' },
    snowfall: { title: 'MODIS Snow Cover & Winter Storm Tracks', desc: 'Track continental snowpack extent and active winter weather systems.' },
    floods: { title: 'GOES Precipitation & Hydrological Basins', desc: 'Inspect heavy rain bands, flood-prone basins, and coastal surge.' },
    precipitation: { title: 'Atmospheric Rivers & Rainfall Intensity', desc: 'Visualize extreme rainfall plumes and multi-day moisture transport.' },
    storms: { title: 'GOES-East Severe Convective & Storm Imagery', desc: 'Track mesoscale convective systems, hurricanes, and frontal storms.' },
    heatwaves: { title: 'Land Surface Temperature & Thermal Anomalies', desc: 'Inspect regional heat domes and urban heat island intensity.' },
  };

  let lastDashboardData = null;
  let lastGeoSummary = null;
  let lastNewsData = null;
  let leafletMap = null;

  function fmtNum(val) {
    return val !== null && val !== undefined ? Number(val).toLocaleString() : '—';
  }

  function riskBadgeFromScore(category, score) {
    return window.ClimaGuardColors.renderRiskBadge(category, Number(score));
  }

  function updateMapLegend(category) {
    const palette = window.ClimaGuardColors.getPalette(category);
    const lowEl = document.getElementById('legend-dot-low');
    const modEl = document.getElementById('legend-dot-moderate');
    const highEl = document.getElementById('legend-dot-high');
    const critEl = document.getElementById('legend-dot-critical');
    if (lowEl) lowEl.style.backgroundColor = palette.low;
    if (modEl) modEl.style.backgroundColor = palette.moderate;
    if (highEl) highEl.style.backgroundColor = palette.high;
    if (critEl) critEl.style.backgroundColor = palette.critical;
  }

  function switchView(viewId) {
    const hasContainer = Boolean(document.getElementById(`view-${viewId}`));
    const target = (VIEW_TITLES[viewId] || hasContainer) ? viewId : 'overview';
    document.querySelectorAll('.cg-view-section').forEach((sec) => {
      sec.classList.toggle('active', sec.id === `view-${target}`);
    });
    document.querySelectorAll('#sidebar-nav .cg-nav-item').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.view === target);
    });
    const labelEl = document.getElementById('topbar-section-label');
    if (labelEl) labelEl.textContent = VIEW_TITLES[target] || 'ClimaGuard USA';

    // Move shared interactive map container cleanly between Overview and Intelligence Map views
    const mapEl = document.getElementById('map-section');
    const overviewMount = document.getElementById('map-mount-point');
    const mapViewMount = document.getElementById('map-view-mount');
    if (target === 'map' && mapEl && mapViewMount) {
      mapViewMount.appendChild(mapEl);
    } else if (mapEl && overviewMount && mapEl.parentElement !== overviewMount) {
      overviewMount.appendChild(mapEl);
    }
    if (leafletMap) {
      setTimeout(() => leafletMap.invalidateSize(), 120);
    }

    // Close mobile sidebar drawer
    document.getElementById('cg-sidebar').classList.remove('open');
    document.getElementById('sidebar-backdrop').classList.remove('open');
    window.location.hash = target;
  }

  function syncCategoryPills(category) {
    const palette = window.ClimaGuardColors.getPalette(category);
    document.querySelectorAll('#map-category-pills .cg-cat-pill, #category-view-tabs .cg-cat-pill').forEach((btn) => {
      const isActive = btn.dataset.cat === category;
      btn.classList.toggle('active', isActive);
      if (isActive) {
        btn.style.backgroundColor = palette.critical;
        btn.style.borderColor = palette.critical;
        btn.style.color = window.ClimaGuardColors.getContrastTextColor(palette.critical);
      } else {
        btn.style.backgroundColor = '';
        btn.style.borderColor = '';
        btn.style.color = '';
      }
    });
    updateMapLegend(category);
    const sat = SAT_IMAGERY_META[category] || SAT_IMAGERY_META.drought;
    const satTitle = document.getElementById('sat-layer-title');
    const satDesc = document.getElementById('sat-layer-desc');
    if (satTitle) satTitle.textContent = sat.title;
    if (satDesc) satDesc.textContent = sat.desc;
  }

  async function refreshDashboard(stateObj) {
    const params = new URLSearchParams({
      category: stateObj.category,
      year: stateObj.year,
      month: stateObj.month,
      state: stateObj.state,
    });

    const resp = await fetch(`/api/climate/dashboard/?${params.toString()}`);
    const data = await resp.json();
    lastDashboardData = data;

    const emptyBanner = document.getElementById('global-empty-banner');
    if (!data.has_data) {
      emptyBanner.style.display = 'block';
      emptyBanner.textContent = data.empty_message || 'No data available for the selected period.';
    } else if (data.summary_note) {
      emptyBanner.style.display = 'block';
      emptyBanner.textContent = data.summary_note;
    } else {
      emptyBanner.style.display = 'none';
    }

    const k = data.kpis || {};
    document.getElementById('kpi-total-records').textContent = fmtNum(k.total_records);
    document.getElementById('kpi-metric-summary').textContent =
      k.primary_metric_label ? `${k.primary_metric_label}: ${k.avg_primary_metric}` : 'Filtered records';
    document.getElementById('kpi-high-risk').textContent = fmtNum(k.high_risk_events);
    document.getElementById('kpi-high-risk-pct').textContent =
      k.high_risk_pct !== undefined ? `${k.high_risk_pct}% of filtered records` : '—';
    document.getElementById('kpi-states-covered').textContent =
      k.states_covered !== undefined ? `${k.states_covered} / 51` : '—';
    document.getElementById('kpi-avg-severity-sub').textContent =
      k.avg_severity !== undefined ? `Avg severity: ${Number(k.avg_severity).toFixed(3)}` : 'Avg severity: —';

    window.ClimaGuardStateLayer.updateStats(data.map_states || []);
    window.ClimaGuardCharts.renderMonthlyTrend(data.monthly_trend || [], stateObj.category);
    window.ClimaGuardCharts.renderYearlyTrend(data.yearly_trend || [], stateObj.category);

    renderEventsTable(data.recent_events || []);
    renderPriorityRiskAreas(data.map_states || [], data.category_meta);
    renderRiskLeaderboard(data.map_states || []);
    renderAIIntelligencePanel();
    renderCategoryDetailPanel(data);
  }

  function renderEventsTable(events) {
    const fullBody = document.getElementById('events-table-body');
    const overviewBody = document.getElementById('overview-events-body');
    const cat = window.ClimaGuardState.category;

    if (!events.length) {
      fullBody.innerHTML = '<tr><td colspan="7" class="cg-empty-state">No data available for the selected period.</td></tr>';
      overviewBody.innerHTML = '<tr><td colspan="5" class="cg-empty-state">No matching events.</td></tr>';
      return;
    }

    fullBody.innerHTML = events
      .map((ev) => {
        const badge = ev.risk_label
          ? window.ClimaGuardColors.renderRiskBadge(cat, 'high')
          : window.ClimaGuardColors.renderRiskBadge(cat, 'low');
        return `
          <tr>
            <td class="tabular-nums">${ev.date}</td>
            <td><strong>${ev.state_name}</strong> (${ev.state_abbr})</td>
            <td>${ev.city_name || 'Statewide'}</td>
            <td>${ev.event_type}</td>
            <td>${badge}</td>
            <td class="tabular-nums">${ev.severity_score.toFixed(3)}</td>
            <td class="tabular-nums">${ev.primary_metric}</td>
          </tr>
        `;
      })
      .join('');

    overviewBody.innerHTML = events
      .slice(0, 5)
      .map((ev) => {
        const statusBadge = ev.risk_label
          ? window.ClimaGuardColors.renderRiskBadge(cat, 'high')
          : window.ClimaGuardColors.renderRiskBadge(cat, 'low');
        return `
          <tr>
            <td><strong>${ev.state_abbr}</strong>${ev.city_name ? ` · ${ev.city_name}` : ''}</td>
            <td>${ev.event_type}</td>
            <td class="tabular-nums">${ev.date}</td>
            <td>${riskBadgeFromScore(cat, ev.severity_score)}</td>
            <td>${statusBadge}</td>
          </tr>
        `;
      })
      .join('');
  }

  function renderPriorityRiskAreas(mapStates, categoryMeta) {
    const container = document.getElementById('priority-risk-list');
    if (!mapStates || !mapStates.length) {
      container.innerHTML = '<div class="cg-empty-state">No priority risk areas for the selected filter.</div>';
      return;
    }
    const sorted = [...mapStates].sort((a, b) => b.high_risk_rate - a.high_risk_rate).slice(0, 4);
    const cat = window.ClimaGuardState.category;
    const catName = categoryMeta ? categoryMeta.name : cat;

    container.innerHTML = sorted
      .map((s) => `
        <div class="cg-priority-item">
          <div>
            <div style="font-size: 0.84rem; font-weight: 700; color: var(--cg-forest);">${s.state_name} (${s.state_abbr})</div>
            <div style="font-size: 0.73rem; color: var(--cg-text-muted);">${catName} · ${fmtNum(s.high_risk_events)} high-risk events</div>
          </div>
          <div style="text-align: right;">
            ${riskBadgeFromScore(cat, s.high_risk_rate)}
            <div style="font-size: 0.71rem; color: var(--cg-text-muted); margin-top: 2px;" class="tabular-nums">${(s.high_risk_rate * 100).toFixed(1)}% rate</div>
          </div>
        </div>
      `)
      .join('');
  }

  function renderRiskLeaderboard(mapStates) {
    const tbody = document.getElementById('risk-leaderboard-body');
    if (!mapStates || !mapStates.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="cg-empty-state">No state risk records for selected filter.</td></tr>';
      return;
    }
    const cat = window.ClimaGuardState.category;
    const sorted = [...mapStates].sort((a, b) => b.high_risk_rate - a.high_risk_rate);
    tbody.innerHTML = sorted
      .map((s) => `
        <tr>
          <td><strong>${s.state_name}</strong> (${s.state_abbr})</td>
          <td class="tabular-nums">${fmtNum(s.total_records)}</td>
          <td class="tabular-nums">${fmtNum(s.high_risk_events)}</td>
          <td class="tabular-nums">${(s.high_risk_rate * 100).toFixed(2)}%</td>
          <td class="tabular-nums">${s.avg_severity.toFixed(3)}</td>
          <td>${riskBadgeFromScore(cat, s.high_risk_rate)}</td>
        </tr>
      `)
      .join('');
  }

  async function refreshGeographySummary(stateAbbr, cityName) {
    if (!stateAbbr || stateAbbr === 'all') {
      lastGeoSummary = null;
      renderAIIntelligencePanel();
      return;
    }
    const params = new URLSearchParams({ state: stateAbbr });
    if (cityName) params.set('city', cityName);
    if (window.ClimaGuardState.year !== 'all') params.set('year', window.ClimaGuardState.year);
    if (window.ClimaGuardState.month !== 'all') params.set('month', window.ClimaGuardState.month);

    const resp = await fetch(`/api/climate/geography-summary/?${params.toString()}`);
    lastGeoSummary = await resp.json();
    renderAIIntelligencePanel();
  }

  function renderAIIntelligencePanel() {
    const bodyEl = document.getElementById('ai-intelligence-body');
    const data = lastDashboardData;
    if (!data) return;

    const catMeta = data.category_meta || {};
    const k = data.kpis || {};
    const st = window.ClimaGuardState;
    const areaLabel = lastGeoSummary
      ? (lastGeoSummary.city_name ? `${lastGeoSummary.city_name}, ${lastGeoSummary.state_name}` : lastGeoSummary.state_name)
      : 'United States (National)';

    const evidenceLabels = CATEGORY_EVIDENCE_LABELS[st.category] || [];
    const rate = k.high_risk_pct !== undefined ? k.high_risk_pct : 0;
    const palette = window.ClimaGuardColors.getPalette(st.category);
    const tierBadge = window.ClimaGuardColors.renderRiskBadge(st.category, rate / 100.0);

    const geoBreakdownHtml = lastGeoSummary && lastGeoSummary.categories
      ? `<div style="margin-top: 0.75rem; border-top: 1px solid var(--cg-border); padding-top: 0.65rem;">
          <div style="font-size: 0.73rem; font-weight: 700; color: var(--cg-forest); margin-bottom: 0.35rem;">Cross-Category Profile (${areaLabel})</div>
          ${Object.values(lastGeoSummary.categories).map((c) => `
            <div style="display:flex; justify-content:space-between; font-size:0.76rem; padding: 2px 0;">
              <span>${c.name}</span>
              <span class="tabular-nums"><strong>${fmtNum(c.high_risk_events)}</strong> / ${fmtNum(c.records)}</span>
            </div>
          `).join('')}
        </div>`
      : '';

    bodyEl.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom: 0.65rem; font-size: 0.78rem;">
        <span><strong>Category:</strong> ${catMeta.name || st.category}</span>
        <span><strong>Area:</strong> ${areaLabel}</span>
      </div>

      <div class="cg-ai-box" style="border-left: 3px solid ${palette.high};">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom: 0.25rem;">
          <span style="font-size: 0.7rem; font-weight: 700; text-transform: uppercase; color: ${palette.critical};">
            AI-Synthesized Environmental Summary
          </span>
          ${tierBadge}
        </div>
        <div style="color: var(--cg-text);">
          ${data.has_data
            ? `Across <strong>${areaLabel}</strong>, ${fmtNum(k.total_records)} verified records were analyzed for <strong>${catMeta.name}</strong>. High-risk conditions occur in <strong>${rate}%</strong> of observations, with an average severity index of <strong>${Number(k.avg_severity || 0).toFixed(3)}</strong>.`
            : 'No verified observations match the current filter period.'}
        </div>
      </div>

      <div style="font-size: 0.73rem; font-weight: 700; color: var(--cg-forest); margin-bottom: 0.4rem;">
        Verified Supporting Evidence &amp; Measurements
      </div>
      <ul class="cg-evidence-list">
        <li class="cg-evidence-item">
          <span>${evidenceLabels[0] || 'Primary Indicator'}</span>
          <strong class="tabular-nums">${k.avg_primary_metric !== undefined ? k.avg_primary_metric : '—'}</strong>
        </li>
        <li class="cg-evidence-item">
          <span>${evidenceLabels[1] || 'High-Risk Event Count'}</span>
          <strong class="tabular-nums">${fmtNum(k.high_risk_events)}</strong>
        </li>
        <li class="cg-evidence-item">
          <span>${evidenceLabels[2] || 'Geographic Coverage'}</span>
          <strong class="tabular-nums">${k.states_covered || 0} states</strong>
        </li>
      </ul>

      ${geoBreakdownHtml}

      <div style="margin-top: 0.85rem; font-size: 0.71rem; color: var(--cg-text-muted); border-top: 1px solid var(--cg-border); padding-top: 0.55rem;">
        <strong>Data Sources:</strong> ${(catMeta.data_sources || []).join(' · ')}
      </div>
    `;
  }

  function renderCategoryDetailPanel(data) {
    const el = document.getElementById('category-detail-body');
    if (!el || !data) return;
    const m = data.category_meta || {};
    const k = data.kpis || {};
    el.innerHTML = `
      <h2 style="margin:0 0 0.35rem; color: var(--cg-forest);">${m.name || data.category}</h2>
      <p style="margin:0 0 1rem; color: var(--cg-text-muted); font-size: 0.88rem;">${m.description || ''}</p>
      <div class="cg-kpi-grid" style="margin-bottom: 0;">
        <div class="cg-kpi-card"><div><div class="cg-kpi-label">Records</div><div class="cg-kpi-value tabular-nums">${fmtNum(k.total_records)}</div></div></div>
        <div class="cg-kpi-card"><div><div class="cg-kpi-label">High-Risk Events</div><div class="cg-kpi-value tabular-nums">${fmtNum(k.high_risk_events)}</div></div></div>
        <div class="cg-kpi-card"><div><div class="cg-kpi-label">${k.primary_metric_label || 'Primary Metric'}</div><div class="cg-kpi-value tabular-nums">${k.avg_primary_metric ?? '—'}</div></div></div>
        <div class="cg-kpi-card"><div><div class="cg-kpi-label">Avg Severity</div><div class="cg-kpi-value tabular-nums">${k.avg_severity !== undefined ? Number(k.avg_severity).toFixed(3) : '—'}</div></div></div>
      </div>
    `;
  }

  const WINTER_SVG_PLACEHOLDER =
    'data:image/svg+xml;utf8,' +
    encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 220">' +
      '<rect width="400" height="220" fill="#E8F0EC"/>' +
      '<g stroke="#174D36" stroke-width="3" stroke-linecap="round" opacity="0.55">' +
      '<line x1="200" y1="55" x2="200" y2="165"/>' +
      '<line x1="152" y1="82" x2="248" y2="138"/>' +
      '<line x1="248" y1="82" x2="152" y2="138"/>' +
      '</g>' +
      '<text x="200" y="198" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#174D36">Winter Weather Placeholder</text>' +
      '</svg>'
    );

  function escHtml(str) {
    const d = document.createElement('div');
    d.textContent = str == null ? '' : String(str);
    return d.innerHTML;
  }

  async function refreshNews(category, state) {
    const params = new URLSearchParams({ category });
    if (state && state !== 'all') params.set('state', state);

    const container = document.getElementById('news-container');
    const alertsWrap = document.getElementById('news-official-alerts');
    const alertsList = document.getElementById('news-alerts-list');
    const badge = document.getElementById('news-count-badge');
    const metaLine = document.getElementById('news-meta-line');

    const resp = await fetch(`/api/news/?${params.toString()}`);
    const data = await resp.json();
    lastNewsData = data;
    const items = data.items || [];

    const officialAlerts = data.alerts || items.filter((i) => i.kind === 'Official Weather Alert');
    const articles = data.articles || items.filter((i) => i.kind !== 'Official Weather Alert');

    document.getElementById('kpi-active-alerts').textContent = fmtNum(officialAlerts.length);
    document.getElementById('notif-badge-count').textContent = String(officialAlerts.length);
    const notifList = document.getElementById('notif-dropdown-list');
    notifList.innerHTML = officialAlerts.length
      ? officialAlerts.map((a) => `<div style="padding: 0.4rem 0; border-bottom: 1px solid var(--cg-border);"><strong>${escHtml(a.title)}</strong><br><span>${escHtml(a.location)}</span></div>`).join('')
      : '<div>No active NWS alerts for current filter.</div>';

    badge.textContent = `${officialAlerts.length + articles.length} items`;
    metaLine.textContent = `Category: ${data.category_name} • Scope: ${data.state_filter}`;

    if (alertsWrap && alertsList) {
      if (officialAlerts.length) {
        alertsWrap.style.display = 'block';
        alertsList.innerHTML = officialAlerts.map((a) => `
          <article class="cg-news-alert-card">
            <div class="cg-news-alert-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
                <line x1="12" y1="9" x2="12" y2="13"/>
                <line x1="12" y1="17" x2="12.01" y2="17"/>
              </svg>
            </div>
            <div style="min-width:0;flex:1;">
              <div class="cg-news-meta" style="margin-bottom:0.2rem;">
                <span class="cg-badge badge-alert">Official Alert</span>
                <span>${escHtml(a.source)}</span>
              </div>
              <h4 style="margin:0 0 0.25rem;font-size:0.9rem;">
                <a href="${escHtml(a.url)}" target="_blank" rel="noopener noreferrer" style="color:var(--cg-forest);text-decoration:none;">${escHtml(a.title)}</a>
              </h4>
              <div style="font-size:0.78rem;color:var(--cg-text-muted);">${escHtml(a.location || 'United States')} · ${escHtml((a.published_at || '').slice(0, 16))}</div>
            </div>
          </article>
        `).join('');
      } else {
        alertsWrap.style.display = 'none';
      }
    }

    if (!articles.length) {
      container.innerHTML = '<div class="cg-empty-state">No recent publisher articles found for the current filter.</div>';
      return;
    }

    container.innerHTML = articles
      .map((item) => {
        const imgSrc = item.image_url || WINTER_SVG_PLACEHOLDER;
        const placeholderBadge = item.is_placeholder
          ? '<span class="cg-badge badge-neutral" style="font-size:0.65rem;margin-left:0.35rem;">Placeholder</span>'
          : '';
        const fav = item.favicon_url
          ? `<img src="${escHtml(item.favicon_url)}" alt="" width="14" height="14" referrerpolicy="no-referrer" style="border-radius:2px;vertical-align:middle;" onerror="this.style.display='none'"> `
          : '';
        const shortDate = (item.published_at || '').slice(0, 10);
        return `
          <article class="cg-news-square-card">
            <div class="cg-news-square-img">
              <img
                src="${escHtml(imgSrc)}"
                alt="${escHtml(item.title)}"
                loading="lazy"
                referrerpolicy="no-referrer"
                onerror="this.onerror=null;this.src='${WINTER_SVG_PLACEHOLDER}';"
              >
            </div>
            <div class="cg-news-square-body">
              <div class="cg-news-square-pub">
                <span>${fav}<strong>${escHtml(item.source)}</strong>${placeholderBadge}</span>
                <span>${escHtml(shortDate)}</span>
              </div>
              <h4 class="cg-news-square-title">${escHtml(item.title)}</h4>
              <div class="cg-news-square-actions">
                <a href="${escHtml(item.url)}" target="_blank" rel="noopener noreferrer" class="cg-btn cg-btn-primary cg-news-read-btn" aria-label="Read article: ${escHtml(item.title)}">
                  Read
                </a>
              </div>
            </div>
          </article>
        `;
      })
      .join('');
  }

  async function loadGovernanceTables() {
    const [qResp, mResp] = await Promise.all([
      fetch('/api/historical/quality-reports/'),
      fetch('/api/predictions/models/'),
    ]);
    const qData = await qResp.json();
    const mData = await mResp.json();

    const qBody = document.getElementById('quality-reports-body');
    const reports = Object.values(qData.reports || {});
    qBody.innerHTML = reports
      .map((r) => {
        const minBadge = r.meets_100k_minimum
          ? '<span class="cg-badge badge-low">PASS (&ge;100k)</span>'
          : '<span class="cg-badge badge-neutral">Pending</span>';
        const range = r.date_range && r.date_range.min_date ? `${r.date_range.min_date} .. ${r.date_range.max_date}` : '—';
        return `
          <tr>
            <td><strong>${r.category}</strong></td>
            <td class="tabular-nums">${fmtNum(r.cleaned_record_count)}</td>
            <td class="tabular-nums">${range}</td>
            <td>${minBadge}</td>
          </tr>
        `;
      })
      .join('');

    const mBody = document.getElementById('prediction-status-body');
    const models = mData.models || {};
    mBody.innerHTML = Object.entries(models)
      .map(([cat, info]) => {
        const statusBadge = info.trained
          ? '<span class="cg-badge badge-low">Ready</span>'
          : '<span class="cg-badge badge-moderate">Unavailable</span>';
        const metricText = info.trained ? `${info.primary_metric}=${info.primary_metric_value}` : '—';
        return `
          <tr>
            <td><strong>${cat}</strong></td>
            <td>${info.version || '—'}</td>
            <td class="tabular-nums">${metricText}</td>
            <td>${statusBadge}</td>
          </tr>
        `;
      })
      .join('');
  }

  function exportFilteredCsv() {
    const events = (lastDashboardData && lastDashboardData.recent_events) || [];
    if (!events.length) return;
    const headers = ['date', 'state_abbr', 'state_name', 'city_name', 'event_type', 'risk_label', 'severity_score', 'primary_metric'];
    const lines = [headers.join(',')].concat(
      events.map((e) => headers.map((h) => `"${String(e[h] ?? '').replace(/"/g, '""')}"`).join(','))
    );
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `climaguard_${window.ClimaGuardState.category}_events.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function bindNavigationAndChrome() {
    document.querySelectorAll('#sidebar-nav .cg-nav-item, [data-jump-view]').forEach((el) => {
      el.addEventListener('click', () => {
        const view = el.dataset.view || el.dataset.jumpView;
        if (view) switchView(view);
      });
    });

    const sidebar = document.getElementById('cg-sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    document.getElementById('btn-sidebar-toggle').addEventListener('click', () => {
      sidebar.classList.toggle('open');
      backdrop.classList.toggle('open');
    });
    backdrop.addEventListener('click', () => {
      sidebar.classList.remove('open');
      backdrop.classList.remove('open');
    });

    // Map category pills & Category View tabs sync with Global Filter Bar
    document.querySelectorAll('#map-category-pills .cg-cat-pill, #category-view-tabs .cg-cat-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        const catEl = document.getElementById('filter-category');
        catEl.value = btn.dataset.cat;
        catEl.dispatchEvent(new Event('change'));
      });
    });

    document.getElementById('btn-map-reset-zoom').addEventListener('click', () => {
      window.ClimaGuardFilters.setStateSelection('all');
      window.ClimaGuardBaseMap.resetView();
    });

    // Dropdown toggles
    const notifDrop = document.getElementById('notif-dropdown');
    const profDrop = document.getElementById('profile-dropdown');
    document.getElementById('btn-notif-toggle').addEventListener('click', (e) => {
      e.stopPropagation();
      profDrop.classList.remove('open');
      notifDrop.classList.toggle('open');
    });
    document.getElementById('btn-profile-toggle').addEventListener('click', (e) => {
      e.stopPropagation();
      notifDrop.classList.remove('open');
      profDrop.classList.toggle('open');
    });
    document.addEventListener('click', () => {
      notifDrop.classList.remove('open');
      profDrop.classList.remove('open');
    });

    // "Other hazards" toggle: winter categories are shown by default,
    // drought/floods/heatwaves/precipitation stay behind this toggle.
    const otherToggle = document.getElementById('toggle-other-hazards');
    if (otherToggle) {
      otherToggle.addEventListener('click', () => {
        const show = document.body.classList.toggle('show-other-hazards');
        otherToggle.setAttribute('aria-expanded', String(show));
        otherToggle.textContent = show ? 'Hide other hazards' : 'Show other hazards';
      });
    }

    // Export CSV & Settings
    document.getElementById('btn-export-csv').addEventListener('click', exportFilteredCsv);
    const savedDefault = localStorage.getItem('cg_default_category');
    if (savedDefault) {
      document.getElementById('setting-default-cat').value = savedDefault;
      document.getElementById('filter-category').value = savedDefault;
      window.ClimaGuardState.category = savedDefault;
    }
    document.getElementById('btn-save-settings').addEventListener('click', () => {
      const val = document.getElementById('setting-default-cat').value;
      localStorage.setItem('cg_default_category', val);
      const msg = document.getElementById('settings-saved-msg');
      msg.style.display = 'inline';
      setTimeout(() => { msg.style.display = 'none'; }, 2000);
    });
  }

  document.addEventListener('DOMContentLoaded', async () => {
    bindNavigationAndChrome();
    leafletMap = window.ClimaGuardBaseMap.init();

    await window.ClimaGuardBoundaryManager.init(leafletMap, (stateAbbr, cityName) => {
      refreshGeographySummary(stateAbbr, cityName);
    });

    window.ClimaGuardMapFilters.init(() => {
      window.dispatchEvent(new CustomEvent('climaguard:filtersChanged', { detail: { source: 'mapMode', state: { ...window.ClimaGuardState } } }));
    });

    window.addEventListener('climaguard:filtersChanged', async (e) => {
      const st = e.detail.state;
      syncCategoryPills(st.category);
      window.ClimaGuardBoundaryManager.updateBreadcrumb();
      window.ClimaGuardBoundaryManager.syncLayersToZoom();

      await Promise.all([
        refreshDashboard(st),
        refreshGeographySummary(st.state, st.city),
        refreshNews(st.category, st.state),
        window.ClimaGuardPredictions.refresh(st.category, st.state),
      ]);
    });

    await window.ClimaGuardFilters.init();
    await loadGovernanceTables();

    const initialHash = window.location.hash.replace('#', '');
    if (initialHash && (VIEW_TITLES[initialHash] || document.getElementById(`view-${initialHash}`))) {
      switchView(initialHash);
    }

    window.addEventListener('hashchange', () => {
      const next = window.location.hash.replace('#', '');
      if (next && (VIEW_TITLES[next] || document.getElementById(`view-${next}`))) {
        switchView(next);
      }
    });
  });

  window.ClimaGuardApp = { switchView };
})();
