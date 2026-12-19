/**
 * My Storm Plan + Responder Briefing frontend.
 *
 * - Submits the household form to POST /api/plan/ and renders the
 *   time-ordered checklist.
 * - Saves the last plan (and the form answers) to localStorage, so it
 *   reopens instantly and works fully offline.
 * - Shareable link: the answers are encoded in the URL query string
 *   (?state=MN&city=...&flags=elderly,pets#plan); opening such a link
 *   regenerates the same plan.
 * - Responder briefing loads lazily the first time its view is opened.
 */
(function () {
  const PLAN_KEY = 'climaguard_storm_plan_v1';
  const INPUT_KEY = 'climaguard_storm_plan_inputs_v1';

  function esc(text) {
    const div = document.createElement('div');
    div.textContent = text == null ? '' : String(text);
    return div.innerHTML;
  }

  function csrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  function readForm() {
    const flags = Array.from(
      document.querySelectorAll('#storm-plan-form input[name="household"]:checked')
    ).map((el) => el.value);
    return {
      state: document.getElementById('plan-state').value,
      city: document.getElementById('plan-city').value.trim(),
      lat: document.getElementById('plan-lat').value,
      lon: document.getElementById('plan-lon').value,
      flags,
    };
  }

  function fillForm(inputs) {
    if (!inputs) return;
    if (inputs.state) document.getElementById('plan-state').value = inputs.state;
    document.getElementById('plan-city').value = inputs.city || '';
    document.getElementById('plan-lat').value = inputs.lat || '';
    document.getElementById('plan-lon').value = inputs.lon || '';
    document.querySelectorAll('#storm-plan-form input[name="household"]').forEach((el) => {
      el.checked = (inputs.flags || []).includes(el.value);
    });
  }

  function shareUrl(inputs) {
    const params = new URLSearchParams({ state: inputs.state });
    if (inputs.city) params.set('city', inputs.city);
    if (inputs.lat && inputs.lon) {
      params.set('lat', inputs.lat);
      params.set('lon', inputs.lon);
    }
    if (inputs.flags && inputs.flags.length) params.set('flags', inputs.flags.join(','));
    return `${window.location.origin}${window.location.pathname}?${params.toString()}#plan`;
  }

  function levelClass(level) {
    if (level === 'Act now') return 'cg-plan-level-red';
    if (level === 'Get ready') return 'cg-plan-level-amber';
    return 'cg-plan-level-green';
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

    const s = plan.summary || {};
    const alertsHtml = (plan.alerts && plan.alerts.length)
      ? '<div class="cg-winter-banner cg-winter-banner-red" style="margin:0.8rem 0;">' +
        '<strong>Active NWS winter alerts for ' + esc(plan.place.state_name) + ':</strong>' +
        '<ul class="cg-winter-list">' +
        plan.alerts.map((a) =>
          `<li><strong>${esc(a.event)}</strong> — ${esc(a.area)}</li>`).join('') +
        '</ul></div>'
      : '';

    const dailyRows = (plan.daily_forecast || []).map((d) =>
      `<tr${d.dangerous ? ' class="cg-day-dangerous"' : ''}>` +
      `<td>${esc(d.date)}</td><td>${d.snowfall_cm} cm</td>` +
      `<td>${d.temp_min_c} °C</td><td>${d.wind_chill_min_c} °C</td>` +
      `<td>${d.wind_gusts_kmh} km/h</td>` +
      `<td>${d.snowfall_risk_score == null ? '—' : Math.round(d.snowfall_risk_score * 100) + '%'}</td></tr>`
    ).join('');

    const why = plan.why_this_risk;
    const whyHtml = why && why.top_factors && why.top_factors.length
      ? '<div class="cg-plan-why"><strong>Why this risk?</strong> ' +
        `Peak snowfall risk ${Math.round(why.peak_score * 100)}% on ${esc(why.peak_date)}, driven by: ` +
        why.top_factors.map((f) => esc(f.label.toLowerCase())).join(', ') + '.' +
        `<div class="cg-plan-note">${esc(why.method)} ${esc(why.model_card_note)}</div></div>`
      : '';

    const groupsHtml = (plan.groups || []).map((group) =>
      `<h3 class="cg-plan-phase">${esc(group.title)}</h3>` +
      '<ul class="cg-plan-list">' +
      group.items.map((item) => `<li>${esc(item)}</li>`).join('') +
      '</ul>'
    ).join('');

    result.innerHTML =
      `<div class="cg-plan-headline ${levelClass(plan.level)}">` +
      `<span class="cg-plan-level">${esc(plan.level)}</span>` +
      `<p>${esc(plan.headline)}</p></div>` +
      `<p class="cg-plan-meta">For <strong>${esc(plan.place.place_name)}, ` +
      `${esc(plan.place.state_name)}</strong>` +
      (plan.household_labels && plan.household_labels.length
        ? ' · Household: ' + esc(plan.household_labels.join(', ').toLowerCase())
        : ' · No household needs selected') +
      `<br>7-day snow total ${s.total_snowfall_7d_cm} cm · coldest wind chill ` +
      `${s.coldest_wind_chill_c} °C (${esc(s.frostbite || '')}) · ` +
      `strongest gusts ${s.max_wind_gusts_kmh} km/h</p>` +
      alertsHtml +
      '<div class="cg-table-wrap"><table class="cg-table"><thead><tr>' +
      '<th>Date</th><th>Snow</th><th>Low</th><th>Wind chill</th><th>Gusts</th><th>Snow risk</th>' +
      `</tr></thead><tbody>${dailyRows}</tbody></table></div>` +
      whyHtml +
      groupsHtml +
      `<div class="cg-plan-why" style="display:flex;align-items:center;justify-content:space-between;gap:0.75rem;flex-wrap:wrap;">` +
      `<span><strong>Power outage?</strong> See how many hours your home stays warm in ${esc(plan.place.state_name)}.</span>` +
      `<a href="#cold-clock" class="cg-btn cg-btn-primary" id="btn-plan-to-cold-clock">Open Cold Clock</a>` +
      `</div>` +
      `<p class="cg-plan-note">${esc(plan.model_risk ? plan.model_risk.storms_note : '')}</p>` +
      `<p class="cg-plan-note"><strong>${esc(plan.disclaimer)}</strong></p>` +
      `<p class="cg-plan-note">Generated ${esc((plan.generated_at || '').slice(0, 16).replace('T', ' '))} UTC · ` +
      `${esc(plan.forecast_source || '')} · Location: ${esc(plan.place.location_source || '')}</p>`;

    actions.style.display = 'flex';
    const badge = document.getElementById('plan-saved-badge');
    if (badge) badge.style.display = 'inline-block';
    const ccLink = document.getElementById('btn-plan-to-cold-clock');
    if (ccLink) {
      ccLink.addEventListener('click', (e) => {
        e.preventDefault();
        if (window.ClimaGuardColdClock) {
          window.ClimaGuardColdClock.openForState(plan.place.state_abbr);
        }
      });
    }

    renderFridgeCard(plan);
    const readPlanBtn = document.getElementById('btn-read-plan');
    if (readPlanBtn && 'speechSynthesis' in window) {
      readPlanBtn.style.display = 'inline-block';
    }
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
      } catch (e) {
        qrHtml = '';
      }
    }
    const topItems = (plan.groups || [])
      .flatMap((g) => (g.items || []).slice(0, 2))
      .slice(0, 5)
      .map((item) => `<li>${esc(item)}</li>`)
      .join('');
    sheet.innerHTML =
      `<div class="cg-fridge-head">` +
      `<div><strong>ClimaGuard USA — Winter Fridge Card</strong><br>` +
      `<span style="font-size:0.8rem;">${esc(plan.place.place_name)}, ${esc(plan.place.state_name)} · <strong>${esc(plan.level)}</strong></span></div>` +
      `<div class="cg-fridge-qr">${qrHtml}<div style="font-size:0.65rem;text-align:center;">Scan to open plan</div></div>` +
      `</div>` +
      `<p style="margin:0.45rem 0;font-size:0.85rem;">${esc(plan.headline)}</p>` +
      `<div class="cg-fridge-cols">` +
      `<div><strong>Key Actions</strong><ul style="margin:0.3rem 0 0 1.1rem;padding:0;font-size:0.78rem;">${topItems}</ul></div>` +
      `<div><strong>Emergency Numbers</strong><ul style="margin:0.3rem 0 0 1.1rem;padding:0;font-size:0.78rem;">` +
      `<li><strong>911</strong> — Life-threatening emergency</li>` +
      `<li><strong>211</strong> — Warming centers &amp; local aid</li>` +
      `<li><strong>1-800-222-1222</strong> — Poison Control (CO)</li>` +
      `<li><strong>weather.gov</strong> — Official NWS alerts</li>` +
      `</ul></div></div>`;
  }

  function savePlan(plan, inputs) {
    try {
      localStorage.setItem(PLAN_KEY, JSON.stringify(plan));
      localStorage.setItem(INPUT_KEY, JSON.stringify(inputs));
    } catch (err) { /* storage full/blocked: plan still shows */ }
  }

  function loadSavedPlan() {
    try {
      const plan = JSON.parse(localStorage.getItem(PLAN_KEY) || 'null');
      const inputs = JSON.parse(localStorage.getItem(INPUT_KEY) || 'null');
      return { plan, inputs };
    } catch (err) {
      return { plan: null, inputs: null };
    }
  }

  async function generatePlan(inputs) {
    const btn = document.getElementById('btn-build-plan');
    btn.disabled = true;
    btn.textContent = 'Building your plan…';
    try {
      const resp = await fetch('/api/plan/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
        body: JSON.stringify({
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
      const saved = loadSavedPlan();
      if (saved.plan) {
        renderPlan(saved.plan,
          'Offline or forecast unavailable — showing your saved plan from ' +
          (saved.plan.generated_at || '').slice(0, 16).replace('T', ' ') + ' UTC.');
      } else {
        document.getElementById('plan-result').innerHTML =
          `<div class="cg-empty-state">${esc(err.message)} ` +
          'Check your connection and try again. In an emergency, call 911.</div>';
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
      const rows = data.states.map((s, i) =>
        `<tr><td>${i + 1}</td><td><strong>${esc(s.state_name)}</strong></td>` +
        `<td>${s.peak_risk_score == null ? '—' : Math.round(s.peak_risk_score * 100) + '%'} (${esc(s.peak_risk_level)})</td>` +
        `<td>${s.total_snowfall_7d_cm} cm</td><td>${s.max_wind_gust_kmh} km/h</td>` +
        `<td>${s.winter_alerts && s.winter_alerts.length
          ? '<strong style="color:' + (s.alert_level === 'red' ? '#D83A32' : '#B45309') + '">' +
            esc(s.winter_alerts.join(', ')) + '</strong>'
          : 'None'}</td></tr>` +
        `<tr class="cg-briefing-summary"><td></td><td colspan="5">${esc(s.summary)}</td></tr>`
      ).join('');
      const why = data.why_this_risk;
      const whyHtml = why && why.top_factors && why.top_factors.length
        ? `<div class="cg-plan-why"><strong>Why is ${esc(why.state_name)} top risk?</strong> ` +
          `Peak score ${Math.round(why.peak_score * 100)}% on ${esc(why.peak_date)}, driven by: ` +
          why.top_factors.map((f) => esc(f.label.toLowerCase())).join(', ') + '.' +
          `<div class="cg-plan-note">${esc(why.method)} ${esc(why.model_card_note)}</div></div>`
        : '';
      el.innerHTML =
        '<div class="cg-table-wrap"><table class="cg-table"><thead><tr>' +
        '<th>#</th><th>State</th><th>Peak snow risk</th><th>7-day snow</th><th>Gusts</th><th>NWS winter alerts</th>' +
        `</tr></thead><tbody>${rows}</tbody></table></div>` +
        whyHtml +
        `<p class="cg-plan-note"><strong>${esc(data.disclaimer)}</strong></p>`;
    } catch (err) {
      briefingLoaded = false;
      el.innerHTML = `<div class="cg-empty-state">${esc(err.message)}</div>`;
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('storm-plan-form');
    if (!form) return;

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
        const saved = loadSavedPlan();
        const p = saved.plan;
        if (!p) return;
        const items = (p.groups || [])
          .flatMap((g) => g.items || [])
          .slice(0, 6)
          .join('. ');
        const utt = new SpeechSynthesisUtterance(
          `My Storm Plan for ${p.place.place_name}, ${p.place.state_name}. ` +
          `Level: ${p.level}. ${p.headline}. Key actions: ${items}. In an emergency, call 911.`
        );
        window.speechSynthesis.speak(utt);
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
    const printBriefing = document.getElementById('btn-print-briefing');
    if (printBriefing) printBriefing.addEventListener('click', () => window.print());

    // Shared link (?state=MN&flags=elderly,pets#plan) regenerates the plan.
    const params = new URLSearchParams(window.location.search);
    if (params.get('state')) {
      const inputs = {
        state: params.get('state'),
        city: params.get('city') || '',
        lat: params.get('lat') || '',
        lon: params.get('lon') || '',
        flags: (params.get('flags') || '').split(',').filter(Boolean),
      };
      fillForm(inputs);
      generatePlan(inputs);
    } else {
      // Otherwise restore the saved plan so it is there instantly/offline.
      const saved = loadSavedPlan();
      if (saved.inputs) fillForm(saved.inputs);
      if (saved.plan) {
        renderPlan(saved.plan, navigator.onLine
          ? 'Showing your saved plan. Generate again for a fresh forecast.'
          : 'Offline — showing your saved plan.');
      }
    }

    // Lazy-load the responder briefing when its view is first opened.
    document.querySelectorAll('[data-view="responder"], [data-jump-view="responder"]')
      .forEach((el) => el.addEventListener('click', loadBriefing));
    if (window.location.hash === '#responder') loadBriefing();
  });
})();
