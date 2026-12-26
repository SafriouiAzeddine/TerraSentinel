/**
 * TerraSentinel — Environmental Intelligence and Climate Risk Monitoring Platform.
 * Preserves all existing backend API contracts without modifying backend logic.
 */
(function () {
  const VIEW_TITLES = {
    overview: 'TerraSentinel',
    plan: 'My Next Plan',
    responder: 'First-Responder Briefing',
    map: 'Intelligence Map Explorer',
    historical: 'Historical Climate Analysis',
    predictions: 'Predictions & 7-Day Forecasts',
    news: 'Weather News & Alerts',
    community: 'Community Alerts',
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
  let lastMapStates = [];
  let lastCategoryMeta = null;

  function fmtNum(val) {
    return val !== null && val !== undefined ? Number(val).toLocaleString() : '—';
  }

  function riskBadgeFromScore(category, score) {
    return window.ClimaGuardColors.renderRiskBadge(category, Number(score));
  }

  function updateMapLegend(category) {
    const palette = window.ClimaGuardColors.getPalette(category);
    const scale = window.ClimaGuardStateLayer.getScale();
    const mode = window.ClimaGuardState.mapMode;
    const levelItems = document.querySelectorAll('[data-legend-level]');
    const noEvents = document.getElementById('legend-no-events');
    const note = document.getElementById('map-legend-note');
    levelItems.forEach((item) => {
      const level = item.dataset.legendLevel;
      item.querySelector('.cg-legend-dot').style.backgroundColor = palette[level];
      item.style.display = scale.noData ? 'none' : '';
      const label = item.querySelector('.cg-legend-label');
      if (mode === 'predicted') {
        const labels = {
          low: 'Low (<20%)',
          moderate: 'Moderate (20–40%)',
          high: 'High (40–65%)',
          critical: 'Critical (≥65%)',
        };
        label.textContent = labels[level];
      } else {
        const labels = {
          low: 'Low (0–25% max)',
          moderate: 'Moderate (25–50% max)',
          high: 'High (50–75% max)',
          critical: 'Critical (≥75% max)',
        };
        label.textContent = labels[level];
      }
    });
    if (noEvents) noEvents.style.display = scale.noData ? '' : 'none';
    const noEventsDot = document.getElementById('legend-dot-none');
    if (noEventsDot) noEventsDot.style.backgroundColor = '#D4D2C3';
    if (note) {
      note.textContent = scale.noData
        ? 'No events in the current filtered data.'
        : mode === 'predicted'
          ? '7-day forecast risk probabilities.'
          : `Historical values normalized against the current filtered maximum (${Number(scale.max).toPrecision(3)}).`;
    }
  }

  function switchView(viewId, updateHash = true) {
    const target = VIEW_TITLES[viewId] && document.getElementById(`view-${viewId}`) ? viewId : 'overview';
    document.querySelectorAll('.cg-view-section').forEach((sec) => {
      sec.classList.toggle('active', sec.id === `view-${target}`);
    });
    document.querySelectorAll('#sidebar-nav .cg-nav-item').forEach((btn) => {
      const active = btn.dataset.view === target;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-current', active ? 'page' : 'false');
    });
    const labelEl = document.getElementById('topbar-section-label');
    if (labelEl) labelEl.textContent = VIEW_TITLES[target] || 'TerraSentinel';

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
    if (updateHash && window.location.hash !== `#${target}`) {
      window.location.hash = target;
    }
  }

  function syncCategoryPills(category) {
    const palette = window.ClimaGuardColors.getPalette(category);
    document.querySelectorAll('#map-category-pills .cg-cat-pill').forEach((btn) => {
      const isActive = btn.dataset.cat === category;
      btn.classList.toggle('active', isActive);
      btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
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

    lastMapStates = data.map_states || [];
    lastCategoryMeta = data.category_meta || null;
    window.ClimaGuardStateLayer.updateStats(lastMapStates);
    updateMapLegend(stateObj.category);
    window.ClimaGuardCharts.renderMonthlyTrend(data.monthly_trend || [], stateObj.category);
    window.ClimaGuardCharts.renderYearlyTrend(data.yearly_trend || [], stateObj.category);

    renderEventsTable(data.recent_events || []);
    renderPriorityRiskAreas(lastMapStates, lastCategoryMeta);
    renderAIIntelligencePanel();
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
    const scores = window.ClimaGuardStateLayer.getCurrentScores();
    const scale = window.ClimaGuardStateLayer.getScale();
    if (!scores.length || scale.noData) {
      container.innerHTML = '<div class="cg-empty-state">No priority risk areas for the selected filter.</div>';
      return;
    }
    const sorted = scores
      .filter((state) => Number.isFinite(Number(state.score)))
      .sort((a, b) => Number(b.score) - Number(a.score))
      .slice(0, 4);
    const cat = window.ClimaGuardState.category;
    const catName = categoryMeta ? categoryMeta.name : cat;
    const mode = window.ClimaGuardState.mapMode;
    const metricName = mode === 'predicted'
      ? 'Peak predicted risk'
      : mode === 'risk'
        ? 'High-risk rate'
        : 'Average severity';

    container.innerHTML = sorted
      .map((state) => {
        const score = Number(state.score);
        const level = window.ClimaGuardStateLayer.getLevelForScore(score, mode);
        const actualValue = mode === 'observed'
          ? score.toFixed(4)
          : `${(score * 100).toFixed(1)}%`;
        const relativeValue = mode === 'predicted'
          ? actualValue
          : `${(score / scale.max * 100).toFixed(1)}% of filtered max`;
        return `
        <div class="cg-priority-item">
          <div>
            <div style="font-size: 0.84rem; font-weight: 700; color: var(--cg-forest);">${escHtml(state.state_name)} (${escHtml(state.state_abbr)})</div>
            <div style="font-size: 0.73rem; color: var(--cg-text-muted);">${escHtml(catName)} · ${metricName}</div>
          </div>
          <div style="text-align: right;">
            ${level ? window.ClimaGuardColors.renderRiskBadge(cat, level) : ''}
            <div style="font-size: 0.71rem; color: var(--cg-text-muted); margin-top: 2px;" class="tabular-nums">${actualValue} · ${relativeValue}</div>
          </div>
        </div>
      `;
      })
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
    const riskLevel = window.ClimaGuardColors.levelFromScore(rate / 100.0);
    const primaryMetricLabel =
      k.primary_metric_label || catMeta.primary_metric_label || evidenceLabels[0] || 'Primary indicator';

    const geoBreakdownHtml = lastGeoSummary && lastGeoSummary.categories
      ? `<div class="cg-ai-geo-breakdown">
          <div>Cross-Category Profile (${escHtml(areaLabel)})</div>
          ${Object.values(lastGeoSummary.categories).map((c) => `
            <div>
              <span>${escHtml(c.name)}</span>
              <span class="tabular-nums"><strong>${fmtNum(c.high_risk_events)}</strong> / ${fmtNum(c.records)}</span>
            </div>
          `).join('')}
        </div>`
      : '';

    bodyEl.innerHTML = `
      <section class="cg-ai-meta" aria-label="Environmental context">
        <div class="cg-ai-context-item">
          <span class="cg-ai-context-icon" aria-hidden="true">⌁</span>
          <div><span>Selected hazard</span><strong>${escHtml(catMeta.name || st.category)}</strong></div>
        </div>
        <div class="cg-ai-context-item">
          <span class="cg-ai-context-icon" aria-hidden="true">◎</span>
          <div><span>Geographic area</span><strong>${escHtml(areaLabel)}</strong></div>
        </div>
      </section>

      <section class="cg-ai-box" style="border-left-color: ${palette.high};">
        <strong class="cg-ai-summary-label">AI-Synthesized Environmental Summary</strong>
        <div class="cg-ai-summary-copy">
          ${data.has_data
            ? `Across <strong>${escHtml(areaLabel)}</strong>, <strong>${fmtNum(k.total_records)}</strong> verified observations were analyzed for <strong>${escHtml(catMeta.name)}</strong>. High-risk conditions occur in <strong>${escHtml(rate)}%</strong> of observations, with an average severity index of <strong>${Number(k.avg_severity || 0).toFixed(3)}</strong>.`
            : 'No verified observations match the current filter period.'}
        </div>
      </section>

      <section class="cg-ai-evidence" aria-label="Supporting evidence and measurements">
        <h3>Verified Supporting Evidence &amp; Measurements</h3>
        <ul class="cg-evidence-list">
          <li class="cg-evidence-item">
            <span class="cg-ai-metric-label">${escHtml(primaryMetricLabel)}</span>
            <strong>${k.avg_primary_metric === undefined ? '—' : fmtNum(k.avg_primary_metric)}<small>${escHtml(catMeta.unit || '')}</small></strong>
          </li>
          <li class="cg-evidence-item">
            <span class="cg-ai-metric-label">High-risk events</span>
            <strong>${fmtNum(k.high_risk_events)}<small>events</small></strong>
          </li>
          <li class="cg-evidence-item">
            <span class="cg-ai-metric-label">Geographic coverage</span>
            <strong>${fmtNum(k.states_covered)}<small>states covered</small></strong>
          </li>
        </ul>
      </section>

      <section class="cg-ai-risk" style="--cg-ai-risk-color: ${palette[riskLevel]};" aria-label="Current risk level">
        <div class="cg-ai-risk-heading"><span class="cg-ai-risk-indicator" aria-hidden="true">●</span>Current risk level</div>
        <div class="cg-ai-risk-badge">${tierBadge}</div>
        <strong class="cg-ai-risk-value">${escHtml(rate)}%</strong>
        <p class="cg-ai-risk-copy">of observations in the high-risk band</p>
      </section>

      ${geoBreakdownHtml}

      <div class="cg-ai-sources">
        <strong>Data Sources:</strong> ${escHtml((catMeta.data_sources || []).join(' · '))}
      </div>
    `;
  }

  function escHtml(str) {
    const d = document.createElement('div');
    d.textContent = str == null ? '' : String(str);
    return d.innerHTML;
  }

  function safeHttpUrl(value) {
    if (typeof value !== 'string' || !/^https?:\/\//i.test(value.trim())) return '';
    try {
      const url = new URL(value.trim());
      return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : '';
    } catch (err) {
      return '';
    }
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
      ? `${officialAlerts.map((a) => {
        const href = safeHttpUrl(a.url) || 'https://alerts.weather.gov/';
        return `<a class="cg-notif-alert-link" href="${escHtml(href)}" target="_blank" rel="noopener noreferrer">` +
          `<strong>${escHtml(a.title)}</strong><br><span>${escHtml(a.location || 'United States')}</span></a>`;
      }).join('')}`
      : '<div>No active NWS alerts for current filter.</div>';
    notifList.innerHTML += '<a class="cg-notif-view-all" href="#news" data-view="news">View all weather news &amp; alerts</a>';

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
                <a href="${escHtml(safeHttpUrl(a.url) || 'https://alerts.weather.gov/')}" target="_blank" rel="noopener noreferrer" style="color:var(--cg-forest);text-decoration:none;">${escHtml(a.title)}</a>
              </h4>
              <div style="font-size:0.78rem;color:var(--cg-text-muted);">${escHtml(a.location || 'United States')} · ${escHtml((a.published_at || '').slice(0, 16))}</div>
            </div>
          </article>
        `).join('');
      } else {
        alertsWrap.style.display = 'none';
      }
    }

    const realArticles = articles.filter((item) => safeHttpUrl(item.image_url) && safeHttpUrl(item.url));
    if (!realArticles.length) {
      container.innerHTML = '<div class="cg-empty-state">Unable to load US environmental news right now. Please try again shortly.</div>';
      return;
    }

    container.innerHTML = realArticles
      .map((item) => {
        const faviconUrl = safeHttpUrl(item.favicon_url);
        const fav = faviconUrl
          ? `<img src="${escHtml(faviconUrl)}" alt="" width="14" height="14" referrerpolicy="no-referrer" style="border-radius:2px;vertical-align:middle;" onerror="this.style.display='none'"> `
          : '';
        const shortDate = (item.published_at || '').slice(0, 10);
        const articleUrl = safeHttpUrl(item.url);
        return `
          <article class="cg-news-square-card">
            <div class="cg-news-square-img">
              <img
                src="${escHtml(safeHttpUrl(item.image_url))}"
                alt="${escHtml(item.title)}"
                loading="lazy"
                referrerpolicy="no-referrer"
                onerror="this.closest('.cg-news-square-card').style.display='none';"
              >
            </div>
            <div class="cg-news-square-body">
              <div class="cg-news-square-pub">
                <span>${fav}<strong>${escHtml(item.source)}</strong></span>
                <span>${escHtml(shortDate)}</span>
              </div>
              <h4 class="cg-news-square-title"><a href="${escHtml(articleUrl)}" target="_blank" rel="noopener noreferrer">${escHtml(item.title)}</a></h4>
              <div class="cg-news-square-actions">
                <a href="${escHtml(articleUrl)}" target="_blank" rel="noopener noreferrer" class="cg-btn cg-btn-primary cg-news-read-btn" aria-label="Read article: ${escHtml(item.title)}">
                  Read
                </a>
              </div>
            </div>
          </article>
        `;
      })
      .join('');
  }

  function selectMapCategory(nextCat) {
    if (!nextCat) return;
    const hasOfficial = !window.ClimaGuardCategoryMap || window.ClimaGuardCategoryMap.hasOfficialData(nextCat);
    window.ClimaGuardState.mapCategory = nextCat;
    try { localStorage.setItem('cg_map_category', nextCat); } catch (err) { /* ignore */ }

    if (hasOfficial) {
      const catEl = document.getElementById('filter-category');
      window.ClimaGuardState.category = nextCat;
      if (catEl) {
        catEl.value = nextCat;
        catEl.dispatchEvent(new Event('change'));
        return;
      }
    }
    syncCategoryPills(nextCat);
    window.dispatchEvent(new CustomEvent('climaguard:filtersChanged', {
      detail: { source: 'mapPill', skipOfficialFetch: !hasOfficial, state: { ...window.ClimaGuardState } },
    }));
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
      if (leafletMap) setTimeout(() => leafletMap.invalidateSize(), 260);
    });
    backdrop.addEventListener('click', () => {
      sidebar.classList.remove('open');
      backdrop.classList.remove('open');
      if (leafletMap) setTimeout(() => leafletMap.invalidateSize(), 260);
    });

    let resizeTimer = null;
    window.addEventListener('resize', () => {
      if (!leafletMap) return;
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => leafletMap.invalidateSize(), 150);
    });

    // Map category pills sync with Global Filter Bar
    document.querySelectorAll('#map-category-pills .cg-cat-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectMapCategory(btn.dataset.cat);
      });
    });

    document.getElementById('btn-map-reset-zoom').addEventListener('click', () => {
      window.ClimaGuardFilters.setStateSelection('all');
      window.ClimaGuardBaseMap.resetView();
    });

    // Dropdown toggles
    const notifDrop = document.getElementById('notif-dropdown');
    const profDrop = document.getElementById('profile-dropdown');
    document.getElementById('notif-dropdown-list').addEventListener('click', (e) => {
      const link = e.target.closest('a[data-view]');
      if (!link) return;
      e.preventDefault();
      switchView(link.dataset.view);
      notifDrop.classList.remove('open');
    });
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

    // Settings & persisted map category
    const savedDefault = localStorage.getItem('cg_default_category');
    if (savedDefault) {
      document.getElementById('setting-default-cat').value = savedDefault;
      document.getElementById('filter-category').value = savedDefault;
      window.ClimaGuardState.category = savedDefault;
      window.ClimaGuardState.mapCategory = savedDefault;
    }
    const savedMapCat = localStorage.getItem('cg_map_category');
    if (savedMapCat) {
      window.ClimaGuardState.mapCategory = savedMapCat;
      if (!window.ClimaGuardCategoryMap || window.ClimaGuardCategoryMap.hasOfficialData(savedMapCat)) {
        document.getElementById('filter-category').value = savedMapCat;
        window.ClimaGuardState.category = savedMapCat;
      }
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
    window.addEventListener('climaguard:mapDataChanged', () => {
      updateMapLegend(window.ClimaGuardState.category);
      renderPriorityRiskAreas(lastMapStates, lastCategoryMeta);
    });

    // Register filter listener FIRST so category/state clicks always update
    // the map, Priority Risk Areas, Environmental Trends, and Recent Events
    // even if another widget fails or loads slowly.
    window.addEventListener('climaguard:filtersChanged', async (e) => {
      const st = e.detail.state;
      const activeMapCat = st.mapCategory || st.category;
      syncCategoryPills(activeMapCat);
      if (window.ClimaGuardBoundaryManager) {
        try {
          window.ClimaGuardBoundaryManager.updateBreadcrumb();
          window.ClimaGuardBoundaryManager.syncLayersToZoom();
        } catch (err) {
          // Non-fatal if map is still initializing
        }
      }

      if (e.detail && e.detail.skipOfficialFetch) {
        return;
      }

      await Promise.allSettled([
        refreshDashboard(st),
        refreshGeographySummary(st.state, st.city),
        refreshNews(st.category, st.state),
        window.ClimaGuardPredictions && window.ClimaGuardPredictions.refresh(st.category, st.state),
      ]);
    });

    window.ClimaGuardMapFilters.init(() => {
      window.dispatchEvent(new CustomEvent('climaguard:filtersChanged', { detail: { source: 'mapMode', state: { ...window.ClimaGuardState } } }));
    });

    const initialHash = window.location.hash.replace('#', '');
    switchView(initialHash || 'overview', false);
    if (initialHash && !VIEW_TITLES[initialHash]) {
      history.replaceState(null, '', '#overview');
    }

    window.addEventListener('hashchange', () => {
      const next = window.location.hash.replace('#', '');
      switchView(next || 'overview', false);
    });

    try {
      leafletMap = window.ClimaGuardBaseMap.init();
      await window.ClimaGuardBoundaryManager.init(leafletMap, (stateAbbr, cityName) => {
        refreshGeographySummary(stateAbbr, cityName);
      });
    } catch (err) {
      // Continue loading dashboard data even if map boundaries fail
    }

    await window.ClimaGuardFilters.init();
  });

  window.ClimaGuardApp = { switchView, selectMapCategory };
})();
