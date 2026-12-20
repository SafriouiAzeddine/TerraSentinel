"""API views for My Next Plan and the first-responder briefing."""

from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.storm_plan.rules import HAZARD_LABELS, HOUSEHOLD_FLAGS
from apps.storm_plan.services import (
    ForecastUnavailable,
    build_responder_briefing,
    build_storm_plan,
)


def _parse_float(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _household_from(params) -> dict[str, bool]:
    """Accept household flags as {elderly: true, ...}, a flags list, or
    comma-separated query values like flags=elderly,pets."""
    household = {flag: False for flag in HOUSEHOLD_FLAGS}
    raw = params.get("household")
    if isinstance(raw, dict):
        for flag in HOUSEHOLD_FLAGS:
            household[flag] = bool(raw.get(flag))
    flags = params.get("flags")
    if isinstance(flags, str):
        flags = [f.strip() for f in flags.split(",") if f.strip()]
    if isinstance(flags, (list, tuple)):
        for flag in flags:
            if flag in household:
                household[flag] = True
    for flag in HOUSEHOLD_FLAGS:
        value = params.get(flag)
        if value is not None:
            household[flag] = str(value).lower() in ("1", "true", "yes", "on")
    return household


@api_view(["GET", "POST"])
def storm_plan_view(request):
    """GET/POST /api/plan/ — personalized hazard plan.

    Parameters: state (required), hazard, city, lat, lon, and household
    flags (elderly, young_children, pets, medical_electric, no_car,
    electric_heating, lives_alone, rural).
    """
    params = request.data if request.method == "POST" else request.query_params
    state = params.get("state")
    if not state:
        return Response({"error": "Parameter 'state' is required (e.g. state=MN)."},
                        status=400)
    hazard = params.get("hazard", "winter")
    if hazard not in HAZARD_LABELS:
        return Response(
            {"error": "Unknown hazard. Choose one of: " + ", ".join(HAZARD_LABELS)},
            status=400,
        )
    try:
        plan = build_storm_plan(
            state=state,
            hazard=hazard,
            city=(params.get("city") or None),
            lat=_parse_float(params.get("lat")),
            lon=_parse_float(params.get("lon")),
            household=_household_from(params),
        )
    except ValueError as exc:
        return Response({"error": str(exc)}, status=400)
    except ForecastUnavailable as exc:
        return Response({"error": str(exc), "forecast_available": False}, status=503)
    return Response(plan)


@api_view(["GET"])
def responder_briefing_view(request):
    """GET /api/plan/responder-briefing/ — top-risk states, next 7 days."""
    try:
        return Response(build_responder_briefing())
    except Exception as exc:
        return Response(
            {"error": f"Responder briefing unavailable right now: {exc}",
             "states": []},
            status=503,
        )
