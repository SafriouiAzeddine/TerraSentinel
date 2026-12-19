# ClimaGuard USA — Winter Emergency Services

A personalized, offline-capable winter storm action plan for households.
Prepare, respond, check on your neighbors.

- Hackathon: Hackstead: Winterfest (theme: Winter Emergency Services)
- Live demo: <ADD LINK>
- Demo video: <ADD LINK>

## The problem

Official winter warnings say what weather is coming, but households still
need to know what to do, and when. A family with an elderly parent, medical
equipment that needs electricity, or no car needs different advice from a
family without those needs. Power and internet can also fail during a
storm, so the plan has to keep working offline.

## What it does

**My Storm Plan.** Pick a state, optionally a city, and tick who is in your
household (elderly person, young children, pets, medical equipment that
needs electricity, no car, electric-only heating, lives alone,
rural/remote). You get a time-ordered checklist in four phases — Next 24
hours, Before the storm, During, After — that changes with your answers.
The plan is printable, shareable by link, saved on your device, and can be
read aloud.

**Live NWS winter alerts.** Active National Weather Service winter alerts
(Winter Storm Warning/Watch, Blizzard Warning, Ice Storm Warning, Wind
Chill / Extreme Cold Warning, Winter Weather Advisory, Lake Effect Snow
Warning, and similar) are shown in a banner at the top of the page and in
your plan for your state. If the NWS service cannot be reached, the page
says alerts are unavailable instead of failing.

**Offline-first PWA (+ fridge card).** The app can be installed ("Add to
Home Screen"). A service worker caches the app and an emergency checklist
page (`/offline/`), and your last plan is saved on the device, so both open
with no internet. A printable fridge card shows the key actions, emergency
numbers, and a QR code (generated in the browser) that opens your plan.

**Check on your neighbors.** After you build a plan, pick a neighbor type
(elderly, lives alone, has medical equipment, has young children, no car)
and optionally a first name. You get a short ready-to-send check-in message
timed from your plan, plus a short neighbor checklist covering heat, food
and water, medicines, phone charge, who to call, and when to call 911.
Nothing is stored in a database.

**For responders.** A small "For first responders" link in the plan page
footer opens a printable one-page briefing: top-risk states for the next 7
days, expected snow, gusts, active alerts, and one summary line per state.

## How the plan works

1. You enter a location (state, optional city or coordinates).
2. The backend fetches the Open-Meteo 7-day forecast for that place.
3. A forecast day counts as dangerous when any of these thresholds is
   crossed: snowfall >= 5 cm in a day, wind chill <= -18 °C, wind gusts
   >= 70 km/h, or the combo rule (>= 2.5 cm snow with gusts >= 50 km/h).
   These thresholds are the primary explanation shown next to the risk.
4. Wind chill is computed with the NWS formula, with a frostbite-time band
   from the NWS chart.
5. Active NWS winter alerts for the state are added; an official alert
   overrides this plan.
6. A readable rules table in `apps/storm_plan/rules.py` turns the forecast
   and your household answers into the four-phase checklist. The advice
   follows NWS, American Red Cross, and CDC winter-safety guidance.
7. The ML snowfall score is a secondary signal only. It is shown as a
   score, not a probability, and it does not drive the plan.

## Architecture

```
Browser (vanilla JS + service worker + localStorage)
        |
        |  HTTPS: /, /offline/, /sw.js, /manifest.webmanifest
        |         /api/plan/, /api/plan/neighbor/,
        |         /api/plan/responder-briefing/, /api/alerts/winter/
        v
Django + Django REST Framework
  apps/storm_plan   plan rules, neighbor check-in, responder briefing
  apps/news         get_winter_alerts() -> /api/alerts/winter/
  apps/ml_engine    snowfall model scoring of the forecast
  apps/dashboard    page, /sw.js, manifest, /offline/
        |
        +--> Open-Meteo forecast + geocoding APIs (live, no key)
        +--> NWS api.weather.gov active alerts (live, no key)

Offline cache layer: the service worker caches the app shell and the
emergency checklist; the last generated plan and check-in are kept in
localStorage on the device. Live API responses are never served stale as
if they were current.
```

## Tech stack

- Backend: Python, Django 6, Django REST Framework
- ML: XGBoost snowfall model (joblib), scikit-learn, pandas, NumPy
- Frontend: vanilla JavaScript (no framework, no build step), hand-written
  CSS, service worker PWA
- Live data: Open-Meteo forecast and geocoding APIs; NWS active alerts API
  (api.weather.gov). Neither needs an API key.
- Deployment: Render, SQLite, gunicorn, WhiteNoise
- Third-party library: qrcode-generator v1.4.4 (MIT license), vendored at
  `static/js/vendor/qrcode.min.js` for the fridge-card QR code

Only what the deployed product uses is listed here.

## Data and model (honest limits)

Live data comes from Open-Meteo (forecast and geocoding) and the National
Weather Service (active alerts). The snowfall model was trained on
historical NOAA GHCN-Daily station data. It is an XGBoost classifier; the
label is a heavy-snow day: >= 10 cm of snow in a day or >= 20 cm over 3
days. Test results from `apps/ml_engine/evaluation/snowfall_evaluation.json`:
ROC-AUC 0.9718, precision 0.1138, recall 0.3937, with 176 true positives
against 1,370 false positives on the test set.

Precision is low because heavy-snow days are rare (class imbalance): most
days the model flags are not heavy-snow days, so the score can over-warn.
Also, precipitation and rain inputs are close to the label the model was
trained on, which is another reason the score is only a secondary
indicator. The plan itself is driven by the forecast thresholds above and
by NWS alerts. The model does not predict storms, and its score is not a
probability.

The storms and floods models were trained on historical impact records and
cannot score a weather forecast, so the plan does not use them; wind risk
in the plan comes from the forecast itself. The full historical datasets
are not deployed with the site, and no live feature depends on them.

## What was built by whom (AI assistance)

I built the original ClimaGuard USA platform (Django app structure, data
pipelines, model training). For the Winterfest deadline I used an AI coding
assistant to help implement the winter-emergency layer, the offline PWA,
the neighbor check-in, and the deployment configuration. I reviewed and
tested this code and can explain it.

## Run it locally

### Windows 11 (PowerShell)

From the project folder (the one containing `manage.py`):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Then open <http://127.0.0.1:8000/>. Success looks like: My Storm Plan
opens directly, with the tagline "Winter Emergency Services: prepare,
respond, check on your neighbors", the NWS alerts banner at the top, and
the state/city/household form with a "Build my plan" button.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Then open <http://127.0.0.1:8000/> and check for the same landing page.

## Run the tests

```bash
python manage.py test
```

Expected: `Ran 41 tests ... OK`. The tests mock Open-Meteo and NWS, so no
network is needed.

## Deploy on Render

1. Push this repo to GitHub. Note: `data/`, `.venv/`, and the heatwaves
   model file (over GitHub's 100 MB limit) are git-ignored on purpose; the
   deployed product does not need them.
2. On Render: **New → Blueprint**, select the repo. `render.yaml` sets the
   build/start commands, `DJANGO_DEBUG=False`, a generated
   `DJANGO_SECRET_KEY`, and the Python version. Allowed hosts and CSRF
   origins pick up the Render hostname automatically. See `.env.example`
   for every environment variable, including `ENABLE_LEGACY_DASHBOARD`
   (leave it unset/False for the deployed product).
3. Wait for the deploy, then open the URL and check `/`, `/offline/`,
   `/sw.js`, `/api/alerts/winter/`, and building one plan.
4. Free-tier services sleep when idle: open the link once a few minutes
   before recording the demo so it is awake.

Manual equivalent of the deploy commands:

```bash
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 120
```

## Project structure

```
config/            Django settings (environment-based) and root URLs
apps/storm_plan/   My Storm Plan, neighbor check-in, responder briefing;
                   rules.py is the readable rules table
apps/news/         NWS winter alerts (get_winter_alerts, /api/alerts/winter/)
apps/ml_engine/    trained models and snowfall scoring of the forecast
apps/dashboard/    landing page, /sw.js, manifest, /offline/ checklist
static/            vanilla JS, CSS, PWA manifest and icons
templates/         storm plan, responder briefing, offline checklist pages
```

Legacy analytics code (the six-hazard dashboard, historical analysis, map,
news feed, and the other hazard models) is kept in the repo but disabled
by `ENABLE_LEGACY_DASHBOARD` (default False); it is not part of the
deployed product.

## Demo script (3–5 min)

1. **(0:00) The problem.** "A winter storm is coming. Official warnings
   tell you what is coming — families still ask: what do we do, and when?"
   Show the landing page: tagline, live NWS alerts banner, plan form.
2. **(0:40) My Storm Plan.** Pick Minnesota, tick elderly person, medical
   equipment, and pets. Click "Build my plan". Point at the headline, the
   wind-chill and frostbite line, and how the checklist changed because of
   the checkboxes: charge medical batteries and plan to move early, bring
   pets in, arrange snow clearing so the elderly person does not shovel.
3. **(1:50) Why this risk?** Show the forecast thresholds first (snowfall
   >= 5 cm, wind chill <= -18 °C, gusts >= 70 km/h, combo rule), then the
   honest model note: the score is a secondary indicator, precision is
   about 0.11 because heavy-snow days are rare, so it can over-warn. It is
   not a probability.
4. **(2:30) Check on your neighbors.** In the neighbor card, pick "elderly"
   and a first name. Show the ready-to-send message with the hours until
   dangerous weather, copy it, and show the neighbor checklist.
5. **(3:10) Offline.** Turn on airplane mode / DevTools offline and reload:
   the saved plan is still there with the offline indicator, and the
   emergency checklist page opens. Show the printable fridge card with its
   QR code. "When the power and internet go, the plan stays."
6. **(3:50) For responders + close.** Open the one-page responder briefing
   from the plan page footer: top-risk states, expected snow, gusts,
   active alerts. Close with the disclaimer on screen: "Prepare, respond,
   check on your neighbors — and always follow official NWS guidance; in
   an emergency, call 911."

## Disclaimer

General preparedness guidance, not an official warning. Official guidance
comes from the National Weather Service and local emergency services. In
an emergency, call 911.

## Credits and sources

- National Weather Service (NWS): active alerts, winter safety guidance,
  wind chill formula and frostbite chart — <https://www.weather.gov/safety/winter>
- Open-Meteo: 7-day forecast and geocoding APIs — <https://open-meteo.com/>
- American Red Cross: winter storm preparedness guidance —
  <https://www.redcross.org/get-help/how-to-prepare-for-emergencies/types-of-emergencies/winter-storm.html>
- CDC: winter weather guidance — <https://www.cdc.gov/winter-weather/>
- qrcode-generator v1.4.4 (MIT license): fridge-card QR code, generated in
  the browser
