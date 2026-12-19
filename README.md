# ClimaGuard USA — Winter Emergency Services

**Hackstead: Winterfest** (theme: Winter Emergency Services).
**Winter Emergency Services: prepare, respond, check on your neighbors.**

ClimaGuard USA helps individuals, households, communities and first
responders prepare for, manage and respond to winter emergencies. It
combines live National Weather Service winter alerts, a live 7-day
Open-Meteo forecast and a trained snowfall-risk model into one dashboard —
with a personalized storm plan that keeps working offline.

> This tool is general preparedness guidance, not an official warning.
> Official guidance comes from the National Weather Service and local
> emergency services. In an emergency, call 911.

## What it does

- **My Storm Plan** (core feature): pick a state (and optionally a city or
  coordinates) and tick who is in your household — elderly person, young
  children, pets, medical equipment that needs electricity, no car,
  electric-only heating, lives alone, rural/remote. The backend combines
  the 7-day Open-Meteo forecast (snowfall, temperature, wind gusts), the
  snowfall model's risk score and active NWS winter alerts, computes wind
  chill (NWS formula) and a frostbite-time band, finds the first dangerous
  day, and produces a time-ordered checklist grouped into *Next 24 hours /
  Before the storm / During / After*. The rules are a plain readable table
  in `apps/storm_plan/rules.py`, following NWS / American Red Cross / CDC
  guidance. The plan is printable, shareable by link, saved to
  localStorage, and readable offline.
- **Live NWS winter alerts**: `GET /api/alerts/winter/` filters the NWS
  active-alerts API to Winter Storm Warning/Watch, Blizzard Warning, Ice
  Storm Warning, Wind Chill / Extreme Cold Warning, Wind Chill / Cold
  Weather Advisory, Winter Weather Advisory and Lake Effect Snow Warning
  (5-minute cache, proper User-Agent). A red/amber banner tops the
  dashboard and affected states are outlined on the map. No alerts or an
  NWS outage shows a friendly message, never an error page.
- **Offline-first PWA**: installable ("Add to Home Screen"), service
  worker at root scope (`/sw.js`) caches the app shell, My Storm Plan and
  an emergency-numbers/checklist page (`/offline/`). The last generated
  plan reopens with no internet, with an "Offline — showing saved plan"
  indicator.
- **Responder Briefing**: printable one-pager of the top-risk states for
  the next 7 days (peak snowfall risk, expected snow, gusts, active winter
  alerts, one summary line per state).
- **"Why this risk?" explainer**: for the top-risk state (and in every
  plan), each forecast input is replaced one at a time with a calm value
  and the drop in model score shows what drives the risk. Model card note:
  snowfall XGBoost test ROC-AUC ≈ 0.97, but precision is only ≈ 0.11
  because heavy-snow days are rare (class imbalance), so the score is a
  risk indicator, not a guarantee.
- **Winter-first dashboard**: snowfall is the default category, storms
  second; drought, floods, heatwaves and precipitation stay behind an
  "Other hazards" toggle. The original platform (state/county/city map,
  historical analysis, 7-day outlook for six hazards, news, model
  registry) is preserved.
- **Honest limits**: the storms/floods models were trained on historical
  NOAA Storm Events impact records and cannot score a weather forecast, so
  the app says so instead of fabricating a probability; wind risk in the
  plan comes from the forecast itself. The full historical datasets are
  too large to deploy, so historical views serve a small precomputed
  summary (`data_samples/summary.json`) or an explicit empty state — live
  features never depend on them.

## Tools and libraries

- Backend: Python, Django 6, Django REST Framework, gunicorn, WhiteNoise
- Data/ML: pandas, NumPy, PyArrow, scikit-learn, XGBoost, LightGBM, SciPy,
  joblib (trained models shipped in `apps/ml_engine/models/`)
- Frontend: vanilla JavaScript (no framework, no build step), Leaflet,
  Chart.js, hand-written CSS
- Live data: Open-Meteo forecast + geocoding APIs, NOAA/NWS active alerts
  API (api.weather.gov), US Census TIGERweb boundaries, NOAA GHCN-Daily and
  NOAA Storm Events (historical training data)
- Deployment: Render (`render.yaml`), SQLite, environment-variable config

## What I wrote myself / AI assistance

[Edit this before submitting — Devpost judges read it. Suggested honest
version:]

I built the original ClimaGuard USA platform myself: the Django app
structure, the data-engineering pipelines over NOAA GHCN-Daily and Storm
Events, the feature engineering, training and evaluation of the six hazard
models (Random Forest / XGBoost / LightGBM / HistGradientBoosting compared
per category), the map dashboard and the 7-day prediction service.

For the Winterfest deadline I used an AI coding assistant (Muse) to help
implement the winter-emergency layer on top of my codebase: the My Storm
Plan rules engine and UI, the NWS winter-alerts endpoint and banner, the
offline PWA, the responder briefing, graceful handling of the missing
historical datasets, and deployment configuration. I reviewed, tested and
can explain this code; the plan rules are a readable table in
`apps/storm_plan/rules.py`, and all guidance text follows NWS, American
Red Cross and CDC winter-safety guidance. No external code blocks were
copied; libraries and APIs are listed above.

## Run it locally (Windows 11, PowerShell)

From the project folder (the one containing `manage.py`):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Then open <http://127.0.0.1:8000/>. Success looks like: the dashboard
loads with the winter tagline, a red/amber/green winter-alerts banner, and
"My Storm Plan" in the sidebar. The historical views will show an empty
state unless you have the `data/` folder or run the summary export below —
that is expected; live features work without it.

Run the tests (21 tests, no network needed):

```powershell
python manage.py test
```

Expected: `Ran 21 tests ... OK`.

### Refresh the deployed historical summary

On the machine that has the full `data/` folder:

```powershell
python manage.py export_data_samples
```

This writes `data_samples/summary.json`. Commit that file to git and
redeploy; the historical views on the deployed site will then show real
aggregates instead of the empty state.

## Deploy (Render)

1. Push this repo to GitHub. Note: `data/`, `.venv/` and the 107 MB
   heatwaves model are git-ignored on purpose (GitHub rejects files over
   100 MB; heatwaves is off-theme and the app shows "ML unavailable" for
   it when absent). The other five models are committed and load on the
   deployed environment (verified against the pinned `requirements.txt`).
2. On Render: **New → Blueprint**, select the repo. `render.yaml` sets the
   build/start commands, `DJANGO_DEBUG=False`, a generated
   `DJANGO_SECRET_KEY`, and Python 3.12.7. `ALLOWED_HOSTS` and CSRF origins
   pick up the Render hostname automatically.
3. Wait for the deploy, open the URL, and check `/`, `/sw.js`,
   `/api/alerts/winter/` and My Storm Plan.
4. Free-tier services sleep when idle: open the link once a few minutes
   before recording the demo so it is awake.

Manual equivalent of the deploy commands:

```bash
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 120
```

## Suggested 3–5 minute demo script

1. **(0:00) The problem.** "A winter storm is coming in about 38 hours.
   Official warnings tell you *what* is coming — families still ask: what
   do *we* do, and when?" Show the overview: winter tagline, live NWS
   alerts banner, affected states outlined on the map.
2. **(0:45) My Storm Plan.** Pick a state under a real alert (or Minnesota),
   tick *elderly person*, *medical equipment* and *pets*. Generate.
   Point at the headline ("Heavy snow / dangerous cold expected in about
   X hours"), the wind-chill and frostbite line, and how the checklist
   changed because of the checkboxes: charge medical batteries and plan
   to relocate early, bring pets in, arrange snow clearing so grandma
   does not shovel.
3. **(2:00) Why this risk?** Show the explainer and the honest model card:
   ROC-AUC 0.97 but low precision — a risk indicator, not a guarantee.
   Mention the storms model honestly cannot score a forecast.
4. **(2:45) Offline.** Turn on airplane mode / DevTools offline, reload:
   the saved plan is still there with the "Offline — showing saved plan"
   badge; open the emergency checklist page. "When the power and internet
   go, the plan stays."
5. **(3:30) Community + responders.** Copy the shareable link (answers are
   in the URL), then open the Responder Briefing: top-risk states,
   expected snow and gusts, active alerts, printable one-pager.
6. **(4:15) Close.** "Prepare, respond, check on your neighbors — and
   always follow official NWS guidance; in an emergency, call 911."
   Show the disclaimer on screen.

## Project structure

```
config/                 Django settings (env-based) and root URLs
apps/dashboard/         main template view, /sw.js, /offline/, manifest
apps/storm_plan/        My Storm Plan + responder briefing (rules.py is the
                        readable rules table; services.py combines forecast,
                        model and alerts)
apps/news/              NWS alerts (incl. winter filter) + news feeds
apps/ml_engine/         trained joblib models, 7-day predictor, registry
apps/climate_events/    historical queries + export_data_samples command
apps/geospatial/        state/county/city GeoJSON boundaries
apps/data_engineering/  dataset metadata, ingestion, preprocessing
apps/historical_analysis/ data-quality reports API
data_samples/           committed precomputed historical summary & Ghost Storm JSONs
static/                 vanilla JS, CSS, PWA manifest and icons
templates/              dashboard, storm plan, responder, offline pages
```

## Hackstead: Winterfest — Devpost Summary

### New Signature Features
- **Cold Clock (`apps/cold_clock`)**: Fetches the 72-hour hourly Open-Meteo forecast (`temperature_2m`, `wind_speed_10m`) and simulates indoor cooling hour-by-hour with Newton's law of cooling (`T_in(t+1) = T_out(t) + (T_in(t) - T_out(t)) * exp(-1/tau) + body_heat`). Reports hours until crossing 16°C (getting cold), 12°C (dangerous for elderly, babies, and people with health conditions), and 5°C (hypothermia risk), with instant client-side toggles ("close doors / stay in one room", "add blankets", "safe heat source"), a °C/°F switch, and Web Speech API read-aloud.
- **Ghost Storm (`apps/ml_engine/management/commands/build_ghost_storms.py`)**: Replays three real winter disasters — Winter Storm Uri (TX, Feb 2021), Buffalo Lake-Effect Blizzard (NY, Nov 2022), and Winter Storm Elliott (OH, Dec 2022) — through the trained snowfall prediction engine and precomputes small JSON timelines under `data_samples/ghost_storms/` so the deployed site works without the `data/` folder.
- **USA-Only Vector Map**: Renders US state, county, and city polygons directly on a dashboard-palette canvas with no world tile layer, plus Alaska and Hawaii quick-fit controls and offline-cached state shapes.
- **Direct Publisher News**: Fetches real articles from verified publisher RSS feeds (NPR, The Guardian, NYT Climate, ABC News, CBS News, NBC News) with SSRF-protected `og:image` extraction; images are **hotlinked directly from the publishers with credit** (`Read on <publisher>`), never copied or stored locally.
- **Fridge Card & Read-Aloud**: Print-friendly emergency fridge card with key numbers (911, 211, Poison Control) and an offline QR code generated client-side using vendored `qrcode-generator` v1.4.4 (`static/js/vendor/qrcode.min.js`, MIT license), plus Web Speech API read-aloud on My Storm Plan and Cold Clock.

### Tools, Libraries & Authorship
- **Stack & Libraries**: Django 6.1, Django REST Framework, pandas, NumPy, scikit-learn, XGBoost, LightGBM, joblib, requests, feedparser, Chart.js, Leaflet, `qrcode-generator` v1.4.4 (MIT), Open-Meteo Forecast & Archive APIs, and NOAA/NWS Active Alerts API.
- **What we wrote**: All Django apps (`cold_clock`, `storm_plan`, `news`, `ml_engine`, `geospatial`, `climate_events`, `dashboard`), the Newton cooling physics simulation and interactive JS toggles, Ghost Storm precomputation & backtest charts, SSRF-guarded RSS/image pipeline, USA-only map wrapper, offline PWA service worker, and Fridge Card print layout.

### Limitations
- **Simplified cooling model**: Cold Clock uses a lumped-capacitance Newton's law of cooling model with assumed insulation time constants (`poor=6h`, `average=12h`, `good=24h`), not a physical measurement of a specific building.
- **Backtest uses observed inputs**: Ghost Storm replays observed daily conditions ("with accurate forecasts"), not historical forecast runs, and models were trained through 2016 and validated through 2021-05.
- **Class imbalance**: Heavy-snowfall days are rare, so the snowfall prediction engine has high ROC-AUC (~0.97) but low precision (~0.11); all risk scores are indicators, not guarantees. Official guidance always comes from the National Weather Service and local emergency services (call 911 in an emergency).
