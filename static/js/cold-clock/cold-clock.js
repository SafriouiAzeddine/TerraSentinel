/**
 * Cold Clock frontend: fetches 72h hourly forecast from /api/cold-clock/,
 * renders the countdown + Chart.js indoor/outdoor curve, and re-runs the
 * Newton's law of cooling simulation client-side when action toggles change.
 */
(function () {
  const DEFAULT_CONSTANTS = {
    tau_hours: { poor: 6.0, average: 12.0, good: 24.0 },
    wind_threshold_kmh: 20.0,
    wind_tau_penalty_per_10kmh: 0.06,
    min_wind_multiplier: 0.5,
    person_heat_gain_c_per_hour: 0.15,
    max_people: 20,
  };

  const DEFAULT_ACTION_CONSTANTS = {
    close_doors_tau_mult: 1.35,
    blankets_tau_mult: 1.25,
    safe_heat_c_per_hr: 0.80,
  };

  const THRESHOLD_DEFS = [
    { key: 'getting_cold', temp_c: 16.0, label: '🧥 Getting cold' },
    { key: 'dangerous', temp_c: 12.0, label: '⚠️ Unsafe for elderly & babies' },
    { key: 'hypothermia', temp_c: 5.0, label: '🚨 Hypothermia risk' },
  ];

  let lastPayload = null;
  let ccChart = null;
  let currentUnit = 'C';

  function cToF(c) {
    return (c * 9) / 5 + 32;
  }

  function fToC(f) {
    return ((f - 32) * 5) / 9;
  }

  function fmtTemp(c) {
    if (currentUnit === 'F') return `${Math.round(cToF(c))}°F`;
    return `${Math.round(c * 10) / 10}°C`;
  }

  function fmtThresholdTemp(c) {
    if (currentUnit === 'F') return `${Math.round(cToF(c))}°F`;
    return `${c}°C`;
  }

  function effectiveTau(baseTau, windKmh, c) {
    const excess = Math.max(0, windKmh - c.wind_threshold_kmh);
    const penalty = (excess / 10.0) * c.wind_tau_penalty_per_10kmh;
    const mult = Math.max(c.min_wind_multiplier, 1.0 - penalty);
    return Math.max(1.0, baseTau * mult);
  }

  function simulateClient(hourly, startC, insulation, people, constants, opts) {
    const c = constants || DEFAULT_CONSTANTS;
    const tauMap = c.tau_hours || DEFAULT_CONSTANTS.tau_hours;
    let tauMult = 1.0;
    let extraHeat = 0.0;
    const act = (lastPayload && lastPayload.action_constants) || DEFAULT_ACTION_CONSTANTS;
    if (opts.closeDoors) tauMult *= act.close_doors_tau_mult;
    if (opts.blankets) tauMult *= act.blankets_tau_mult;
    if (opts.safeHeat) extraHeat += act.safe_heat_c_per_hr;

    const baseTau = (tauMap[insulation] || tauMap.average) * tauMult;
    const clampedPeople = Math.max(0, Math.min(Number(people) || 0, c.max_people || 20));
    const totalGain = clampedPeople * c.person_heat_gain_c_per_hour + extraHeat;

    let tIn = Number(startC);
    return hourly.map((pt) => {
      const tOut = Number(pt.temp_out_c);
      const wind = Number(pt.wind_kmh || 0);
      const tauEff = effectiveTau(baseTau, wind, c);
      const decay = Math.exp(-1.0 / tauEff);
      tIn = tOut + (tIn - tOut) * decay + totalGain;
      return {
        hour: pt.hour,
        time: pt.time,
        temp_out_c: tOut,
        temp_in_c: Math.round(tIn * 100) / 100,
      };
    });
  }

  function findCrossings(curve, startC) {
    const out = {};
    THRESHOLD_DEFS.forEach((def) => {
      let hoursUntil = null;
      if (startC <= def.temp_c) {
        hoursUntil = 0;
      } else {
        let prevT = startC;
        let prevH = 0;
        for (let i = 0; i < curve.length; i += 1) {
          const curT = curve[i].temp_in_c;
          const curH = curve[i].hour;
          if (curT <= def.temp_c) {
            const denom = prevT - curT;
            const frac = denom > 1e-6 ? (prevT - def.temp_c) / denom : 0;
            hoursUntil = Math.round((prevH + Math.max(0, Math.min(1, frac))) * 10) / 10;
            break;
          }
          prevT = curT;
          prevH = curH;
        }
      }
      out[def.key] = hoursUntil;
    });
    return out;
  }

  function readActionOpts() {
    return {
      closeDoors: Boolean(document.getElementById('cc-act-doors')?.checked),
      blankets: Boolean(document.getElementById('cc-act-blankets')?.checked),
      safeHeat: Boolean(document.getElementById('cc-act-safe-heat')?.checked),
    };
  }

  function formatDelta(baseHours, newHours) {
    if (baseHours == null) return '>72h';
    if (newHours == null) return '>72h';
    const diff = Math.round(newHours - baseHours);
    return diff > 0 ? `+${diff}h` : '+0h';
  }

  function renderChart(curve) {
    const canvas = document.getElementById('chart-cold-clock');
    if (!canvas || typeof Chart === 'undefined') return;
    if (ccChart) ccChart.destroy();

    const labels = curve.map((p) => {
      if (p.time && p.time.includes('T')) {
        return p.time.slice(5, 13).replace('T', ' ') + 'h';
      }
      return `+${p.hour}h`;
    });
    const inData = curve.map((p) => (currentUnit === 'F' ? Math.round(cToF(p.temp_in_c) * 10) / 10 : p.temp_in_c));
    const outData = curve.map((p) => (currentUnit === 'F' ? Math.round(cToF(p.temp_out_c) * 10) / 10 : p.temp_out_c));
    const dangerVal = currentUnit === 'F' ? Math.round(cToF(12.0)) : 12.0;

    ccChart = new Chart(canvas, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: `Indoor (°${currentUnit})`,
            data: inData,
            borderColor: '#174D36',
            backgroundColor: 'rgba(23, 77, 54, 0.10)',
            fill: true,
            tension: 0.25,
            pointRadius: 0,
            borderWidth: 2.5,
          },
          {
            label: `Outdoor (°${currentUnit})`,
            data: outData,
            borderColor: '#4A7C9B',
            borderDash: [4, 4],
            tension: 0.25,
            pointRadius: 0,
            borderWidth: 1.8,
          },
          {
            label: `Danger threshold (${dangerVal}°${currentUnit})`,
            data: curve.map(() => dangerVal),
            borderColor: '#B45309',
            borderDash: [2, 3],
            pointRadius: 0,
            borderWidth: 1.3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: {
          x: { ticks: { maxTicksLimit: 9 } },
          y: { title: { display: true, text: `Temperature (°${currentUnit})` } },
        },
      },
    });
  }

  function updateSimulationDisplay() {
    if (!lastPayload) return;
    const { hourly, inputs, constants, place, model_note: modelNote } = lastPayload;
    const opts = readActionOpts();
    const startC = inputs.indoor_temp_c;

    const baseCurve = simulateClient(hourly, startC, inputs.insulation, inputs.people, constants, {});
    const baseCrossings = findCrossings(baseCurve, startC);

    const activeCurve = simulateClient(hourly, startC, inputs.insulation, inputs.people, constants, opts);
    const activeCrossings = findCrossings(activeCurve, startC);

    const unsafeH = activeCrossings.dangerous;
    const headlineEl = document.getElementById('cc-headline-hours');
    const subEl = document.getElementById('cc-headline-sub');
    if (unsafeH == null) {
      headlineEl.textContent = '> 72 hours';
      subEl.textContent = `Stays above ${fmtThresholdTemp(12)} for 3 days.`;
    } else if (unsafeH === 0) {
      headlineEl.textContent = '0 hours';
      subEl.textContent = `Already at or below ${fmtThresholdTemp(12)}.`;
    } else {
      const rounded = Math.round(unsafeH);
      headlineEl.textContent = `${rounded} hour${rounded === 1 ? '' : 's'}`;
      subEl.textContent = `Until ${fmtThresholdTemp(12)} (unsafe) in ${place.state_name}`;
    }

    const threshEl = document.getElementById('cc-thresholds');
    threshEl.innerHTML = THRESHOLD_DEFS.map((def) => {
      const h = activeCrossings[def.key];
      const val = h == null ? '> 72 h' : (h === 0 ? 'Now' : `${h} h`);
      return (
        `<div class="cg-cc-thresh-card">` +
        `<div class="cg-cc-thresh-temp">${fmtThresholdTemp(def.temp_c)}</div>` +
        `<div class="cg-cc-thresh-time">${val}</div>` +
        `<div class="cg-cc-thresh-label">${def.label}</div>` +
        `</div>`
      );
    }).join('');

    // Compute marginal hours bought by each individual action on top of baseline.
    const doorsCurve = simulateClient(hourly, startC, inputs.insulation, inputs.people, constants, { closeDoors: true });
    const blanketsCurve = simulateClient(hourly, startC, inputs.insulation, inputs.people, constants, { blankets: true });
    const heatCurve = simulateClient(hourly, startC, inputs.insulation, inputs.people, constants, { safeHeat: true });

    document.getElementById('cc-delta-doors').textContent =
      formatDelta(baseCrossings.dangerous, findCrossings(doorsCurve, startC).dangerous);
    document.getElementById('cc-delta-blankets').textContent =
      formatDelta(baseCrossings.dangerous, findCrossings(blanketsCurve, startC).dangerous);
    document.getElementById('cc-delta-safe-heat').textContent =
      formatDelta(baseCrossings.dangerous, findCrossings(heatCurve, startC).dangerous);

    document.getElementById('cc-model-note').textContent = modelNote || '';
    renderChart(activeCurve);
  }

  async function runColdClock() {
    const btn = document.getElementById('btn-run-cold-clock');
    const errEl = document.getElementById('cc-error');
    const emptyEl = document.getElementById('cc-empty');
    const resEl = document.getElementById('cc-results');
    const actBox = document.getElementById('cc-actions-box');
    const placeBadge = document.getElementById('cc-place-badge');

    btn.disabled = true;
    btn.textContent = 'Checking...';
    errEl.style.display = 'none';

    const params = new URLSearchParams({
      state: document.getElementById('cc-state').value,
      indoor_temp: document.getElementById('cc-indoor-temp').value || '20',
      unit: currentUnit,
      insulation: document.getElementById('cc-insulation').value,
      people: document.getElementById('cc-people').value || '1',
    });
    const lat = document.getElementById('cc-lat').value.trim();
    const lon = document.getElementById('cc-lon').value.trim();
    if (lat && lon) {
      params.set('lat', lat);
      params.set('lon', lon);
    }

    try {
      const resp = await fetch(`/api/cold-clock/?${params.toString()}`);
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || 'Could not calculate Cold Clock.');
      lastPayload = data;
      emptyEl.style.display = 'none';
      resEl.style.display = 'block';
      actBox.style.display = 'block';
      placeBadge.textContent = `${data.place.state_abbr}`;
      placeBadge.style.display = 'inline-block';
      const readBtn = document.getElementById('btn-read-cold-clock');
      if (readBtn && 'speechSynthesis' in window) readBtn.style.display = 'inline-block';
      updateSimulationDisplay();
    } catch (err) {
      errEl.textContent = err.message || 'Forecast unavailable right now.';
      errEl.style.display = 'block';
    } finally {
      btn.disabled = false;
      btn.textContent = 'Check my home';
    }
  }

  function initColdClock() {
    const form = document.getElementById('cold-clock-form');
    if (!form) return;

    const unitEl = document.getElementById('cc-unit');
    const tempEl = document.getElementById('cc-indoor-temp');
    unitEl.addEventListener('change', () => {
      const next = unitEl.value;
      const val = parseFloat(tempEl.value);
      if (!Number.isNaN(val) && next !== currentUnit) {
        tempEl.value = next === 'F'
          ? Math.round(cToF(val) * 2) / 2
          : Math.round(fToC(val) * 2) / 2;
      }
      currentUnit = next;
      if (lastPayload) updateSimulationDisplay();
    });

    form.addEventListener('submit', (e) => {
      e.preventDefault();
      runColdClock();
    });

    ['cc-act-doors', 'cc-act-blankets', 'cc-act-safe-heat'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener('change', updateSimulationDisplay);
    });

    const readBtn = document.getElementById('btn-read-cold-clock');
    if (readBtn && 'speechSynthesis' in window) {
      readBtn.addEventListener('click', () => {
        window.speechSynthesis.cancel();
        const headline = document.getElementById('cc-headline-hours')?.textContent || '';
        const sub = document.getElementById('cc-headline-sub')?.textContent || '';
        const utt = new SpeechSynthesisUtterance(
          `Cold Clock. ${headline}. ${sub}. Never use a gas stove, grill, or generator indoors.`
        );
        window.speechSynthesis.speak(utt);
      });
    }
  }

  window.ClimaGuardColdClock = {
    openForState(stateAbbr) {
      const sel = document.getElementById('cc-state');
      if (sel && stateAbbr) sel.value = stateAbbr;
      if (window.ClimaGuardApp?.switchView) {
        window.ClimaGuardApp.switchView('cold-clock');
      }
      runColdClock();
    },
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initColdClock);
  } else {
    initColdClock();
  }
})();
