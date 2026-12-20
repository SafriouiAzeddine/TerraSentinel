<div align="center">

# TerraSentinel

### TerraSentinel — Environmental Intelligence and Climate Risk Monitoring Platform.

An environmental intelligence platform combining verified climate data, live National Weather Service alerts, hazard-specific preparedness plans, machine-learning risk scoring and a community hazard map.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1-092E20?logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/DRF-3.18-A30000)
![XGBoost](https://img.shields.io/badge/XGBoost-3.4-EC6C00)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.10-F7931E?logo=scikitlearn&logoColor=white)
![PWA](https://img.shields.io/badge/PWA-offline--first-5A0FC8?logo=pwa&logoColor=white)
![Hackathon](https://img.shields.io/badge-Hackstead-Winterfest-174D36)

**🔗 Live demo:** https://terrasentinel-omega.vercel.app/ &nbsp;•&nbsp; **🎥 Demo video:** _add link_

</div>

<p align="center">
  <img src="docs/images/01-overview.png" alt="TerraSentinel dashboard overview" width="100%">
</p>

---

## 📑 Table of contents

1. [The problem](#-the-problem)
2. [What it does](#-what-it-does)
3. [Website tour](#-website-tour-page-by-page)
4. [Architecture](#-architecture)
5. [How My Next Plan works](#-how-my-next-plan-works)
6. [Data collection & EDA](#-data-collection--eda)
7. [Machine learning](#-machine-learning)
8. [Tech stack](#-tech-stack)
9. [API reference](#-api-reference)
10. [Project structure](#-project-structure)
11. [Getting started](#-getting-started)
12. [Testing](#-testing)
13. [Deployment](#-deployment)
14. [Known limitations](#-known-limitations)
15. [Team, credits & disclaimer](#-team-credits--disclaimer)

---

## 🌨️ The problem

Official winter warnings say **what weather is coming**, but households still need to know **what to do, and when**. A family with an elderly parent, medical equipment that needs electricity, or no car needs different advice from a family without those needs. Power and internet can also fail during a storm, so the plan has to **keep working offline**.

## ✨ What it does

| Feature | Description |
|---|---|
| **My Next Plan** | Choose winter, storm, flood, heat, drought, or earthquake; add a location and household needs for a tailored, time-ordered checklist. Forecast-driven hazards use live Open-Meteo data; earthquakes use preparedness guidance only. Printable, shareable by hazard-aware link, saved on-device, and readable aloud. |
| **Live NWS winter alerts** | Active Winter Storm / Blizzard / Ice Storm / Wind Chill / Lake Effect alerts, shown in a banner and inside your plan. If the NWS API is unreachable the UI says so instead of failing. |
| **Offline-first PWA** | Installable; a service worker caches the app shell and an emergency checklist page (`/offline/`); your last plan lives in `localStorage`. A printable **fridge card** carries key actions, emergency numbers and a QR code. |
| **Check on your neighbors** | Generates a ready-to-send check-in message and a short neighbor checklist, tailored to the neighbor type. Nothing is stored. |
| **7-day risk outlook** | Open-Meteo forecast scored by the trained ML models. |
| **Responder briefing** | A printable one-pager of the top-risk states for the next 7 days. |
| **Community alerts** | Waze-style hazard reports with photos/videos, community confirmation, and automatic expiry. |
| **Intelligence map & history** | Zoom-adaptive state → county → city map and 1995–2025 historical analysis across six hazard categories. |

## 🖥️ Website tour (page by page)

The app is a single-page dashboard served at `/`. The sidebar switches between nine views; a few standalone pages handle accounts and offline use.

### 1. Overview

Landing view: a global filter bar (hazard category, year, month, state), four KPI cards (total events, high-risk areas, states monitored, active alerts), the full-width interactive map with its AI Environmental Intelligence panel directly below, trend charts, priority risk areas and recent events. The plan button selects a matching hazard from the current dashboard category.

### 2. My Next Plan

Choose one of six hazards: winter storm/heavy snow, severe storm and wind, flood/heavy rain, heatwave, drought/water shortage, or earthquake. Add a state and optional city or coordinates, then select household needs. Forecast-driven plans show the relevant seven-day metric and matching active NWS alerts; earthquake plans are preparedness-only. Every plan has a level-coded headline, an interactive checklist timeline with saved progress, official guidance links, and **Print, Fridge Card, Read aloud, Copy link,** and neighbor check-in actions. The selected hazard is included in shared links and remembered on the device.

<p align="center"><img src="docs/images/02-storm-plan.png" alt="My Next Plan" width="100%"></p>

### 3. Intelligence Map

Leaflet map with zoom-adaptive boundaries (state ≤ zoom 6, county 7–9, city ≥ 10), category chips, and a source switch: *Official Climate Data / Community Reports / Combined View*. Active NWS winter-alert states are outlined.

<p align="center"><img src="docs/images/03-intelligence-map.png" alt="Intelligence map" width="100%"></p>

### 4. Historical Analysis

Multi-year comparison chart and a filtered event log (top 30 records) built from precomputed aggregates of the 1995–2025 datasets, so it works on hosts that cannot hold the raw data.

<p align="center"><img src="docs/images/04-historical-analysis.png" alt="Historical analysis" width="100%"></p>

### 5. Predictions & Forecasts

Seven day cards, a table (risk level, score, temperature, precipitation/snow, gusts) and a line chart of the predicted risk score, from the Open-Meteo forecast scored by the category's trained model.

<p align="center"><img src="docs/images/05-predictions.png" alt="7-day predictions" width="100%"></p>

### 6. Responder Briefing

A printable one-page table of the top-risk states for the next 7 days: peak snowfall risk score, 7-day snow, peak gusts, active NWS alerts, plus a one-line summary per state and the "why this risk" explanation.

<p align="center"><img src="docs/images/07-responder-briefing.png" alt="Responder briefing" width="100%"></p>

### 7. Weather News

Live NWS alerts for the selected category and state, plus category news from verified US weather RSS feeds (filtered for US/weather relevance, de-duplicated, with cached Open Graph images).

### 8. Community Alerts

Browse, filter and report hazards (earthquake, flood, storm, heavy rainfall, heavy snowfall, other). Anyone can read; **logging in is required to report, confirm, resolve or flag**. Reports carry a severity, exact coordinates (reverse-geocoded via OpenStreetMap Nominatim), optional media (up to 4 files; local defaults are images ≤ 5 MB and videos ≤ 25 MB; Vercel accepts images up to 4 MB total and disables video uploads), a credibility score, and expire automatically (storm/rain 12 h, snow 24 h, flood 48 h, earthquake 72 h). Votes are *Still happening / No longer happening / Not accurate*, one per user per report; reports are rate-limited to 5 per 5 minutes.

<p align="center"><img src="docs/images/06-community-alerts.png" alt="Community alerts" width="100%"></p>

### 9. Settings

Display preferences and a read-only view of the geospatial zoom thresholds.

### Standalone pages

| URL | Purpose |
|---|---|
| `/login/`, `/register/`, `/logout/` | Account pages (Django auth) |
| `/my-reports/` | A user's own reports, with delete |
| `/offline/` | Emergency numbers + winter checklist, cached by the service worker |
| `/admin/` | Django admin |

<p align="center">
  <img src="docs/images/10-offline-checklist.png" alt="Offline checklist" width="48%">
  <img src="docs/images/11-login.png" alt="Login page" width="48%">
</p>

---

## 🏗️ Architecture

### System overview

```mermaid
flowchart LR
  subgraph Client["Browser (PWA)"]
    UI["Vanilla JS + CSS<br/>Leaflet · Chart.js"]
    SW["Service worker<br/>app shell cache"]
    LS[("localStorage<br/>last plan")]
    UI --- SW
    UI --- LS
  end

  subgraph Server["Django 6 + Django REST Framework"]
    DASH["dashboard<br/>page · /sw.js · manifest · /offline/"]
    PLAN["storm_plan<br/>rules · plan · responder briefing"]
    NEWS["news<br/>NWS alerts · RSS feeds"]
    MLE["ml_engine<br/>7-day scoring"]
    COM["community_alerts<br/>reports · votes · auth"]
    HIST["climate_events · historical_analysis<br/>geospatial"]
  end

  subgraph Ext["External services (no API key)"]
    OM["Open-Meteo<br/>forecast + geocoding"]
    NWS["NWS api.weather.gov"]
    OSM["OpenStreetMap Nominatim"]
    GEO["GeoJSON boundaries<br/>Census-derived"]
  end

  subgraph Store["Storage"]
    DB[("SQLite<br/>users · reports · votes")]
    MOD[("joblib models<br/>apps/ml_engine/models")]
    SUM[("data_samples/summary.json")]
  end

  UI -->|HTTPS /api/*| Server
  PLAN --> OM
  PLAN --> MLE
  PLAN --> NEWS
  MLE --> OM
  MLE --> MOD
  NEWS --> NWS
  COM --> DB
  COM --> OSM
  HIST --> SUM
  HIST --> GEO
```

### Storm plan request flow

```mermaid
sequenceDiagram
  actor U as Household
  participant B as Browser
  participant API as /api/plan/
  participant OM as Open-Meteo
  participant ML as Snowfall model
  participant NWS as NWS alerts
  U->>B: state, city, household flags
  B->>API: GET/POST
  API->>OM: geocode city + 7-day hourly/daily forecast
  OM-->>API: forecast
  API->>API: dangerous-day thresholds + wind chill
  API->>ML: score forecast rows (secondary signal)
  API->>NWS: active winter alerts for state
  API->>API: rules.py → 4-phase checklist
  API-->>B: plan JSON
  B->>B: render, save to localStorage, QR code
```

### Data → model pipeline (offline, run by developers)

```mermaid
flowchart LR
  A["NOAA GHCN-Daily<br/>51 stations · 1995–2025"] --> C
  B["NOAA Storm Events<br/>1996–2025"] --> C
  C["build_datasets<br/>ingest · clean · validate"] --> D["Feature engineering<br/>cyclical time · rolling sums · labels"]
  D --> E["Parquet datasets<br/>data/processed (git-ignored)"]
  E --> F["train_models<br/>3 candidates / hazard<br/>chronological split"]
  F --> G["Best model by primary metric<br/>best_model.joblib + metadata.json"]
  E --> H["export_data_samples"] --> I["data_samples/summary.json<br/>deployed with the site"]
  G --> J["Runtime scoring of forecast"]
```

### Offline strategy

```mermaid
flowchart TD
  R["Request"] --> T{"Type?"}
  T -->|"Page navigation"| N["Network first"]
  N -->|fails| S["Cached app shell"]
  S -->|missing| O["/offline/ emergency checklist"]
  T -->|"Static file"| C["Cache first + background refresh"]
  T -->|"/api/*"| A["Network only<br/>never served stale as current"]
  A -->|fails| P["UI shows saved plan from localStorage<br/>and says it is offline"]
```

### Community alerts data model

```mermaid
erDiagram
  USER ||--o{ HAZARD_REPORT : submits
  USER ||--o{ HAZARD_CONFIRMATION : votes
  HAZARD_REPORT ||--o{ HAZARD_MEDIA : has
  HAZARD_REPORT ||--o{ HAZARD_CONFIRMATION : receives
  HAZARD_REPORT {
    string hazard_type
    string severity
    float latitude
    float longitude
    string status
    string verification_status
    datetime expires_at
  }
  HAZARD_MEDIA {
    string media_type
    file file
  }
  HAZARD_CONFIRMATION {
    string confirmation_type
  }
```

---

## 🧮 How My Next Plan works

The API accepts `hazard=winter|storm|flood|heat|drought|earthquake` (omitted means `winter` for existing clients). Each forecast-backed hazard uses the Open-Meteo seven-day daily and hourly forecast and a plain rules table in `apps/storm_plan/rules.py`. Planning thresholds are deliberately simple and are not official warning criteria:

| Hazard | Planning trigger |
|---|---|
| Winter | Snow ≥ 5 cm/day, wind chill ≤ −18 °C, gusts ≥ 70 km/h, or snow ≥ 2.5 cm with gusts ≥ 50 km/h |
| Storm | Gusts ≥ 70 km/h (severe at 90 km/h), or heavy rain (≥ 20 mm/day) with gusts ≥ 50 km/h |
| Flood | Rain ≥ 35 mm/day or ≥ 90 mm over seven forecast days |
| Heat | Maximum temperature ≥ 35 °C or apparent temperature ≥ 38 °C; follow heat-index guidance |
| Drought | Seven-day rain ≤ 10 mm with ET0 ≥ 20 mm, or a negative water balance of at least 20 mm; this is a slow-moving signal |
| Earthquake | No forecast is possible; the checklist is general preparedness guidance |

Household flags tailor advice by hazard. If forecasts or alerts are unavailable, the API reports that limitation and still returns a general preparedness checklist. Matching NWS alerts reuse the event mappings in `apps/data_engineering/dataset_metadata/categories.py`; the snowfall ML score is shown only as a secondary signal for winter plans. Advice links point to official NWS, Ready.gov, American Red Cross, CDC, EPA, or USGS guidance. The plan is not an official warning; call 911 in an emergency.

## 📊 Data collection & EDA

### Sources

| Category | Sources |
|---|---|
| Heavy snowfall | NOAA GHCN-Daily (51 first-order stations) + NOAA Storm Events (heavy snow, blizzard, lake-effect) |
| Storms | NOAA Storm Events (thunderstorm wind, tornado, hail, high wind, hurricane…) |
| Drought | GHCN-Daily + Storm Events (drought, wildfire) |
| Floods | Storm Events (flash/coastal/lakeshore flood) |
| Heatwaves | GHCN-Daily + Storm Events (excessive heat) |
| Extreme precipitation | GHCN-Daily + Storm Events (heavy rain) |

The pipeline in `apps/data_engineering/` is **ingest → clean & validate → feature engineering → Parquet**, producing a data-quality report per category (duplicates, invalid records, missing-value stats, US bounding-box validation).

<p align="center"><img src="docs/images/eda_dataset_overview.png" alt="Dataset overview" width="100%"></p>

| Category | Cleaned records | Period | High-risk share |
|---|---:|---|---:|
| Storms | 1,083,661 | 1996–2025 | 52.02 % |
| Snowfall | 576,365 | 1995–2025 | 1.47 % |
| Drought | 576,365 | 1995–2025 | 10.86 % |
| Heatwaves | 576,365 | 1995–2025 | 4.40 % |
| Extreme precipitation | 576,365 | 1995–2025 | 3.14 % |
| Floods | 183,577 | 1996–2025 | 23.09 % |

### Cleaning

Storm Events lost 50,312 invalid records (of 1,133,973) and Floods 4,731 (of 188,308); the GHCN-based categories needed no row removal, with under 0.05 % missing weather values.

<p align="center"><img src="docs/images/eda_cleaning.png" alt="Cleaning" width="70%"></p>

### Snowfall EDA

Heavy-snow days (≥ 10 cm in a day or ≥ 20 cm in 3 days) are **rare (1.47 %)**, strongly **seasonal** and concentrated in northern and Great Lakes states. Events per year are noticeably lower after ~2009.

<p align="center"><img src="docs/images/eda_snowfall_trends.png" alt="Snowfall trends" width="100%"></p>
<p align="center"><img src="docs/images/eda_snowfall_states.png" alt="Top states" width="65%"></p>

### Feature engineering & labels

Cyclical month/day-of-year encodings, 3-day and rolling precipitation/ET₀ sums, temperature range, freezing flag. Labels are rule-based:

| Hazard | Risk label |
|---|---|
| Snowfall | ≥ 10 cm in a day, or ≥ 20 cm over 3 days |
| Extreme precipitation | ≥ 35 mm/day, or ≥ 90 mm over 7 days |
| Heatwaves | Tmax ≥ 35 °C or apparent temperature ≥ 38 °C |
| Storms / Floods | Damage ≥ $10k, casualties ≥ 1, or magnitude threshold |

> Evapotranspiration and radiation are derived (Hargreaves equation) and missing wind values are imputed; see [limitations](#-known-limitations).

## 🤖 Machine learning

- **Split:** chronological train / validation / test (snowfall: train to 2016-09-19, validation to 2021-05-11, test to 2025-12-31; 403,455 / 86,455 / 86,455 rows). No random shuffling, so there is no future leakage.
- **Candidates:** three algorithms per hazard (Random Forest, XGBoost, LightGBM, HistGradientBoosting, Extra Trees, MLP, logistic regression depending on the category), trained by `train_models`.
- **Selection:** automatic, on a per-category primary metric (ROC-AUC for snowfall, F1 for storms/drought/precipitation, F2 for floods, RMSE for heatwaves).

<p align="center"><img src="docs/images/ml_model_comparison.png" alt="Model comparison" width="100%"></p>

| Hazard | Selected model | Primary metric |
|---|---|---|
| Snowfall | XGBoost | ROC-AUC 0.9718 |
| Storms | HistGradientBoosting | F1 0.9443 |
| Drought | XGBoost | F1 0.9968 |
| Floods | LightGBM | F2 0.3768 |
| Extreme precipitation | XGBoost | F1 0.5989 |
| Heatwaves (regression) | Random Forest | RMSE 0.0035 |

### Snowfall model (the one used in the product)

<p align="center"><img src="docs/images/ml_snowfall_evaluation.png" alt="Snowfall evaluation" width="85%"></p>

ROC-AUC **0.972**, recall 0.394, precision 0.114 (176 true positives vs 1,370 false positives on the test set). Because heavy-snow days are rare, the model **over-warns**; that is why it is shown as a secondary indicator and does not drive the plan.

### Honest caveats

- The storms and floods models learn from impact records and **cannot score a weather forecast**, so the plan does not use them.
- Drought and heatwave scores are near-perfect, most likely because their labels are thresholds on the same weather variables; treat them as optimistic.
- Models were trained on station observations but score gridded forecasts at runtime (a distribution shift).

## 🧰 Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, Django 6.1, Django REST Framework 3.18 |
| ML / data | XGBoost, LightGBM, scikit-learn, pandas, NumPy, SciPy, joblib, PyArrow (Parquet) |
| Frontend | Vanilla JavaScript (no build step), hand-written CSS, Leaflet, Chart.js, `qrcode-generator` (vendored, MIT) |
| PWA | Service worker, Web App Manifest, `localStorage`, Web Speech API |
| Live data | Open-Meteo forecast & geocoding, NWS `api.weather.gov`, OpenStreetMap Nominatim, RSS (feedparser) |
| Storage | SQLite |
| Hosting | WhiteNoise for static files; Gunicorn on Render, or Vercel serverless |

## 🔌 API reference

| Endpoint | Method | Description |
|---|---|---|
| `/api/plan/` | GET/POST | Hazard plan. Params: `state` (required), `hazard` (winter default; winter, storm, flood, heat, drought, earthquake), `city`, `lat`, `lon`, household flags |
| `/api/plan/responder-briefing/` | GET | Top-risk states, next 7 days |
| `/api/alerts/winter/?state=MN` | GET | Active NWS winter alerts |
| `/api/news/?category=snowfall&state=MN` | GET | Alerts + RSS news |
| `/api/predictions/seven-day/` | GET | 7-day ML risk outlook |
| `/api/predictions/models/` | GET | Trained-model status |
| `/api/climate/filters/`, `/dashboard/`, `/geography-summary/` | GET | Historical dashboard data |
| `/api/historical/quality-reports/` | GET | Data-quality reports |
| `/api/geospatial/states/`, `/counties/`, `/cities/` | GET | GeoJSON boundaries |
| `/api/community-reports/` | GET/POST | List / create reports (POST needs login) |
| `/api/community-reports/map/`, `/mine/` | GET | Map data / my reports |
| `/api/community-reports/<id>/` | GET | Report detail |
| `/api/community-reports/<id>/confirm/`, `/resolve/`, `/flag/` | POST | Vote (login required) |

## 📁 Project structure

```text
TerraSentinel/
├── config/                  # settings (env-based), root URLs, WSGI/ASGI
├── apps/
│   ├── storm_plan/          # rules.py (checklist), services.py (forecast, plan, briefing)
│   ├── news/                # NWS alerts + RSS aggregation
│   ├── ml_engine/           # training/, evaluation/, models/*.joblib, seven_day_predictor
│   ├── data_engineering/    # ingestion/, preprocessing/, feature_engineering/, validation/
│   ├── community_alerts/    # models, auth views, voting, media validation, rate limiting
│   ├── climate_events/      # historical dashboard queries + export_data_samples
│   ├── historical_analysis/ # data-quality reports API
│   ├── geospatial/          # state/county/city boundaries
│   └── dashboard/           # page, /sw.js, manifest, /offline/
├── templates/               # dashboard, auth, maps, news, predictions
├── static/                  # css/, js/ (dashboard, maps, charts, storm-plan, pwa…), icons
├── data_samples/summary.json# precomputed aggregates (deployed)
├── docs/                    # images + generate_figures.py
├── requirements.txt         # production (Vercel-sized)
├── requirements-dev.txt     # local dev, training, Gunicorn
├── render.yaml · Procfile · vercel.json · .env.example
└── manage.py
```

## 🚀 Getting started

### Prerequisites

- Python **3.12** and `git`
- Internet access for live data (the app degrades gracefully without it)

### 1. Clone

```bash
git clone https://github.com/SafriouiAzeddine/terrasentinel.git
cd terrasentinel
```

### 2. Create a virtual environment and install

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

**macOS / Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

> `requirements-dev.txt` adds PyArrow (Parquet) and Gunicorn. `requirements.txt` is the slimmer production set.

### 3. Initialize the database and run

```bash
python manage.py migrate
python manage.py runserver
```

Open **http://127.0.0.1:8000/**. You should see the TerraSentinel dashboard with its filter bar and KPI cards.

### 4. (Optional) Create an admin user

```bash
python manage.py createsuperuser   # then visit /admin/
```

### Environment variables

Local development defaults to SQLite, filesystem media, and a local-only development secret. To use environment settings locally, copy `.env.example` to `.env` and replace its placeholders; Django reads `.env` automatically, while variables already set in the shell take precedence. `.env.example` is a template and is not loaded directly.

For deployment set:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Required in production |
| `DJANGO_DEBUG` | `False` in production and by default |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hosts |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Optional, e.g. `https://your-app.onrender.com` |
| `NWS_USER_AGENT` | Optional, identifies you to the NWS API |
| `DJANGO_SECURE_SSL_REDIRECT` | Optional, defaults to on when not in debug |

### Rebuild the data and retrain the models (optional)

The repo already ships trained models and `data_samples/summary.json`. To reproduce them (large downloads; the `data/` folder is git-ignored):

```bash
python manage.py build_datasets                  # download + clean all 6 categories
python manage.py build_datasets --category snowfall --skip-download
python manage.py train_models                    # or: --category snowfall
python manage.py export_data_samples             # refresh data_samples/summary.json
python manage.py fetch_geojson                   # cache boundary GeoJSON
python docs/generate_figures.py                  # regenerate README charts
```

## ✅ Testing

```bash
python manage.py test
```

The suite covers plan rules, wind chill, the storm-plan API, NWS alert parsing, community alerts and the data-sample export. External APIs are mocked, so no network is needed. Install `requirements-dev.txt` first, because one test writes Parquet and needs PyArrow.

## ☁️ Deployment

**Render** (configured in `render.yaml`)

1. Add `gunicorn` to `requirements.txt` (it is only in `requirements-dev.txt` today), or point the build at the dev file.
2. Render → **New → Blueprint** → select the repo. The blueprint sets build/start commands, `DJANGO_DEBUG=False`, a generated secret key and the Python version; the Render hostname is trusted automatically.
3. Check `/`, `/offline/`, `/sw.js`, `/api/alerts/winter/` and build one plan.
4. Free-tier services sleep when idle, so open the site a few minutes before a demo.

Manual equivalent:

```bash
pip install -r requirements.txt gunicorn
python manage.py collectstatic --noinput
python manage.py migrate --noinput
gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 120
```

**Vercel** (`vercel.json`) uses the slim `requirements.txt` (`xgboost-cpu`, no PyArrow).

### Deploying on Vercel with Supabase

1. Create a Supabase project and choose a database password. In **Project Settings → Database**, copy the transaction-pooler connection string (port `6543`) for `DATABASE_URL`; keep its username, project reference, region, and password unchanged. The application requires SSL and disables server-side cursors for this pooler.
2. In **Storage**, create a bucket for hazard media and make it public. In the bucket's S3 settings, create an access key and secret key. Keep these credentials private. Note the project's S3 endpoint and region, and the public bucket URL.
3. In Vercel → **Project Settings → Environment Variables**, set the following for each environment where the application should run:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Supabase transaction-pooler URL on port `6543` |
   | `DJANGO_SECRET_KEY` | A unique, randomly generated Django secret |
   | `DJANGO_DEBUG` | `False` |
   | `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated HTTPS origins for any custom domains; `https://*.vercel.app` is trusted automatically |
   | `S3_BUCKET_NAME` | The public Supabase Storage bucket name |
   | `S3_ACCESS_KEY_ID` | Supabase Storage S3 access key |
   | `S3_SECRET_ACCESS_KEY` | Supabase Storage S3 secret key |
   | `S3_ENDPOINT_URL` | `https://<project_ref>.storage.supabase.co/storage/v1/s3` |
   | `S3_REGION_NAME` | The region shown for the Supabase project |
   | `SUPABASE_PUBLIC_MEDIA_DOMAIN` | `<project_ref>.supabase.co/storage/v1/object/public/<bucket>` (no scheme) |

   Do not commit these values or put production credentials in `.env.example`. Vercel sets `VERCEL` automatically; Django limits each image and combined media uploads to 4 MB and rejects videos with a clear message.
4. Apply migrations against the Supabase database before deployment. From PowerShell, set the connection string in the current shell (do not paste it into source control), then run:

   ```powershell
   $env:DATABASE_URL = "<Supabase transaction-pooler URL>"
   $env:DJANGO_SECRET_KEY = "<local-only key>"
   $env:DJANGO_DEBUG = "True"
   python manage.py migrate
   ```

5. Add or confirm the environment variables for the Vercel deployment, then redeploy. Verify registration/login, report creation, and public image URLs after deployment.

Local development without `DATABASE_URL` continues to use SQLite and the local filesystem for media. Static files remain served through WhiteNoise.

## ⚠️ Known limitations

- The snowfall model has low precision (0.11) and is only a secondary signal.
- Some training variables are derived or imputed (ET₀/radiation via Hargreaves, missing wind).
- Year/month filtering on the historical views needs the full dataset; the deployed site uses precomputed aggregates (state filtering works).
- Vercel deployments require Supabase PostgreSQL and public Supabase Storage; the serverless filesystem is not persistent.
- Community reports are user-submitted and not independently verified.

## 👥 Team, credits & disclaimer

**Team:** [@SafriouiAzeddine](https://github.com/SafriouiAzeddine), [@HidaKhalid](https://github.com/khalidh005)

**Data & guidance:** [NOAA NCEI](https://www.ncei.noaa.gov/) (GHCN-Daily, Storm Events) · [National Weather Service](https://www.weather.gov/safety/winter) · [Open-Meteo](https://open-meteo.com/) · [American Red Cross](https://www.redcross.org/get-help/how-to-prepare-for-emergencies/types-of-emergencies/winter-storm.html) · [CDC](https://www.cdc.gov/winter-weather/) · OpenStreetMap · [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) (MIT)

**AI assistance:** an AI coding assistant helped implement the winter-emergency layer, the offline PWA, the neighbor check-in and deployment configuration; the team reviewed and tested the result.

> **Disclaimer:** TerraSentinel provides general preparedness guidance, not an official warning. Official guidance comes from the National Weather Service and local emergency services. **In an emergency, call 911.**
