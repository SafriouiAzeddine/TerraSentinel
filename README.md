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

![TerraSentinel dashboard](docs/images/01-overview.png)

## Contents

[Problem](#problem) · [Features](#features) · [Screenshots](#screenshots) · [Architecture](#architecture) · [Data and ML](#data-and-machine-learning) · [Getting started](#getting-started) · [API](#api) · [Deployment](#deployment) · [Limitations](#limitations) · [Team](#team-and-credits)

## Problem

Official warnings say **what weather is coming**, but households still need to know **what to do, and when**. Needs differ for a family with an elderly relative, powered medical equipment or no car. Power and internet can also fail, so a plan should remain available offline.

TerraSentinel currently covers the **United States**.

## Features

| Feature | Description |
|---|---|
| **My Next Plan** | Time-ordered checklist for winter, storm, flood, heat, drought or earthquake, tailored to location and household needs. Printable, shareable and readable aloud. |
| **Weather alerts** | Live National Weather Service (NWS) alerts, with a clear message when the service is unreachable. |
| **7-day risk outlook** | Open-Meteo forecasts scored by machine-learning models. |
| **Offline access** | Installable PWA with a cached emergency checklist, your last plan and a printable fridge card. |
| **Intelligence map** | State, county and city views, plus historical analysis from 1995 to 2025. |
| **Community alerts** | Hazard reports with media, community confirmation and automatic expiry. |
| **Responder briefing** | Printable summary of the top-risk states for the next 7 days. |
| **Neighbor check-in** | Ready-to-send message and short checklist. |

## Screenshots

| Household plan | Intelligence map |
|---|---|
| ![Plan](docs/images/02-storm-plan.png) | ![Map](docs/images/03-intelligence-map.png) |
| **Predictions** | **Community alerts** |
| ![Predictions](docs/images/05-predictions.png) | ![Community alerts](docs/images/06-community-alerts.png) |

## Architecture

```mermaid
flowchart LR
  UI["Browser PWA<br/>JavaScript, Leaflet, Chart.js"] -->|"/api/*"| API["Django + DRF"]
  API --> EXT["Open-Meteo, NWS,<br/>OpenStreetMap, RSS"]
  API --> ML["ML models (joblib)"]
  API --> DB[("SQLite or PostgreSQL")]
  API --> SUM[("Historical summaries")]
```

**Stack:** Python 3.12, Django 6.1, Django REST Framework, XGBoost, LightGBM, scikit-learn, pandas, vanilla JavaScript, Leaflet, Chart.js, service worker.

### How plans are built

Checklists come from a transparent rules table (`apps/storm_plan/rules.py`), not from the ML models. Planning thresholds are simplified and are **not official warning criteria**.

| Hazard | Planning trigger |
|---|---|
| Winter | Snow ≥ 5 cm/day, wind chill ≤ −18 °C, gusts ≥ 70 km/h, or snow ≥ 2.5 cm with gusts ≥ 50 km/h |
| Storm | Gusts ≥ 70 km/h (severe at 90), or rain ≥ 20 mm/day with gusts ≥ 50 km/h |
| Flood | Rain ≥ 35 mm/day or ≥ 90 mm over 7 days |
| Heat | Max temperature ≥ 35 °C or apparent temperature ≥ 38 °C |
| Drought | 7-day rain ≤ 10 mm with ET0 ≥ 20 mm, or water deficit ≥ 20 mm |
| Earthquake | General preparedness only (no forecast) |

## Data and machine learning

Sources are NOAA GHCN-Daily (51 stations) and NOAA Storm Events. The pipeline runs ingestion, cleaning, validation, feature engineering and Parquet export.

| Category | Cleaned records | Period |
|---|---:|---|
| Storms | 1,083,661 | 1996–2025 |
| Snowfall, drought, heatwaves, extreme precipitation | 576,365 each | 1995–2025 |
| Floods | 183,577 | 1996–2025 |

Three candidate algorithms are compared per hazard, using chronological train, validation and test splits to avoid future leakage.

| Hazard | Selected model | Primary metric |
|---|---|---|
| Snowfall | XGBoost | ROC-AUC 0.9718 |
| Storms | HistGradientBoosting | F1 0.9443 |
| Drought | XGBoost | F1 0.9968 |
| Floods | LightGBM | F2 0.3768 |
| Extreme precipitation | XGBoost | F1 0.5989 |
| Heatwaves (regression) | Random Forest | RMSE 0.0035 |

**Interpret with care:**

- The snowfall model has precision 0.114 and recall 0.394: it raises many false alarms and misses events. It is only a secondary signal.
- Storm and flood models cannot score weather forecasts, so plans do not use them.
- Drought and heatwave scores are likely optimistic because labels derive from the same weather variables.

## Getting started

Requirements: Python 3.12 and Git.

```bash
git clone https://github.com/SafriouiAzeddine/terrasentinel.git
cd terrasentinel
python3.12 -m venv .venv          # Windows: py -3.12 -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000/.

### Local environment (`.env`)

`DJANGO_DEBUG` defaults to `False` for production safety, which enables HTTPS redirects and secure-only cookies. For local HTTP development, create a `.env` file in the project root (ignored by Git):

```env
DJANGO_DEBUG=True
```

To configure PostgreSQL, Supabase Storage, or custom origins locally, copy `.env.example` to `.env` and fill in your values while keeping `DJANGO_DEBUG=True`. Keep `DJANGO_DEBUG=False` in production (Vercel).

Run the tests (external APIs are mocked):

```bash
python manage.py test
```

Optionally rebuild the data and retrain (large downloads):

```bash
python manage.py build_datasets
python manage.py train_models
python manage.py export_data_samples
python manage.py fetch_geojson
```

## API

| Endpoint | Description |
|---|---|
| `/api/plan/` | Hazard plan (`state` required; `hazard`, `city`, `lat`, `lon`) |
| `/api/plan/responder-briefing/` | Top-risk states |
| `/api/alerts/winter/?state=MN` | Winter alerts |
| `/api/news/` | Alerts and RSS news |
| `/api/predictions/seven-day/` | 7-day ML outlook |
| `/api/climate/dashboard/` | Historical dashboard data |
| `/api/geospatial/states/` | State boundaries |
| `/api/community-reports/` | List reports; create with login |

## Project structure

```text
config/      settings and URLs
apps/        plans, news, ML, data pipeline, community alerts, maps
templates/   HTML pages
static/      CSS, JavaScript, icons
docs/        screenshots and figures
```

## Deployment

- **Render:** create a Blueprint from `render.yaml`. Add `gunicorn` to `requirements.txt` first.
- **Vercel:** uses `vercel.json` and requires Supabase PostgreSQL and public Supabase Storage. Set `DATABASE_URL`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False` and the `S3_*` and `SUPABASE_PUBLIC_MEDIA_DOMAIN` variables listed in `.env.example`, then run `python manage.py migrate` against the database.

Never commit secrets.

## Limitations

- Some training variables are derived or imputed.
- Models learn from station observations but score gridded forecasts.
- The deployed site uses precomputed historical aggregates, so year and month filtering needs the full dataset.
- Vercel limits image uploads to 4 MB and disables video uploads.
- Community reports are not independently verified.

## Team and credits

**Team:** [@SafriouiAzeddine](https://github.com/SafriouiAzeddine), [@HidaKhalid](https://github.com/khalidh005)

**Data and guidance:** NOAA NCEI, National Weather Service, Open-Meteo, American Red Cross, CDC, OpenStreetMap, [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) (MIT).

**AI assistance:** an AI coding assistant helped implement the winter-emergency layer, offline PWA, neighbor check-in and deployment configuration. The team reviewed and tested the result.

> **Disclaimer:** TerraSentinel provides general preparedness guidance, not official warnings. Follow the National Weather Service and local emergency services. **In an emergency in the US, call 911.**
