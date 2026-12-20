/**
 * My Next Plan + winter-capable responder briefing.
 * Plans and checklist progress are stored locally for offline use.
 */
(function () {
  const PLAN_KEY = 'climaguard_next_plan_v1';
  const INPUT_KEY = 'climaguard_next_plan_inputs_v1';
  const LEGACY_PLAN_KEY = 'climaguard_storm_plan_v1';
  const LEGACY_INPUT_KEY = 'climaguard_storm_plan_inputs_v1';
  const LAST_HAZARD_KEY = 'climaguard_next_plan_hazard_v1';
  const HAZARDS = ['winter', 'storm', 'flood', 'heat', 'drought', 'earthquake'];
  const HAZARD_ICONS = {
    winter: '❄', storm: '⛈', flood: '🌊',
    heat: '☀', drought: '💧', earthquake: '⌁',
  };

  function esc(text) {
    const div = document.createElement('div');
    div.textContent = text == null ? '' : String(text);
    return div.innerHTML;
  }

  function safeHttpUrl(value) {
    try {
      const url = new URL(String(value || ''));
      return ['https:', 'http:'].includes(url.protocol) ? url.href : '';
    } catch (err) {
      return '';
    }
  }

  function csrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  function selectedHazard() {
    const selected = document.querySelector('#storm-plan-form input[name="hazard"]:checked');
    return selected && HAZARDS.includes(selected.value) ? selected.value : 'winter';
  }

  function readForm() {
    const flags = Array.from(
      document.querySelectorAll('#storm-plan-form input[name="household"]:checked')
    ).map((el) => el.value);
    return {
      hazard: selectedHazard(),
      state: document.getElementById('plan-state').value,
      city: document.getElementById('plan-city').value.trim(),
      lat: document.getElementById('plan-lat').value,
      lon: document.getElementById('plan-lon').value,
      flags,
    };
  }

  function fillForm(inputs) {
    if (!inputs) return;
    if (HAZARDS.includes(inputs.hazard)) {
      const radio = document.querySelector(
        `#storm-plan-form input[name="hazard"][value="${inputs.hazard}"]`
      );
      if (radio) radio.checked = true;
    }
    if (inputs.state) document.getElementById('plan-state').value = inputs.state;
    document.getElementById('plan-city').value = inputs.city || '';
    document.getElementById('plan-lat').value = inputs.lat || '';
    document.getElementById('plan-lon').value = inputs.lon || '';
    document.querySelectorAll('#storm-plan-form input[name="household"]').forEach((el) => {
      el.checked = (inputs.flags || []).includes(el.value);
    });
  }

  function shareUrl(inputs) {
    const params = new URLSearchParams({
      state: inputs.state,
      hazard: inputs.hazard || 'winter',
    });
    if (inputs.city) params.set('city', inputs.city);
    if (inputs.lat && inputs.lon) {
      params.set('lat', inputs.lat);
      params.set('lon', inputs.lon);
    }
    if (inputs.flags && inputs.flags.length) params.set('flags', inputs.flags.join(','));
    return `${window.location.origin}${window.location.pathname}?${params.toString()}#plan`;
  }

  function levelClass(level) {
    if (level === 'Critical' || level === 'Act now') return 'cg-plan-level-critical';
    if (level === 'High' || level === 'Get ready') return 'cg-plan-level-high';
    if (level === 'Moderate') return 'cg-plan-level-moderate';
    return 'cg-plan-level-low';
  }

  function savedChecks(hazard) {
    try {
      return JSON.parse(localStorage.getItem(`climaguard_plan_checks_v1:${hazard}`) || '{}');
    } catch (err) {
      return {};
    }
  }

  function storeChecks(hazard, checks) {
    try {
      localStorage.setItem(`climaguard_plan_checks_v1:${hazard}`, JSON.stringify(checks));
    } catch (err) {
      // Checklist progress is a convenience; the plan remains usable if storage is blocked.
    }
  }

  function phaseItem(item, index, hazard) {
    if (typeof item === 'string') {
      return { id: `${hazard}-legacy-${index}`, action: item, why: '', priority: false };
    }
    return item || { id: `${hazard}-item-${index}`, action: '', why: '', priority: false };
  }

  function updateProgress(result) {
    const inputs = result.querySelectorAll('[data-plan-check]');
    const done = Array.from(inputs).filter((input) => input.checked).length;
    const total = inputs.length;
    const text = `${done} of ${total} done`;
    result.querySelectorAll('[data-plan-progress]').forEach((el) => {
      el.textContent = text;
    });
    result.querySelectorAll('[data-plan-progress-bar]').forEach((bar) => {
      bar.value = total ? (done / total) * 100 : 0;
      bar.setAttribute('aria-valuenow', String(total ? Math.round((done / total) * 100) : 0));
    });
  }

  function renderGuidance(plan) {
    const mount = document.getElementById('plan-guidance-sources');
    if (!mount) return;
    const sources = (plan.guidance_sources || []).map((source) => {
      const url = safeHttpUrl(source.url);
      return url
        ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(source.name)}</a>`
        : '';
    }).filter(Boolean);
    mount.innerHTML = sources.length
      ? `<p class="cg-plan-note">Official guidance: ${sources.join(' · ')}</p>`
      : '';
  }

  function renderPlan(plan, note) {
    const result = document.getElementById('plan-result');
    const actions = document.getElementById('plan-actions');
    const offlineNote = document.getElementById('plan-offline-note');
    if (note) {
      offlineNote.style.display = 'block';
      offlineNote.textContent = note;
    } else {
      offlineNote.style.display = 'none';
    }

    const hazard = HAZARDS.includes(plan.hazard) ? plan.hazard : 'winter';
    const level = plan.level || 'Low';
    const icon = HAZARD_ICONS[hazard];
    const place = plan.place || {};
    const summary = plan.summary || {};
    const alerts = Array.isArray(plan.alerts) ? plan.alerts : [];
    const alertContent = alerts.length
      ? `<section class="cg-plan-alerts" aria-labelledby="plan-alerts-title">
          <h3 id="plan-alerts-title">Active official alerts</h3>
          <ul>${alerts.map((alert) => {
            const url = safeHttpUrl(alert.url) || 'https://alerts.weather.gov/';
            return `<li><a href="${esc(url)}" target="_blank" rel="noopener noreferrer">
              <strong>${esc(alert.event)}</strong> — ${esc(alert.area || alert.headline || '')}
              <span class="cg-plan-alert-link-hint">Open official alert</span>
            </a></li>`;
          }).join('')}</ul>
        </section>`
      : (plan.alerts_available === false
        ? `<p class="cg-plan-note" role="status">${esc(plan.alerts_message || 'Live NWS alerts are unavailable; check weather.gov.')}</p>`
        : '<p class="cg-plan-note">No matching active NWS alerts were returned.</p>');

    const days = Array.isArray(plan.daily_forecast) ? plan.daily_forecast : [];
    const winterForecast = hazard === 'winter';
    const forecastHtml = days.length
      ? `<section class="cg-plan-forecast" aria-label="Seven-day forecast">
          <h3>7-day forecast</h3>
          <div class="cg-table-wrap"><table class="cg-table">
            <thead><tr>${winterForecast
              ? '<th>Date</th><th>Snow</th><th>Low</th><th>Wind chill</th><th>Gusts</th><th>Snow risk</th><th>Status</th>'
              : `<th>Date</th><th>${esc(days[0].metric_label || 'Key metric')}</th><th>Status</th>`}</tr></thead>
            <tbody>${days.map((day) => `<tr${day.dangerous ? ' class="cg-day-dangerous"' : ''}>
              <td>${esc(day.date)}</td>
              ${winterForecast
                ? `<td>${esc(day.snowfall_cm)} cm</td><td>${esc(day.temp_min_c)} °C</td>
                   <td>${esc(day.wind_chill_min_c)} °C</td><td>${esc(day.wind_gusts_kmh)} km/h</td>
                   <td>${day.snowfall_risk_score == null ? '—' : `${Math.round(day.snowfall_risk_score * 100)}%`}</td>`
                : `<td>${esc(day.metric_value)} ${esc(day.metric_unit || '')}</td>`}
              <td>${day.dangerous ? '<strong>Watch</strong>' : '—'}</td>
            </tr>`).join('')}</tbody>
          </table></div>
        </section>`
      : '';

    const checks = savedChecks(hazard);
    const mobile = window.matchMedia('(max-width: 640px)').matches;
    const groupsHtml = (plan.groups || []).map((group) => {
      const groupItems = (group.items || []).map((item, index) =>
        phaseItem(item, index, hazard)
      );
      const open = mobile
        ? ['next_24h', 'during'].includes(group.key)
        : true;
      return `<details class="cg-plan-phase" data-phase="${esc(group.key)}"${open ? ' open' : ''}>
        <summary>
          <span><strong>${esc(group.title)}</strong><small>${esc(group.time_hint || '')}</small></span>
          <span class="cg-plan-phase-count">${groupItems.length} steps</span>
        </summary>
        <ul class="cg-plan-checklist">${groupItems.map((item, index) => {
          const itemId = String(item.id || `${hazard}-${group.key}-${index}`);
          const checked = Boolean(checks[itemId]);
          return `<li class="cg-plan-check-item${item.priority ? ' is-priority' : ''}">
            <label>
              <input type="checkbox" data-plan-check data-check-id="${esc(itemId)}"${checked ? ' checked' : ''}>
              <span class="cg-plan-check-copy">
                <strong>${esc(item.action)}</strong>
                ${item.priority ? '<span class="cg-plan-priority">Priority</span>' : ''}
                ${item.why ? `<small>${esc(item.why)}</small>` : ''}
              </span>
            </label>
          </li>`;
        }).join('')}</ul>
      </details>`;
    }).join('');

    const householdText = (plan.household_labels || []).length
      ? (plan.household_labels || []).join(', ')
      : 'No household needs selected';
    const winterSummary = hazard === 'winter'
      ? `<p class="cg-plan-winter-summary">
          Seven-day snow ${esc(summary.total_snowfall_7d_cm)} cm ·
          coldest wind chill ${esc(summary.coldest_wind_chill_c)} °C
          (${esc(summary.frostbite || '')}) · strongest gusts ${esc(summary.max_wind_gusts_kmh)} km/h
        </p>`
      : '';
    const countdown = plan.hours_until_danger != null
      ? `<span class="cg-plan-countdown"><strong>Act now:</strong> forecast trigger in about ${esc(plan.hours_until_danger)} hours</span>`
      : '';
    const forecastNote = plan.forecast_available === false
      ? `<p class="cg-plan-forecast-note">${esc(plan.forecast_message || 'Forecast unavailable; this checklist is general preparedness guidance.')}</p>`
      : '';
    const modelNote = hazard === 'winter' && plan.model_risk
      ? (plan.model_risk.available
        ? `<p class="cg-plan-note">Secondary snowfall-model signal: ${esc(Math.round(plan.model_risk.peak_score * 100))}% — not a warning or guarantee.</p>`
        : `<p class="cg-plan-note">${esc(plan.model_risk.note || 'Snowfall model unavailable.')}</p>`)
      : '';
    const why = plan.why_this_risk;
    const whyHtml = hazard === 'winter' && why && why.top_factors && why.top_factors.length
      ? `<section class="cg-plan-why"><strong>Why this winter risk?</strong>
          Peak snowfall risk ${esc(Math.round(why.peak_score * 100))}% on ${esc(why.peak_date)}, driven by
          ${why.top_factors.map((factor) => esc(factor.label.toLowerCase())).join(', ')}.
          <p class="cg-plan-note">${esc(why.method)} ${esc(why.model_card_note)}</p>
        </section>`
      : '';

    result.innerHTML = `
      <header class="cg-plan-risk-banner ${levelClass(level)}">
        <span class="cg-plan-risk-icon" aria-hidden="true">${icon}</span>
        <div class="cg-plan-risk-copy">
          <p class="cg-plan-hazard-label">${esc(plan.hazard_label || hazard)}</p>
          <h3>${esc(plan.headline || 'Preparedness plan')}</h3>
          ${countdown}
        </div>
        <span class="cg-plan-level">${esc(level)} risk</span>
      </header>
      <div class="cg-plan-summary">
        <p><strong>Place:</strong> ${esc(place.place_name || '')}, ${esc(place.state_name || '')}</p>
        <p><strong>Household:</strong> ${esc(householdText)}</p>
        ${winterSummary}
        ${forecastNote}
      </div>
      <div class="cg-plan-progress">
        <div><strong>Checklist progress</strong><span data-plan-progress>0 of 0 done</span></div>
        <progress data-plan-progress-bar max="100" value="0" aria-label="Checklist completion"></progress>
      </div>
      ${alertContent}
      ${forecastHtml}
      ${modelNote}
      ${whyHtml}
      <section class="cg-plan-timeline" aria-label="Preparedness timeline">
        <h3>Action timeline</h3>
        ${groupsHtml}
      </section>
      <p class="cg-plan-note cg-plan-disclaimer-text"><strong>${esc(plan.disclaimer)}</strong></p>
      <p class="cg-plan-note">Generated ${esc((plan.generated_at || '').slice(0, 16).replace('T', ' '))} UTC ·
        ${esc(plan.forecast_source || '')} · Location: ${esc(place.location_source || '')}</p>`;

    result.querySelectorAll('[data-plan-check]').forEach((input) => {
      input.addEventListener('change', () => {
        const values = {};
        result.querySelectorAll('[data-plan-check]').forEach((checkbox) => {
          values[checkbox.dataset.checkId] = checkbox.checked;
        });
        storeChecks(hazard, values);
        updateProgress(result);
      });
    });
    updateProgress(result);
    actions.style.display = 'flex';
    const badge = document.getElementById('plan-saved-badge');
    if (badge) badge.style.display = 'inline-block';
    renderFridgeCard(plan);
    renderGuidance(plan);
    const readPlanBtn = document.getElementById('btn-read-plan');
    if (readPlanBtn && 'speechSynthesis' in window) readPlanBtn.style.display = 'inline-flex';
  }

  function renderFridgeCard(plan) {
    const sheet = document.getElementById('fridge-card-sheet');
    if (!sheet) return;
    const inputs = readForm();
    const link = shareUrl(inputs);
    let qrHtml = '';
    if (typeof window.qrcode === 'function') {
      try {
        const qr = window.qrcode(0, 'M');
        qr.addData(link);
        qr.make();
        qrHtml = qr.createSvgTag({ cellSize: 3, margin: 2 });
      } catch (err) {
        qrHtml = '';
      }
    }
    const topItems = (plan.groups || [])
      .flatMap((group) => group.items || [])
      .slice(0, 5)
      .map((item, index) => {
        const normalized = phaseItem(item, index, plan.hazard || 'winter');
        return `<li>${esc(normalized.action || item)}</li>`;
      }).join('');
    const place = plan.place || {};
    sheet.innerHTML = `
      <div class="cg-fridge-head">
        <div><strong>ClimaGuard USA — ${esc(plan.hazard_label || 'Preparedness')} Plan</strong><br>
          <span>${esc(place.place_name || '')}, ${esc(place.state_name || '')} · <strong>${esc(plan.level)}</strong></span></div>
        <div class="cg-fridge-qr">${qrHtml}<div>Scan to open plan</div></div>
      </div>
      <p>${esc(plan.headline || '')}</p>
      <div class="cg-fridge-cols">
        <div><strong>Key Actions</strong><ul>${topItems}</ul></div>
        <div><strong>Emergency Resources</strong><ul>
          <li><strong>911</strong> — Life-threatening emergency</li>
          <li><strong>211</strong> — Local community services</li>
          <li><strong>weather.gov</strong> — Official weather alerts</li>
          <li><strong>Ready.gov</strong> — Preparedness information</li>
        </ul></div>
      </div>`;
  }

  function savePlan(plan, inputs) {
    try {
      localStorage.setItem(`${PLAN_KEY}_${inputs.hazard}`, JSON.stringify(plan));
      localStorage.setItem(`${INPUT_KEY}_${inputs.hazard}`, JSON.stringify(inputs));
      localStorage.setItem(LAST_HAZARD_KEY, inputs.hazard);
      if (inputs.hazard === 'winter') {
        localStorage.setItem(LEGACY_PLAN_KEY, JSON.stringify(plan));
        localStorage.setItem(LEGACY_INPUT_KEY, JSON.stringify(inputs));
      }
    } catch (err) {
      // Storage can be blocked or full; the generated plan remains visible.
    }
  }

  function loadSavedPlan(hazard) {
    try {
      let plan = JSON.parse(localStorage.getItem(`${PLAN_KEY}_${hazard}`) || 'null');
      let inputs = JSON.parse(localStorage.getItem(`${INPUT_KEY}_${hazard}`) || 'null');
      if (hazard === 'winter' && !plan) {
        plan = JSON.parse(localStorage.getItem(LEGACY_PLAN_KEY) || 'null');
        inputs = JSON.parse(localStorage.getItem(LEGACY_INPUT_KEY) || 'null');
      }
      return { plan, inputs };
    } catch (err) {
      return { plan: null, inputs: null };
    }
  }

  function showLoading() {
    document.getElementById('plan-result').innerHTML = `
      <div class="cg-plan-skeleton" aria-label="Building your plan">
        <span></span><span></span><span></span><span></span>
      </div>`;
  }

  async function generatePlan(inputs) {
    const btn = document.getElementById('btn-build-plan');
    btn.disabled = true;
    btn.textContent = 'Building your plan…';
    showLoading();
    try {
      const resp = await fetch('/api/plan/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
        body: JSON.stringify({
          hazard: inputs.hazard,
          state: inputs.state,
          city: inputs.city || null,
          lat: inputs.lat || null,
          lon: inputs.lon || null,
          flags: inputs.flags,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || 'Plan service unavailable.');
      renderPlan(data, null);
      savePlan(data, inputs);
      window.history.replaceState(null, '', shareUrl(inputs));
    } catch (err) {
      const saved = loadSavedPlan(inputs.hazard);
      if (saved.plan) {
        renderPlan(saved.plan,
          'Forecast service unavailable — showing your saved plan from ' +
          (saved.plan.generated_at || '').slice(0, 16).replace('T', ' ') + ' UTC.');
      } else {
        document.getElementById('plan-result').innerHTML =
          `<div class="cg-plan-error" role="alert">
            <strong>Forecast unavailable; here is general preparedness guidance.</strong>
            <p>${esc(err.message)} Check official alerts and try again. In an emergency, call 911.</p>
          </div>`;
      }
    } finally {
      btn.disabled = false;
      btn.textContent = 'Make my plan';
    }
  }

  // ---- Responder briefing ---------------------------------------------
  let briefingLoaded = false;
  async function loadBriefing() {
    if (briefingLoaded) return;
    briefingLoaded = true;
    const el = document.getElementById('responder-result');
    el.innerHTML = '<div class="cg-empty-state">Loading briefing…</div>';
    try {
      const resp = await fetch('/api/plan/responder-briefing/');
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || 'Briefing unavailable.');
      document.getElementById('responder-meta').textContent =
        `${data.period_start} to ${data.period_end} · ${data.sources} · ` +
        `${data.alerts_count} active winter alerts nationally`;
      const rows = data.states.map((state, index) =>
        `<tr><td>${index + 1}</td><td><strong>${esc(state.state_name)}</strong></td>` +
        `<td>${state.peak_risk_score == null ? '—' : Math.round(state.peak_risk_score * 100) + '%'} (${esc(state.peak_risk_level)})</td>` +
        `<td>${esc(state.total_snowfall_7d_cm)} cm</td><td>${esc(state.max_wind_gust_kmh)} km/h</td>` +
        `<td>${state.winter_alerts && state.winter_alerts.length
          ? `<strong>${esc(state.winter_alerts.join(', '))}</strong>` : 'None'}</td></tr>` +
        `<tr class="cg-briefing-summary"><td></td><td colspan="5">${esc(state.summary)}</td></tr>`
      ).join('');
      const why = data.why_this_risk;
      const whyHtml = why && why.top_factors && why.top_factors.length
        ? `<div class="cg-plan-why"><strong>Why is ${esc(why.state_name)} top risk?</strong>
            Peak score ${Math.round(why.peak_score * 100)}% on ${esc(why.peak_date)}, driven by:
            ${why.top_factors.map((factor) => esc(factor.label.toLowerCase())).join(', ')}.
            <div class="cg-plan-note">${esc(why.method)} ${esc(why.model_card_note)}</div></div>`
        : '';
      el.innerHTML =
        '<div class="cg-table-wrap"><table class="cg-table"><thead><tr>' +
        '<th>#</th><th>State</th><th>Peak snow risk</th><th>7-day snow</th><th>Gusts</th><th>NWS winter alerts</th>' +
        `</tr></thead><tbody>${rows}</tbody></table></div>${whyHtml}` +
        `<p class="cg-plan-note"><strong>${esc(data.disclaimer)}</strong></p>`;
    } catch (err) {
      briefingLoaded = false;
      el.innerHTML = `<div class="cg-empty-state">${esc(err.message)}</div>`;
    }
  }

  function hazardForCategory(category) {
    const categories = {
      snowfall: 'winter',
      storms: 'storm',
      floods: 'flood',
      precipitation: 'flood',
      heatwaves: 'heat',
      drought: 'drought',
    };
    return categories[category] || 'winter';
  }

  function neighborCheckIn(hazard, place) {
    const messages = {
      winter: 'Winter weather is coming. Do you have heat, supplies, and a way to get help if roads close? I can check in again later.',
      storm: 'Strong storm winds may affect us. Do you have a safe interior shelter and a charged phone? Let me know if you need help securing anything.',
      flood: 'Heavy rain or flooding may affect us. Do you have a way to reach higher ground, and transport for everyone and your pets if needed?',
      heat: 'Heat is coming—do you have drinking water and a cool place? I can help you reach a cooling center or check in during the hottest hours.',
      drought: 'Water supplies may be limited. Do you have enough safe drinking water, and do you know where local water support is available?',
      earthquake: 'I’m checking in about earthquake preparedness. Do you have a go-bag and a safe place? Let’s agree to check in after any shaking.',
    };
    return `Hi${place ? `, checking in near ${place}` : ''}: ${messages[hazard] || messages.winter}`;
  }

  function rememberHazard(hazard) {
    if (!HAZARDS.includes(hazard)) return;
    const radio = document.querySelector(
      `#storm-plan-form input[name="hazard"][value="${hazard}"]`
    );
    if (radio) radio.checked = true;
    try {
      localStorage.setItem(LAST_HAZARD_KEY, hazard);
    } catch (err) {
      // Hazard selection still works for the current page if storage is blocked.
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('storm-plan-form');
    if (!form) return;

    const params = new URLSearchParams(window.location.search);
    let initialHazard = params.get('hazard');
    if (!HAZARDS.includes(initialHazard)) {
      try {
        initialHazard = localStorage.getItem(LAST_HAZARD_KEY);
      } catch (err) {
        initialHazard = null;
      }
    }
    rememberHazard(HAZARDS.includes(initialHazard) ? initialHazard : 'winter');

    form.querySelectorAll('input[name="hazard"]').forEach((radio) => {
      radio.addEventListener('change', () => {
        rememberHazard(radio.value);
        const saved = loadSavedPlan(radio.value);
        if (saved.plan) {
          renderPlan(saved.plan, 'Showing this hazard’s saved plan. Build again for a fresh forecast.');
        } else {
          document.getElementById('plan-result').innerHTML =
            '<div class="cg-empty-state">Build a new plan for this hazard to see its tailored checklist.</div>';
          document.getElementById('plan-actions').style.display = 'none';
        }
      });
    });

    // Capture before the dashboard switches views so Overview's category can
    // choose the matching hazard without affecting direct/shared links.
    document.addEventListener('click', (event) => {
      const target = event.target.closest('[data-view="plan"], [data-jump-view="plan"]');
      const overview = document.getElementById('view-overview');
      if (target && overview && overview.classList.contains('active')) {
        const category = window.ClimaGuardState ? window.ClimaGuardState.category : null;
        rememberHazard(hazardForCategory(category));
      }
    }, true);

    form.addEventListener('submit', (event) => {
      event.preventDefault();
      generatePlan(readForm());
    });

    document.getElementById('btn-print-plan').addEventListener('click', () => window.print());
    const fridgeBtn = document.getElementById('btn-fridge-card');
    if (fridgeBtn) {
      fridgeBtn.addEventListener('click', () => {
        document.body.classList.add('cg-print-fridge');
        window.print();
        setTimeout(() => document.body.classList.remove('cg-print-fridge'), 500);
      });
    }
    const readPlanBtn = document.getElementById('btn-read-plan');
    if (readPlanBtn && 'speechSynthesis' in window) {
      readPlanBtn.addEventListener('click', () => {
        window.speechSynthesis.cancel();
        const saved = loadSavedPlan(selectedHazard());
        const plan = saved.plan;
        if (!plan) return;
        const items = (plan.groups || [])
          .flatMap((group) => group.items || [])
          .slice(0, 6)
          .map((item, index) => phaseItem(item, index, plan.hazard || 'winter').action)
          .join('. ');
        const place = plan.place || {};
        const utterance = new SpeechSynthesisUtterance(
          `My ${plan.hazard_label || 'preparedness'} plan for ${place.place_name || ''}, ` +
          `${place.state_name || ''}. Level: ${plan.level}. ${plan.headline}. ` +
          `Key actions: ${items}. In an emergency, call 911.`
        );
        window.speechSynthesis.speak(utterance);
      });
    }
    document.getElementById('btn-copy-plan-link').addEventListener('click', async () => {
      const url = shareUrl(readForm());
      try {
        await navigator.clipboard.writeText(url);
      } catch (err) {
        window.prompt('Copy your plan link:', url);
      }
      const msg = document.getElementById('plan-copy-msg');
      msg.style.display = 'inline';
      setTimeout(() => { msg.style.display = 'none'; }, 2500);
    });
    document.getElementById('btn-neighbor-checkin').addEventListener('click', async () => {
      const inputs = readForm();
      const saved = loadSavedPlan(inputs.hazard);
      const place = saved.plan && saved.plan.place
        ? `${saved.plan.place.place_name}, ${saved.plan.place.state_name}`
        : inputs.state;
      const message = neighborCheckIn(inputs.hazard, place);
      try {
        await navigator.clipboard.writeText(message);
      } catch (err) {
        window.prompt('Copy this neighbor check-in message:', message);
      }
      const status = document.getElementById('plan-copy-msg');
      status.textContent = 'Neighbor check-in copied!';
      status.style.display = 'inline';
      setTimeout(() => {
        status.style.display = 'none';
        status.textContent = 'Copied!';
      }, 2500);
    });
    const printBriefing = document.getElementById('btn-print-briefing');
    if (printBriefing) printBriefing.addEventListener('click', () => window.print());

    if (params.get('state')) {
      const inputs = {
        hazard: HAZARDS.includes(params.get('hazard')) ? params.get('hazard') : 'winter',
        state: params.get('state'),
        city: params.get('city') || '',
        lat: params.get('lat') || '',
        lon: params.get('lon') || '',
        flags: (params.get('flags') || '').split(',').filter(Boolean),
      };
      fillForm(inputs);
      generatePlan(inputs);
    } else {
      const saved = loadSavedPlan(selectedHazard());
      if (saved.inputs) fillForm(saved.inputs);
      if (saved.plan) {
        renderPlan(saved.plan, navigator.onLine
          ? 'Showing your saved plan. Generate again for a fresh forecast.'
          : 'Offline — showing your saved plan.');
      }
    }

    document.querySelectorAll('[data-view="responder"], [data-jump-view="responder"]')
      .forEach((el) => el.addEventListener('click', loadBriefing));
    if (window.location.hash === '#responder') loadBriefing();
  });
})();
