/**
 * Global synchronized filter state & dataset-aware date availability manager.
 */
window.ClimaGuardState = {
  category: 'snowfall', // winter-first default (Hackstead Winterfest)
  year: 'all',
  month: 'all',
  state: 'all',
  county: null,
  city: null,
  mapMode: 'observed', // 'observed' | 'risk' | 'predicted'
  filterOptions: null,
};

window.ClimaGuardFilters = (function () {
  const MONTH_NAMES = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
  ];

  async function loadFilterOptions(category) {
    let data;
    try {
      const resp = await fetch(`/api/climate/filters/?category=${encodeURIComponent(category)}`);
      data = await resp.json();
    } catch (err) {
      // Offline or API down: historical filters just show an empty state.
      data = { category, has_dataset: false, data_source: 'none',
               available_years: [], months_by_year: {} };
    }
    window.ClimaGuardState.filterOptions = data;
    populateYearSelect(data);
    populateMonthSelect(data, window.ClimaGuardState.year);
    updateCoverageBanner(data);
    return data;
  }

  function populateYearSelect(data) {
    const yearEl = document.getElementById('filter-year');
    const prev = window.ClimaGuardState.year;
    yearEl.innerHTML = '<option value="all">All Available Years</option>';
    const years = data.available_years || [];
    for (let i = years.length - 1; i >= 0; i--) {
      const opt = document.createElement('option');
      opt.value = String(years[i]);
      opt.textContent = String(years[i]);
      yearEl.appendChild(opt);
    }
    if (prev !== 'all' && years.includes(Number(prev))) {
      yearEl.value = prev;
    } else {
      yearEl.value = 'all';
      window.ClimaGuardState.year = 'all';
    }
  }

  function populateMonthSelect(data, selectedYear) {
    const monthEl = document.getElementById('filter-month');
    const prev = window.ClimaGuardState.month;
    monthEl.innerHTML = '<option value="all">All Available Months</option>';

    let months = [];
    if (selectedYear !== 'all' && data.months_by_year && data.months_by_year[selectedYear]) {
      months = data.months_by_year[selectedYear];
    } else if (data.months_by_year) {
      const set = new Set();
      Object.values(data.months_by_year).forEach((arr) => arr.forEach((m) => set.add(m)));
      months = Array.from(set).sort((a, b) => a - b);
    }

    months.forEach((m) => {
      const opt = document.createElement('option');
      opt.value = String(m);
      opt.textContent = MONTH_NAMES[m - 1] || `Month ${m}`;
      monthEl.appendChild(opt);
    });

    if (prev !== 'all' && months.includes(Number(prev))) {
      monthEl.value = prev;
    } else {
      monthEl.value = 'all';
      window.ClimaGuardState.month = 'all';
    }
  }

  function updateCoverageBanner(data) {
    const el = document.getElementById('dataset-coverage-text');
    if (!data.has_dataset) {
      if (data.data_source === 'precomputed_summary') {
        el.textContent = `Historical summary: ${(data.total_records || 0).toLocaleString()} records, ` +
          `${data.min_date} to ${data.max_date} (precomputed; raw data is not deployed).`;
      } else {
        el.textContent = `Historical dataset for '${data.category}' is not deployed here. ` +
          'Live winter alerts, the 7-day outlook and My Storm Plan still work.';
      }
      return;
    }
    el.textContent = `Dataset Coverage: ${data.min_date} to ${data.max_date} • ${(data.total_records || 0).toLocaleString()} cleaned records`;
  }

  function notifyChange(source) {
    const summaryEl = document.getElementById('active-filter-summary');
    const st = window.ClimaGuardState;
    const monthText = st.month === 'all' ? 'All Months' : MONTH_NAMES[Number(st.month) - 1];
    const yearText = st.year === 'all' ? 'All Years' : st.year;
    const stateText = st.state === 'all' ? 'United States' : st.state;
    summaryEl.textContent = `Active: ${st.category.toUpperCase()} | ${monthText} ${yearText} | ${stateText}`;

    window.dispatchEvent(new CustomEvent('climaguard:filtersChanged', { detail: { source, state: { ...st } } }));
  }

  function bindEvents() {
    const catEl = document.getElementById('filter-category');
    const yearEl = document.getElementById('filter-year');
    const monthEl = document.getElementById('filter-month');
    const stateEl = document.getElementById('filter-state');
    const resetEl = document.getElementById('btn-reset-filters');

    catEl.addEventListener('change', async () => {
      window.ClimaGuardState.category = catEl.value;
      await loadFilterOptions(catEl.value);
      notifyChange('category');
    });

    yearEl.addEventListener('change', () => {
      window.ClimaGuardState.year = yearEl.value;
      if (window.ClimaGuardState.filterOptions) {
        populateMonthSelect(window.ClimaGuardState.filterOptions, yearEl.value);
      }
      notifyChange('year');
    });

    monthEl.addEventListener('change', () => {
      window.ClimaGuardState.month = monthEl.value;
      notifyChange('month');
    });

    stateEl.addEventListener('change', () => {
      window.ClimaGuardState.state = stateEl.value;
      window.ClimaGuardState.county = null;
      window.ClimaGuardState.city = null;
      notifyChange('state');
    });

    resetEl.addEventListener('click', async () => {
      window.ClimaGuardState.year = 'all';
      window.ClimaGuardState.month = 'all';
      window.ClimaGuardState.state = 'all';
      window.ClimaGuardState.county = null;
      window.ClimaGuardState.city = null;
      stateEl.value = 'all';
      if (window.ClimaGuardState.filterOptions) {
        populateYearSelect(window.ClimaGuardState.filterOptions);
        populateMonthSelect(window.ClimaGuardState.filterOptions, 'all');
      }
      notifyChange('reset');
    });
  }

  return {
    init: async function () {
      bindEvents();
      await loadFilterOptions(window.ClimaGuardState.category);
      notifyChange('init');
    },
    setStateSelection: function (stateAbbr) {
      const stateEl = document.getElementById('filter-state');
      window.ClimaGuardState.state = stateAbbr || 'all';
      window.ClimaGuardState.county = null;
      window.ClimaGuardState.city = null;
      stateEl.value = window.ClimaGuardState.state;
      notifyChange('map');
    },
  };
})();
