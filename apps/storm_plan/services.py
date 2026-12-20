"""Forecast-aware plans for weather hazards and preparedness-only earthquakes."""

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
from apps.news.services import get_hazard_alerts, get_winter_alerts
from apps.storm_plan.rules import (
    HAZARD_LABELS,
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

# Simple forecast thresholds; these are planning triggers, not official
# warning criteria.
DANGEROUS_SNOW_CM = 5.0        # about 2 inches in a day
DANGEROUS_WIND_CHILL_C = -18.0  # 0 F
DANGEROUS_GUST_KMH = 70.0
DANGEROUS_COMBO_SNOW_CM = 2.5
DANGEROUS_COMBO_GUST_KMH = 50.0
STORM_SEVERE_GUST_KMH = 90.0
STORM_HEAVY_RAIN_MM = 20.0
STORM_HEAVY_RAIN_GUST_KMH = 50.0
FLOOD_DAILY_RAIN_MM = 35.0
FLOOD_SEVEN_DAY_RAIN_MM = 90.0
HEAT_MAX_C = 35.0
HEAT_APPARENT_C = 38.0
DROUGHT_SEVEN_DAY_RAIN_MM = 10.0
DROUGHT_SEVEN_DAY_ET0_MM = 20.0
DROUGHT_WATER_DEFICIT_MM = 20.0

GUIDANCE_SOURCES = {
    "winter": [
        {"name": "NWS winter safety", "url": "https://www.weather.gov/safety/winter"},
        {"name": "American Red Cross winter storms", "url": "https://www.redcross.org/get-help/how-to-prepare-for-emergencies/types-of-emergencies/winter-storm.html"},
        {"name": "CDC winter weather", "url": "https://www.cdc.gov/winter-weather/"},
    ],
    "storm": [
        {"name": "NWS severe weather safety", "url": "https://www.weather.gov/safety"},
        {"name": "Ready.gov severe weather", "url": "https://www.ready.gov/severe-weather"},
        {"name": "American Red Cross severe weather", "url": "https://www.redcross.org/get-help/how-to-prepare-for-emergencies/types-of-emergencies/thunderstorm.html"},
    ],
    "flood": [
        {"name": "NWS flood safety", "url": "https://www.weather.gov/safety/flood"},
        {"name": "Ready.gov floods", "url": "https://www.ready.gov/floods"},
        {"name": "American Red Cross floods", "url": "https://www.redcross.org/get-help/how-to-prepare-for-emergencies/types-of-emergencies/flood.html"},
    ],
    "heat": [
        {"name": "CDC extreme heat", "url": "https://www.cdc.gov/heat-health/"},
        {"name": "NWS heat safety", "url": "https://www.weather.gov/safety/heat"},
        {"name": "Ready.gov extreme heat", "url": "https://www.ready.gov/heat"},
    ],
    "drought": [
        {"name": "Ready.gov drought", "url": "https://www.ready.gov/drought"},
        {"name": "EPA drought and water conservation", "url": "https://www.epa.gov/water-research/drought-resources"},
        {"name": "CDC water emergencies", "url": "https://www.cdc.gov/water-emergency/"},
    ],
    "earthquake": [
        {"name": "USGS earthquake safety", "url": "https://www.usgs.gov/programs/earthquake-hazards/earthquake-safety"},
        {"name": "Ready.gov earthquakes", "url": "https://www.ready.gov/earthquakes"},
        {"name": "American Red Cross earthquakes", "url": "https://www.redcross.org/get-help/how-to-prepare-for-emergencies/types-of-emergencies/earthquake.html"},
    ],
}


class ForecastUnavailable(Exception):
    """Raised when Open-Meteo cannot be reached or returns no usable days."""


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
        "hourly": (
            "temperature_2m,apparent_temperature,precipitation,snowfall,"
            "wind_speed_10m,wind_gusts_10m"
        ),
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


def _is_dangerous_day(row: dict[str, Any], hazard: str = "winter") -> bool:
    """Apply the documented planning threshold for one forecast day."""
    gust = row.get("wind_gusts_10m_max") or 0.0
    rain = row.get("precipitation_sum") or 0.0
    if hazard == "winter":
        chill = row.get("wind_chill_min_c") or 0.0
        snow = row.get("snowfall_sum") or 0.0
        return (
            snow >= DANGEROUS_SNOW_CM
            or chill <= DANGEROUS_WIND_CHILL_C
            or gust >= DANGEROUS_GUST_KMH
            or (snow >= DANGEROUS_COMBO_SNOW_CM
                and gust >= DANGEROUS_COMBO_GUST_KMH)
        )
    if hazard == "storm":
        return gust >= DANGEROUS_GUST_KMH or (
            rain >= STORM_HEAVY_RAIN_MM and gust >= STORM_HEAVY_RAIN_GUST_KMH
        )
    if hazard == "flood":
        return rain >= FLOOD_DAILY_RAIN_MM
    if hazard == "heat":
        return (
            (row.get("temperature_2m_max") or 0.0) >= HEAT_MAX_C
            or (row.get("apparent_temperature_max") or 0.0) >= HEAT_APPARENT_C
        )
    return False


def _first_dangerous_hour(
    raw: dict[str, Any], hazard: str = "winter"
) -> datetime | None:
    """First forecast hour crossing an acute, hazard-specific threshold.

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

        temp = val("temperature_2m")
        apparent = val("apparent_temperature")
        rain = val("precipitation")
        gust = val("wind_gusts_10m")
        chill = wind_chill_c(temp, val("wind_speed_10m"))
        dangerous = (
            hazard == "winter" and (
                val("snowfall") >= 1.0
                or chill <= DANGEROUS_WIND_CHILL_C
                or gust >= DANGEROUS_GUST_KMH
            )
        ) or (
            hazard == "storm" and (
                gust >= DANGEROUS_GUST_KMH
                or (rain >= 8.0 and gust >= STORM_HEAVY_RAIN_GUST_KMH)
            )
        ) or (
            hazard == "flood" and rain >= 8.0
        ) or (
            hazard == "heat"
            and (temp >= HEAT_MAX_C or apparent >= HEAT_APPARENT_C)
        )
        if dangerous:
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
            "Snowfall prediction engine: test ROC-AUC 0.97, but precision is "
            "only about 0.11 because heavy-snow days are rare (class "
            "imbalance). Treat the score as a risk indicator, not a guarantee."
        ),
    }


# ---------------------------------------------------------------------------
# Plan assembly
# ---------------------------------------------------------------------------

def build_storm_plan(
    state: str,
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    household: dict[str, bool] | None = None,
    hazard: str = "winter",
) -> dict[str, Any]:
    """Build the existing winter plan contract or a tailored hazard plan."""
    if hazard not in HAZARD_LABELS:
        raise ValueError(f"Unknown hazard: {hazard}")

    location = resolve_location(state, city, lat, lon)
    st = location["state"]
    household = {flag: bool((household or {}).get(flag)) for flag in HOUSEHOLD_FLAGS}

    raw = None
    rows = []
    forecast_error = None
    if hazard != "earthquake":
        try:
            raw = fetch_place_forecast(location["lat"], location["lon"])
            rows = _daily_rows(raw, location)
            if not rows:
                forecast_error = "Open-Meteo returned no daily forecast data."
        except ForecastUnavailable as exc:
            forecast_error = str(exc)
    forecast_available = bool(rows) if hazard != "earthquake" else False

    scores = None
    if hazard == "winter" and rows:
        scores, _metadata = score_forecast_rows("snowfall", rows)

    if hazard == "winter":
        alerts_payload = get_winter_alerts(state=st["abbr"])
    elif hazard == "earthquake":
        alerts_payload = {
            "available": True, "alerts": [], "message": None,
        }
    else:
        alerts_payload = get_hazard_alerts(hazard, state=st["abbr"])

    rain_7d = sum(row["precipitation_sum"] for row in rows)
    et0_7d = sum(row["et0_fao_evapotranspiration"] for row in rows)
    water_balance_7d = rain_7d - et0_7d
    max_gust = max((row["wind_gusts_10m_max"] for row in rows), default=0.0)
    max_temp = max((row["temperature_2m_max"] for row in rows), default=0.0)
    max_apparent = max((row["apparent_temperature_max"] for row in rows), default=0.0)
    max_rain_day = max((row["precipitation_sum"] for row in rows), default=0.0)
    max_snow = max((row["snowfall_sum"] for row in rows), default=0.0)
    worst_snow = max(rows, key=lambda row: row["snowfall_sum"], default=None)
    coldest_wind_chill = min(
        (row["wind_chill_min_c"] for row in rows), default=0.0
    )
    drought_risk = (
        rain_7d <= DROUGHT_SEVEN_DAY_RAIN_MM
        and et0_7d >= DROUGHT_SEVEN_DAY_ET0_MM
    ) or water_balance_7d <= -DROUGHT_WATER_DEFICIT_MM

    dangerous_days = [
        _is_dangerous_day(row, hazard) for row in rows
    ]
    if hazard == "flood" and rain_7d >= FLOOD_SEVEN_DAY_RAIN_MM and dangerous_days:
        dangerous_days[0] = True
    if hazard == "drought" and drought_risk:
        dangerous_days = [True] + dangerous_days[1:]
    first_dangerous = next(
        (row for row, is_dangerous in zip(rows, dangerous_days) if is_dangerous),
        None,
    )

    if hazard == "winter":
        critical = (
            max_snow >= 10.0 or coldest_wind_chill <= -28.0 or max_gust >= 90.0
        )
    elif hazard == "storm":
        critical = max_gust >= STORM_SEVERE_GUST_KMH
    elif hazard == "flood":
        critical = max_rain_day >= 70.0 or rain_7d >= 120.0
    elif hazard == "heat":
        critical = max_temp >= 40.0 or max_apparent >= 43.0
    elif hazard == "drought":
        critical = water_balance_7d <= -40.0
    else:
        critical = False

    watch = (
        (hazard == "winter" and (
            max_snow >= 2.0 or coldest_wind_chill <= -10.0 or max_gust >= 50.0
        ))
        or (hazard == "storm" and max_gust >= 50.0)
        or (hazard == "flood" and (max_rain_day >= 20.0 or rain_7d >= 50.0))
        or (hazard == "heat" and (max_temp >= 30.0 or max_apparent >= 33.0))
        or (hazard == "drought" and water_balance_7d < 0)
    )

    hours_until = None
    first_hour = _first_dangerous_hour(raw, hazard) if raw else None
    if first_hour is not None:
        delta = first_hour - datetime.now(timezone.utc)
        hours_until = max(0, round(delta.total_seconds() / 3600))
    elif first_dangerous and hazard not in ("drought",):
        target = datetime.fromisoformat(first_dangerous["date"]).replace(
            tzinfo=timezone.utc
        )
        hours_until = max(
            0, round((target - datetime.now(timezone.utc)).total_seconds() / 3600)
        )

    context = {
        "household": household,
        "dangerous": bool(first_dangerous),
        "critical": critical,
        "watch": watch,
        "forecast_unavailable": not forecast_available,
        "has_alerts": bool(alerts_payload.get("alerts")),
        "heavy_snow": max_snow >= DANGEROUS_SNOW_CM,
        "extreme_cold": coldest_wind_chill <= DANGEROUS_WIND_CHILL_C,
        "high_wind": max_gust >= DANGEROUS_GUST_KMH,
        "ice_risk": any(
            row["rain_sum"] >= 2.0 and row["temperature_2m_min"] < 0
            for row in rows
        ),
        "drought_risk": drought_risk,
        "hours_until": hours_until,
    }

    headline = _headline(hazard, context, location, {
        "snow_cm": max_snow,
        "wind_chill_c": coldest_wind_chill,
        "gust_kmh": max_gust,
        "rain_mm": max_rain_day,
        "rain_7d_mm": rain_7d,
        "max_temp_c": max_temp,
        "apparent_temp_c": max_apparent,
        "water_balance_mm": water_balance_7d,
    }, first_dangerous)

    metric_fields = {
        "winter": ("Snow", "snowfall_sum", "cm", "snowfall_cm"),
        "storm": ("Wind gusts", "wind_gusts_10m_max", "km/h", "wind_gusts_kmh"),
        "flood": ("Rainfall", "precipitation_sum", "mm", "rainfall_mm"),
        "heat": ("Apparent temperature", "apparent_temperature_max", "°C", "apparent_temperature_c"),
        "drought": ("Daily water balance", "water_balance_mm", "mm", "water_balance_mm"),
    }
    metric_label, metric_key, metric_unit, _metric_alias = metric_fields.get(
        hazard, ("Preparedness", "", "", "")
    )
    daily = []
    for i, row in enumerate(rows):
        metric_value = (
            row[metric_key] if metric_key != "water_balance_mm"
            else row["precipitation_sum"] - row["et0_fao_evapotranspiration"]
        )
        daily.append({
            "date": row["date"],
            "metric_label": metric_label,
            "metric_value": round(metric_value, 1),
            "metric_unit": metric_unit,
            "dangerous": dangerous_days[i],
            "snowfall_cm": round(row["snowfall_sum"], 1),
            "temp_min_c": round(row["temperature_2m_min"], 1),
            "temp_max_c": round(row["temperature_2m_max"], 1),
            "wind_chill_min_c": row["wind_chill_min_c"],
            "wind_gusts_kmh": round(row["wind_gusts_10m_max"], 0),
            "rainfall_mm": round(row["precipitation_sum"], 1),
            "apparent_temperature_c": round(row["apparent_temperature_max"], 1),
            "water_balance_mm": round(
                row["precipitation_sum"] - row["et0_fao_evapotranspiration"], 1
            ),
            "snowfall_risk_score": scores[i] if scores else None,
        })
    if hazard == "earthquake":
        daily = []

    alerts = alerts_payload.get("alerts", [])
    groups_context = {
        **context,
        "has_alerts": bool(alerts),
    }

    return {
        "hazard": hazard,
        "hazard_label": HAZARD_LABELS[hazard],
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
            "total_snowfall_7d_cm": round(sum(row["snowfall_sum"] for row in rows), 1),
            "worst_snow_day": ({
                "date": worst_snow["date"],
                "snowfall_cm": round(worst_snow["snowfall_sum"], 1),
            } if worst_snow else None),
            "rainfall_7d_mm": round(rain_7d, 1),
            "et0_7d_mm": round(et0_7d, 1),
            "water_balance_7d_mm": round(water_balance_7d, 1),
            "max_temperature_c": round(max_temp, 1),
            "max_apparent_temperature_c": round(max_apparent, 1),
            "max_rainfall_day_mm": round(max_rain_day, 1),
            "max_wind_gusts_kmh": round(max_gust, 0),
            "coldest_wind_chill_c": coldest_wind_chill,
            "frostbite": frostbite_band(coldest_wind_chill),
        },
        "forecast_available": forecast_available,
        "forecast_message": (
            "Earthquakes cannot be forecast; this is general preparedness guidance."
            if hazard == "earthquake"
            else forecast_error
        ),
        "daily_forecast": daily,
        "model_risk": ({
            "category": "snowfall",
            "available": scores is not None,
            "secondary_signal": True,
            "peak_score": max(scores) if scores else None,
            "note": None if scores else (
                "Snowfall model unavailable; this plan uses the live "
                "forecast and NWS alerts only."
            ),
        } if hazard == "winter" else None),
        "why_this_risk": why_this_risk(rows, scores) if hazard == "winter" else None,
        "alerts": alerts,
        "alerts_available": alerts_payload.get("available", False),
        "alerts_message": alerts_payload.get("message"),
        "groups": build_plan_groups(groups_context, hazard),
        "disclaimer": DISCLAIMER,
        "guidance_sources": GUIDANCE_SOURCES[hazard],
        "forecast_source": (
            "Open-Meteo 7-day forecast (live)" if forecast_available
            else "No forecast available"
        ),
    }


def _headline(
    hazard: str,
    context: dict[str, Any],
    location: dict[str, Any],
    metrics: dict[str, float],
    first_dangerous: dict[str, Any] | None,
) -> str:
    place = location["place_name"]
    if hazard == "earthquake":
        return (
            f"Earthquakes cannot be forecast for {place}; this is a general "
            "preparedness plan."
        )
    if context["forecast_unavailable"]:
        return (
            f"The {HAZARD_LABELS[hazard].lower()} forecast is unavailable for "
            f"{place}. Use this general checklist and check official alerts."
        )
    if hazard == "drought":
        if context["dangerous"]:
            return (
                f"Slow-moving drought indicators show a 7-day water balance "
                f"of {metrics['water_balance_mm']:.1f} mm near {place}. "
                "Follow local water guidance."
            )
        return (
            f"Drought is a slow-moving risk near {place}; no short-term "
            "water-balance trigger was reached in this forecast."
        )
    if not context["dangerous"]:
        return (
            f"No {HAZARD_LABELS[hazard].lower()} planning threshold is forecast "
            f"for {place} in the next 7 days. Keep the checklist ready."
        )
    when = first_dangerous["date"] if first_dangerous else "in the next 7 days"
    if hazard == "winter":
        what = f"Winter weather risk near {place} on {when}"
    elif hazard == "storm":
        what = f"Damaging storm winds near {place} on {when} (gusts up to {metrics['gust_kmh']:.0f} km/h)"
    elif hazard == "flood":
        what = f"Heavy rain near {place} on {when} ({metrics['rain_mm']:.1f} mm in the wettest day)"
    else:
        what = (
            f"Extreme heat near {place} on {when} "
            f"(apparent temperature up to {metrics['apparent_temp_c']:.1f} °C)"
        )
    return f"{what}. Follow official alerts and use the tailored checklist."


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
        "prediction_available": outlook.get("prediction_available", False),
        "model_info": outlook.get("model_info", {}),
        "states": briefing_states,
        "why_this_risk": why,
        "alerts_available": alerts_payload.get("available", False),
        "alerts_count": alerts_payload.get("count", 0),
        "disclaimer": DISCLAIMER,
        "sources": "Open-Meteo 7-day forecast + TerraSentinel snowfall model + NWS active alerts",
    }
