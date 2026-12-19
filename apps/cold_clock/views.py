"""API views for Cold Clock."""

from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.cold_clock.services import COOLING_CONSTANTS, run_cold_clock
from apps.storm_plan.services import ForecastUnavailable


def _parse_float(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _parse_int(value, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


@api_view(["GET", "POST"])
def cold_clock_view(request):
    """GET/POST /api/cold-clock/ — 72-hour indoor cooling simulation."""
    params = request.data if request.method == "POST" else request.query_params
    lat = _parse_float(params.get("lat"))
    lon = _parse_float(params.get("lon"))
    state = params.get("state") or ("MN" if (lat is not None and lon is not None) else None)
    if not state:
        return Response(
            {"error": "Parameter 'state' is required (e.g. state=MN) unless lat/lon are given."},
            status=400,
        )

    unit = str(params.get("unit") or "C").strip().upper()
    raw_temp = _parse_float(params.get("indoor_temp"))
    if raw_temp is None:
        indoor_temp_c = COOLING_CONSTANTS["default_indoor_temp_c"]
    elif unit == "F":
        indoor_temp_c = (raw_temp - 32.0) * 5.0 / 9.0
    else:
        indoor_temp_c = raw_temp

    insulation = str(params.get("insulation") or "average").strip().lower()
    people = _parse_int(params.get("people"), 1)

    try:
        result = run_cold_clock(
            state=state,
            city=(params.get("city") or None),
            lat=lat,
            lon=lon,
            indoor_temp_c=indoor_temp_c,
            insulation=insulation,
            people=people,
        )
    except ValueError as exc:
        return Response({"error": str(exc)}, status=400)
    except ForecastUnavailable as exc:
        return Response({"error": str(exc), "forecast_available": False}, status=503)

    return Response(result)
