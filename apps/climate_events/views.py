"""API views for global filtering, dashboard analytics, and geographical summaries."""

from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.climate_events.services.query_service import (
    get_dataset_filter_options,
    get_filtered_dashboard_data,
    get_geography_summary,
)
from apps.data_engineering.dataset_metadata.categories import CATEGORIES


def _parse_int(val: str | None) -> int | None:
    if not val or val.lower() in ("all", "none", "null", ""):
        return None
    try:
        return int(val)
    except ValueError:
        return None


@api_view(["GET"])
def filter_options_view(request):
    category = request.query_params.get("category", "snowfall")
    if category not in CATEGORIES:
        return Response({"error": "Invalid category."}, status=400)
    try:
        return Response(get_dataset_filter_options(category))
    except Exception:
        return Response({
            "category": category, "has_dataset": False, "data_source": "none",
            "min_date": None, "max_date": None, "available_years": [],
            "months_by_year": {}, "states": [],
        })


@api_view(["GET"])
def dashboard_data_view(request):
    category = request.query_params.get("category", "snowfall")
    if category not in CATEGORIES:
        return Response({"error": "Invalid category."}, status=400)
    year = _parse_int(request.query_params.get("year"))
    month = _parse_int(request.query_params.get("month"))
    state = request.query_params.get("state")
    if state and state.lower() in ("all", "none", "null", ""):
        state = None

    try:
        return Response(get_filtered_dashboard_data(category, year=year, month=month, state=state))
    except Exception:
        return Response({
            "category": category, "has_data": False, "data_source": "none",
            "empty_message": "Historical data is unavailable right now. Live winter features still work.",
            "kpis": {}, "map_states": [], "monthly_trend": [],
            "yearly_trend": [], "recent_events": [],
        })


@api_view(["GET"])
def geography_summary_view(request):
    state = request.query_params.get("state")
    if not state:
        return Response({"error": "Query parameter 'state' is required."}, status=400)
    city = request.query_params.get("city") or None
    year = _parse_int(request.query_params.get("year"))
    month = _parse_int(request.query_params.get("month"))
    try:
        return Response(get_geography_summary(state=state, city=city, year=year, month=month))
    except Exception:
        return Response({
            "state_abbr": state, "total_records": 0, "total_high_risk_events": 0,
            "categories": {}, "highest_risk_areas": [], "latest_observations": [],
        })
