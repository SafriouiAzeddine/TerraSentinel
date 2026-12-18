"""My Storm Plan service.

Combines three live sources - and nothing from the historical data/ folder:
  1. Open-Meteo 7-day forecast (hourly + daily) for the chosen place.
  2. The trained snowfall model, scored on that forecast through the
     existing ml_engine predictor helpers.
  3. Active NWS winter alerts for the state (apps.news.services).

The storms model is deliberately NOT scored here: it was trained on NOAA
Storm Events impact records and needs inputs a weather forecast cannot
provide (see seven_day_predictor). Wind risk is reported from the forecast
itself and labelled as such.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from django.core.cache import cache

from apps.data_engineering.dataset_metadata.us_states import normalize_state_name
from apps.ml_engine.prediction.seven_day_predictor import (
    FORECAST_DAILY_VARS,
    fetch_open_meteo_7day_forecast,
    generate_seven_day_predictions,
    score_forecast_rows,
)
from apps.news.services import get_winter_alerts
from apps.storm_plan.rules import (
    HOUSEHOLD_FLAGS,
    HOUSEHOLD_LABELS,
    build_plan_groups,
    frostbite_band,
    plan_level,
    wind_chill_c,
)

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"

DISCLAIMER = (
    "This plan is general preparedness guidance, not an official warning. "
    "Official guidance comes from the National Weather Service and your "
    "local emergency services. In an emergency, call 911."
)

GUIDANCE_SOURCES = [
    {"name": "NWS winter safety", "url": "https://www.weather.gov/safety/winter"},
    {"name": "American Red Cross winter storm preparedness",
     "url": "https://www.redcross.org/get-help/how-to-prepare-for-emergencies/types-of-emergencies/winter-storm.html"},
    {"name": "CDC winter weather", "url": "https://www.cdc.gov/winter-weather/"},
]

# A forecast day counts as dangerous when any of these hold. Thresholds are
# deliberately simple so they can be explained in the demo.
DANGEROUS_SNOW_CM = 5.0        # about 2 inches in a day
DANGEROUS_WIND_CHILL_C = -18.0  # 0 F
DANGEROUS_GUST_KMH = 70.0
DANGEROUS_COMBO_SNOW_CM = 2.5
DANGEROUS_COMBO_GUST_KMH = 50.0


class ForecastUnavailable(Exception):
    """Raised when Open-Meteo cannot be reached; views turn it into a 503."""


# ---------------------------------------------------------------------------
# Location
# ---------------------------------------------------------------------------

def resolve_location(state: str, city: str | None,
                     lat: float | None, lon: float | None) -> dict[str, Any]:
    """Resolve state (+ optional city or lat/lon) to forecast coordinates."""
    st = normalize_state_name(state)
    if not st:
        raise ValueError(f"Unknown US state: {state}")

    if lat is not None and lon is not None:
        return {"state": st, "place_name": city or f"{lat:.2f}, {lon:.2f}",
                "lat": lat, "lon": lon, "location_source": "coordinates you entered"}

    if city:
        found = _geocode_city(city, st["name"])
        if found:
            return {"state": st, "place_name": found["name"],
                    "lat": found["lat"], "lon": found["lon"],
                    "location_source": "Open-Meteo geocoding"}
        # Fall through to the state reference point, and say so in the plan.
        return {"state": st, "place_name": f"{st['city']} (state reference point)",
                "lat": st["lat"], "lon": st["lon"],
                "location_source": f"could not find '{city}', used the state reference point"}

    return {"state": st, "place_name": f"{st['city']} (state reference point)",
            "lat": st["lat"], "lon": st["lon"],
            "location_source": "state reference point"}


def _geocode_city(city: str, state_name: str) -> dict[str, Any] | None:
    cache_key = f"geocode_{city.strip().lower()}_{state_name.lower()}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached or None
    try:
        resp = requests.get(
            OPEN_METEO_GEOCODING_URL,
            params={"name": city, "count": 10, "language": "en",
                    "format": "json", "countryCode": "US"},
            timeout=8,
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
    except (requests.RequestException, ValueError):
        return None
    match = next(
        (r for r in results if (r.get("admin1") or "").lower() == state_name.lower()),
        results[0] if results else None,
    )
    found = None
    if match:
        found = {"name": f"{match.get('name')}, {state_name}",
                 "lat": float(match["latitude"]), "lon": float(match["longitude"])}
    cache.set(cache_key, found or {}, timeout=86400)
    return found


# ---------------------------------------------------------------------------
# Forecast
# ---------------------------------------------------------------------------

def fetch_place_forecast(lat: float, lon: float) -> dict[str, Any]:
    """7-day hourly + daily Open-Meteo forecast for one place (cached 30 min)."""
    cache_key = f"storm_plan_forecast_{round(lat, 3)}_{round(lon, 3)}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": ",".join(FORECAST_DAILY_VARS),
        "hourly": "temperature_2m,snowfall,wind_speed_10m,wind_gusts_10m",
        "timezone": "auto",
        "forecast_days": 7,
    }
    try:
        resp = requests.get(OPEN_METEO_FORECAST_URL, params=params, timeout=20)
        resp.raise_for_status()
        raw = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ForecastUnavailable(
            "The live forecast service (Open-Meteo) could not be reached. "
            "Please try again in a few minutes."
        ) from exc
    cache.set(cache_key, raw, timeout=1800)
    return raw


def _daily_rows(raw: dict[str, Any], location: dict[str, Any]) -> list[dict[str, Any]]:
    """Daily forecast rows in the shape the ml_engine predictor expects."""
    st = location["state"]
    daily = raw.get("daily", {})
    rows = []
    for i, date_str in enumerate(daily.get("time", [])):
        row = {
            "state_fips": st["fips"], "state_abbr": st["abbr"],
            "state_name": st["name"], "city_name": location["place_name"],
            "latitude": location["lat"], "longitude": location["lon"],
            "date": date_str,
        }
        for var in FORECAST_DAILY_VARS:
            vals = daily.get(var, [])
            row[var] = float(vals[i]) if i < len(vals) and vals[i] is not None else 0.0
        row["wind_chill_min_c"] = wind_chill_c(
            row["temperature_2m_min"], row["wind_speed_10m_max"])
        rows.append(row)
    return rows


def _is_dangerous_day(row: dict[str, Any]) -> bool:
    return (
        row["snowfall_sum"] >= DANGEROUS_SNOW_CM
        or row["wind_chill_min_c"] <= DANGEROUS_WIND_CHILL_C
        or row["wind_gusts_10m_max"] >= DANGEROUS_GUST_KMH
        or (row["snowfall_sum"] >= DANGEROUS_COMBO_SNOW_CM
            and row["wind_gusts_10m_max"] >= DANGEROUS_COMBO_GUST_KMH)
    )


def _first_dangerous_hour(raw: dict[str, Any]) -> datetime | None:
    """First forecast hour with heavy snow, extreme cold or damaging gusts.

    Hourly times are local to the place; Open-Meteo reports the UTC offset,
    so they are converted to aware datetimes for an honest "in about X
    hours" countdown.
    """
    hourly = raw.get("hourly", {})
    times = hourly.get("time", [])
    offset = timedelta(seconds=raw.get("utc_offset_seconds") or 0)
    tz = timezone(offset)
    for i, time_str in enumerate(times):
        def val(name: str) -> float:
            vals = hourly.get(name, [])
            return float(vals[i]) if i < len(vals) and vals[i] is not None else 0.0

        chill = wind_chill_c(val("temperature_2m"), val("wind_speed_10m"))
        if val("snowfall") >= 1.0 or chill <= DANGEROUS_WIND_CHILL_C \
                or val("wind_gusts_10m") >= DANGEROUS_GUST_KMH:
            return datetime.fromisoformat(time_str).replace(tzinfo=tz)
    return None


# ---------------------------------------------------------------------------
# "Why this risk?" - simple per-feature perturbation of the peak day
# ---------------------------------------------------------------------------

# Calm reference values: replacing a feature with its calm value and seeing
# how much the score drops shows how much that feature drives the risk.
_CALM_VALUES = {
    "temperature_2m_max": 5.0,
    "temperature_2m_min": 2.0,
    "temperature_2m_mean": 3.5,
    "precipitation_sum": 0.0,
    "rain_sum": 0.0,
    "precipitation_hours": 0.0,
    "wind_speed_10m_max": 10.0,
    "wind_gusts_10m_max": 20.0,
    "freezing_flag": 0.0,
}

_FEATURE_LABELS = {
    "temperature_2m_max": "Daytime temperature",
    "temperature_2m_min": "Night-time temperature",
    "temperature_2m_mean": "Average temperature",
    "precipitation_sum": "Total precipitation",
    "rain_sum": "Rainfall",
    "precipitation_hours": "Hours of precipitation",
    "wind_speed_10m_max": "Wind speed",
    "wind_gusts_10m_max": "Wind gusts",
    "freezing_flag": "Sub-zero temperatures",
}


def why_this_risk(rows: list[dict[str, Any]], scores: list[float] | None) -> dict[str, Any] | None:
    """Top factors behind the peak snowfall-risk day, by perturbation."""
    if not rows or not scores:
        return None
    peak_index = max(range(len(scores)), key=lambda i: scores[i])
    peak_row, peak_score = rows[peak_index], scores[peak_index]
    factors = []
    for feature, calm in _CALM_VALUES.items():
        if feature not in peak_row and feature != "freezing_flag":
            continue
        perturbed = dict(peak_row)
        perturbed[feature] = calm
        if feature == "temperature_2m_min":
            perturbed["freezing_flag"] = 0.0
        new_scores, _ = score_forecast_rows("snowfall", [perturbed])
        if not new_scores:
            continue
        drop = round(peak_score - new_scores[0], 4)
        if drop > 0.005:
            factors.append({"feature": feature,
                            "label": _FEATURE_LABELS.get(feature, feature),
                            "score_drop": drop})
    factors.sort(key=lambda f: f["score_drop"], reverse=True)
    return {
        "peak_date": peak_row["date"],
        "peak_score": peak_score,
        "top_factors": factors[:4],
        "method": (
            "Each forecast input was replaced one at a time with a calm value; "
            "the drop in the model score shows how much that input drives "
            "the risk. Inputs are correlated, so drops do not add up exactly."
        ),
        "model_card_note": (
            "Snowfall model (XGBoost): test ROC-AUC 0.97, but precision is "
            "only about 0.11 because heavy-snow days are rare (class "
            "imbalance). Treat the score as a risk indicator, not a guarantee."
        ),
    }


# ---------------------------------------------------------------------------
# Plan assembly
# ---------------------------------------------------------------------------

def build_storm_plan(state: str, city: str | None = None,
                     lat: float | None = None, lon: float | None = None,
                     household: dict[str, bool] | None = None) -> dict[str, Any]:
    location = resolve_location(state, city, lat, lon)
    st = location["state"]
    household = {flag: bool((household or {}).get(flag)) for flag in HOUSEHOLD_FLAGS}

    raw = fetch_place_forecast(location["lat"], location["lon"])
    rows = _daily_rows(raw, location)
    if not rows:
        raise ForecastUnavailable("The forecast service returned no data for this place.")

    scores, metadata = score_forecast_rows("snowfall", rows)
    alerts_payload = get_winter_alerts(state=st["abbr"])

    dangerous_rows = [r for r in rows if _is_dangerous_day(r)]
    first_dangerous = dangerous_rows[0] if dangerous_rows else None
    worst_snow = max(rows, key=lambda r: r["snowfall_sum"])
    coldest = min(rows, key=lambda r: r["wind_chill_min_c"])
    windiest = max(rows, key=lambda r: r["wind_gusts_10m_max"])

    hours_until = None
    first_hour = _first_dangerous_hour(raw)
    if first_hour is not None:
        delta = first_hour - datetime.now(timezone.utc)
        hours_until = max(0, round(delta.total_seconds() / 3600))
    elif first_dangerous is not None:
        # Daily danger without a single dangerous hour: count to that date.
        target = datetime.fromisoformat(first_dangerous["date"]).replace(
            tzinfo=timezone.utc)
        hours_until = max(0, round((target - datetime.now(timezone.utc)).total_seconds() / 3600))

    context = {
        "household": household,
        "dangerous": first_dangerous is not None,
        "heavy_snow": worst_snow["snowfall_sum"] >= DANGEROUS_SNOW_CM,
        "extreme_cold": coldest["wind_chill_min_c"] <= DANGEROUS_WIND_CHILL_C,
        "high_wind": windiest["wind_gusts_10m_max"] >= DANGEROUS_GUST_KMH,
        "ice_risk": any(r["rain_sum"] >= 2.0 and r["temperature_2m_min"] < 0 for r in rows),
        "hours_until": hours_until,
        "has_alerts": bool(alerts_payload.get("alerts")),
    }

    headline = _headline(context, first_dangerous, worst_snow, coldest, windiest,
                         location, hours_until)

    daily = []
    for i, row in enumerate(rows):
        daily.append({
            "date": row["date"],
            "snowfall_cm": round(row["snowfall_sum"], 1),
            "temp_min_c": round(row["temperature_2m_min"], 1),
            "temp_max_c": round(row["temperature_2m_max"], 1),
            "wind_chill_min_c": row["wind_chill_min_c"],
            "wind_gusts_kmh": round(row["wind_gusts_10m_max"], 0),
            "dangerous": _is_dangerous_day(row),
            "snowfall_risk_score": scores[i] if scores else None,
        })

    return {
        "place": {
            "state_abbr": st["abbr"], "state_name": st["name"],
            "place_name": location["place_name"],
            "lat": location["lat"], "lon": location["lon"],
            "location_source": location["location_source"],
        },
        "household": household,
        "household_labels": [HOUSEHOLD_LABELS[f] for f in HOUSEHOLD_FLAGS if household[f]],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "level": plan_level(context),
        "headline": headline,
        "hours_until_danger": hours_until,
        "first_dangerous_date": first_dangerous["date"] if first_dangerous else None,
        "summary": {
            "total_snowfall_7d_cm": round(sum(r["snowfall_sum"] for r in rows), 1),
            "worst_snow_day": {"date": worst_snow["date"],
                               "snowfall_cm": round(worst_snow["snowfall_sum"], 1)},
            "coldest_wind_chill_c": coldest["wind_chill_min_c"],
            "frostbite": frostbite_band(coldest["wind_chill_min_c"]),
            "max_wind_gusts_kmh": round(windiest["wind_gusts_10m_max"], 0),
        },
        "daily_forecast": daily,
        "model_risk": {
            "category": "snowfall",
            "available": scores is not None,
            "selected_model": (metadata or {}).get("selected_model"),
            "peak_score": max(scores) if scores else None,
            "note": None if scores else (
                "Snowfall model unavailable; this plan uses the live "
                "forecast and NWS alerts only."
            ),
            "storms_note": (
                "The storms model is trained on historical impact records "
                "and cannot score a weather forecast, so wind risk above "
                "comes from the forecast itself, not from that model."
            ),
        },
        "why_this_risk": why_this_risk(rows, scores),
        "alerts": alerts_payload.get("alerts", []),
        "alerts_available": alerts_payload.get("available", False),
        "alerts_message": alerts_payload.get("message"),
        "groups": build_plan_groups(context),
        "disclaimer": DISCLAIMER,
        "guidance_sources": GUIDANCE_SOURCES,
        "forecast_source": "Open-Meteo 7-day forecast (live)",
    }


def _headline(context, first_dangerous, worst_snow, coldest, windiest,
              location, hours_until) -> str:
    place = location["place_name"]
    if first_dangerous is None:
        return (f"No dangerous winter weather forecast for {place} in the "
                "next 7 days. A good week to check your emergency kit.")
    when = (f"in about {hours_until} hours" if hours_until is not None
            else f"on {first_dangerous['date']}")
    if context["heavy_snow"]:
        what = (f"Heavy snow expected {when} "
                f"(up to {worst_snow['snowfall_sum']:.0f} cm on {worst_snow['date']})")
    elif context["extreme_cold"]:
        what = (f"Dangerous cold expected {when} "
                f"(wind chill down to {coldest['wind_chill_min_c']:.0f} °C)")
    elif context["high_wind"]:
        what = (f"Damaging wind gusts expected {when} "
                f"(up to {windiest['wind_gusts_10m_max']:.0f} km/h)")
    else:
        what = f"Difficult winter weather expected {when}"
    return (f"{what} near {place}: charge devices, stock up, prepare a "
            "heat-free room, and check on a neighbor who lives alone.")


# ---------------------------------------------------------------------------
# First-responder briefing (feature 4)
# ---------------------------------------------------------------------------

def build_responder_briefing(top_n: int = 8) -> dict[str, Any]:
    """Top-risk states for the next 7 days, for a printable one-pager."""
    outlook = generate_seven_day_predictions("snowfall")
    alerts_payload = get_winter_alerts()
    by_state_alerts = alerts_payload.get("by_state", {})

    states = sorted(
        outlook.get("state_outlook", []),
        key=lambda s: (s.get("peak_risk_score") is not None,
                       s.get("peak_risk_score") or 0,
                       s.get("total_snowfall_7d_cm") or 0),
        reverse=True,
    )[:top_n]

    briefing_states = []
    for entry in states:
        alert = by_state_alerts.get(entry["state_abbr"], {})
        score = entry.get("peak_risk_score")
        score_text = f"{score:.0%} peak snowfall risk" if score is not None else "model unavailable"
        briefing_states.append({
            **entry,
            "winter_alerts": alert.get("events", []),
            "alert_level": alert.get("level"),
            "summary": (
                f"{entry['state_name']}: {score_text}, "
                f"{entry.get('total_snowfall_7d_cm', 0):.0f} cm snow forecast over 7 days, "
                f"gusts to {entry.get('max_wind_gust_kmh', 0):.0f} km/h"
                + (f"; active: {', '.join(alert['events'])}." if alert.get("events")
                   else "; no active winter alerts.")
            ),
        })

    why = None
    if briefing_states:
        top = briefing_states[0]
        rows = fetch_open_meteo_7day_forecast(state_abbr=top["state_abbr"])
        scores, _ = score_forecast_rows("snowfall", rows)
        why = why_this_risk(rows, scores)
        if why:
            why["state_name"] = top["state_name"]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "period_start": outlook.get("period_start"),
        "period_end": outlook.get("period_end"),
        "ml_available": outlook.get("ml_available", False),
        "model_info": outlook.get("model_info", {}),
        "states": briefing_states,
        "why_this_risk": why,
        "alerts_available": alerts_payload.get("available", False),
        "alerts_count": alerts_payload.get("count", 0),
        "disclaimer": DISCLAIMER,
        "sources": "Open-Meteo 7-day forecast + ClimaGuard snowfall model + NWS active alerts",
    }
