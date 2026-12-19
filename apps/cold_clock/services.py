"""Cold Clock service: lumped Newton's law of cooling simulation for indoor temp.

Given a 72-hour Open-Meteo hourly forecast (temperature_2m, wind_speed_10m),
simulates indoor temperature hour-by-hour if power/heating is lost:

    T_in(t+1) = T_out(t) + (T_in(t) - T_out(t)) * exp(-1 / tau_eff) + body_heat

This is a simplified lumped-capacitance estimate with assumed insulation
constants, not a physical measurement of a specific building.
"""

from __future__ import annotations

import math
from typing import Any

import requests
from django.core.cache import cache

from apps.storm_plan.services import (
    OPEN_METEO_FORECAST_URL,
    ForecastUnavailable,
    resolve_location,
)

# All tunable physics constants in one place for easy inspection and demoing.
COOLING_CONSTANTS: dict[str, Any] = {
    "tau_hours": {
        "poor": 6.0,
        "average": 12.0,
        "good": 24.0,
    },
    "wind_threshold_kmh": 20.0,
    "wind_tau_penalty_per_10kmh": 0.06,
    "min_wind_multiplier": 0.5,
    "person_heat_gain_c_per_hour": 0.15,
    "max_people": 20,
    "forecast_hours": 72,
    "default_indoor_temp_c": 20.0,
}

# Temperature thresholds (Celsius) and plain-language meanings.
THRESHOLDS: dict[str, dict[str, Any]] = {
    "getting_cold": {
        "temp_c": 16.0,
        "label": "getting cold",
    },
    "dangerous": {
        "temp_c": 12.0,
        "label": "dangerous for elderly, babies and people with health conditions",
    },
    "hypothermia": {
        "temp_c": 5.0,
        "label": "hypothermia risk",
    },
}

# Client-side interactive action modifiers (returned to JS so both stay in sync).
ACTION_CONSTANTS: dict[str, float] = {
    "close_doors_tau_mult": 1.35,
    "blankets_tau_mult": 1.25,
    "safe_heat_c_per_hr": 0.80,
}

MODEL_NOTE = (
    "Simplified estimate based on a lumped cooling model with assumed "
    "insulation constants, not a direct measurement of your home."
)

SAFETY_GUIDANCE = (
    "Official guidance comes from the National Weather Service (NWS) and your "
    "local emergency services. In an emergency, call 911. Never use a gas "
    "stove, oven, charcoal grill, or portable generator indoors — they produce "
    "deadly carbon monoxide."
)


def effective_tau(base_tau: float, wind_kmh: float) -> float:
    """Shorten the thermal time constant when wind exceeds the threshold."""
    excess = max(0.0, float(wind_kmh) - COOLING_CONSTANTS["wind_threshold_kmh"])
    penalty = (excess / 10.0) * COOLING_CONSTANTS["wind_tau_penalty_per_10kmh"]
    mult = max(COOLING_CONSTANTS["min_wind_multiplier"], 1.0 - penalty)
    return max(1.0, base_tau * mult)


def simulate_cooling(
    hourly_out_c: list[float],
    hourly_wind_kmh: list[float],
    initial_indoor_c: float,
    insulation: str = "average",
    people: int = 1,
    tau_multiplier: float = 1.0,
    extra_heat_c_per_hour: float = 0.0,
) -> list[dict[str, Any]]:
    """Simulate indoor temperature hour-by-hour using Newton's law of cooling.

    Returns one entry per hour with ``hour``, ``temp_out_c``, ``wind_kmh``,
    ``tau_effective_hours``, and ``temp_in_c``.
    """
    tau_map = COOLING_CONSTANTS["tau_hours"]
    base_tau = tau_map.get(insulation, tau_map["average"]) * max(0.1, float(tau_multiplier))
    clamped_people = max(0, min(int(people), COOLING_CONSTANTS["max_people"]))
    body_heat = clamped_people * COOLING_CONSTANTS["person_heat_gain_c_per_hour"]
    total_gain = body_heat + float(extra_heat_c_per_hour)

    t_in = float(initial_indoor_c)
    results: list[dict[str, Any]] = []

    for idx, t_out in enumerate(hourly_out_c):
        wind = float(hourly_wind_kmh[idx]) if idx < len(hourly_wind_kmh) else 0.0
        tau_eff = effective_tau(base_tau, wind)
        # Newton's law of cooling over dt = 1 hour, plus small internal heat gain.
        decay = math.exp(-1.0 / tau_eff)
        t_in = float(t_out) + (t_in - float(t_out)) * decay + total_gain
        results.append({
            "hour": idx + 1,
            "temp_out_c": round(float(t_out), 2),
            "wind_kmh": round(wind, 1),
            "tau_effective_hours": round(tau_eff, 2),
            "temp_in_c": round(t_in, 2),
        })

    return results


def find_threshold_crossings(
    curve: list[dict[str, Any]],
    initial_indoor_c: float,
) -> dict[str, dict[str, Any]]:
    """Compute hours until indoor temperature drops to each safety threshold."""
    out: dict[str, dict[str, Any]] = {}
    for key, meta in THRESHOLDS.items():
        target = meta["temp_c"]
        hours_until: float | None = None
        if initial_indoor_c <= target:
            hours_until = 0.0
        else:
            prev_t = float(initial_indoor_c)
            prev_h = 0.0
            for pt in curve:
                cur_t = float(pt["temp_in_c"])
                cur_h = float(pt["hour"])
                if cur_t <= target:
                    # Linear interpolation within the crossing hour for a smooth readout.
                    denom = prev_t - cur_t
                    frac = (prev_t - target) / denom if denom > 1e-6 else 0.0
                    hours_until = round(prev_h + max(0.0, min(1.0, frac)), 1)
                    break
                prev_t = cur_t
                prev_h = cur_h
        out[key] = {
            "temp_c": target,
            "label": meta["label"],
            "hours_until": hours_until,
        }
    return out


def fetch_hourly_forecast(lat: float, lon: float) -> dict[str, Any]:
    """Fetch 72-hour hourly temperature & wind forecast from Open-Meteo (cached 30m)."""
    cache_key = f"cold_clock_hourly_{round(lat, 3)}_{round(lon, 3)}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,wind_speed_10m",
        "timezone": "auto",
        "forecast_days": 3,
    }
    try:
        resp = requests.get(OPEN_METEO_FORECAST_URL, params=params, timeout=20)
        resp.raise_for_status()
        raw = resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise ForecastUnavailable(
            "The live hourly forecast service (Open-Meteo) could not be reached. "
            "Please try again in a few minutes."
        ) from exc

    cache.set(cache_key, raw, timeout=1800)
    return raw


def run_cold_clock(
    state: str = "MN",
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    indoor_temp_c: float | None = None,
    insulation: str = "average",
    people: int = 1,
) -> dict[str, Any]:
    """Run the full Cold Clock simulation for a US location."""
    if insulation not in COOLING_CONSTANTS["tau_hours"]:
        raise ValueError(f"Unknown insulation level: {insulation}")

    start_temp = (
        float(indoor_temp_c)
        if indoor_temp_c is not None
        else COOLING_CONSTANTS["default_indoor_temp_c"]
    )
    location = resolve_location(state, city, lat, lon)
    raw = fetch_hourly_forecast(location["lat"], location["lon"])
    hourly_raw = raw.get("hourly", {})
    times = (hourly_raw.get("time") or [])[: COOLING_CONSTANTS["forecast_hours"]]
    temps = [
        float(v) if v is not None else 0.0
        for v in (hourly_raw.get("temperature_2m") or [])[: len(times)]
    ]
    winds = [
        float(v) if v is not None else 0.0
        for v in (hourly_raw.get("wind_speed_10m") or [])[: len(times)]
    ]

    curve = simulate_cooling(
        hourly_out_c=temps,
        hourly_wind_kmh=winds,
        initial_indoor_c=start_temp,
        insulation=insulation,
        people=people,
    )
    for idx, pt in enumerate(curve):
        pt["time"] = times[idx] if idx < len(times) else f"+{pt['hour']}h"

    thresholds = find_threshold_crossings(curve, start_temp)
    hours_until_unsafe = thresholds["dangerous"]["hours_until"]

    st = location["state"]
    return {
        "place": {
            "state_abbr": st["abbr"],
            "state_name": st["name"],
            "place_name": location["place_name"],
            "lat": location["lat"],
            "lon": location["lon"],
            "location_source": location["location_source"],
        },
        "inputs": {
            "indoor_temp_c": round(start_temp, 1),
            "insulation": insulation,
            "people": max(0, min(int(people), COOLING_CONSTANTS["max_people"])),
            "tau_base_hours": COOLING_CONSTANTS["tau_hours"][insulation],
        },
        "hours_until_unsafe": hours_until_unsafe,
        "thresholds": thresholds,
        "hourly": curve,
        "constants": {
            "tau_hours": COOLING_CONSTANTS["tau_hours"],
            "wind_threshold_kmh": COOLING_CONSTANTS["wind_threshold_kmh"],
            "wind_tau_penalty_per_10kmh": COOLING_CONSTANTS["wind_tau_penalty_per_10kmh"],
            "min_wind_multiplier": COOLING_CONSTANTS["min_wind_multiplier"],
            "person_heat_gain_c_per_hour": COOLING_CONSTANTS["person_heat_gain_c_per_hour"],
        },
        "action_constants": ACTION_CONSTANTS,
        "model_note": MODEL_NOTE,
        "safety_guidance": SAFETY_GUIDANCE,
        "forecast_source": "Open-Meteo 72-hour hourly forecast (live)",
    }
