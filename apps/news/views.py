"""API views for environmental news and official weather alerts."""

from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.data_engineering.dataset_metadata.categories import CATEGORIES
from apps.news.services import get_environmental_news, get_winter_alerts


@api_view(["GET"])
def environmental_news_view(request):
    category = request.query_params.get("category", "snowfall")
    if category not in CATEGORIES:
        return Response({"error": "Invalid category."}, status=400)
    state = request.query_params.get("state")
    if state and state.lower() in ("all", "none", "null", ""):
        state = None
    return Response(get_environmental_news(category, state=state))


@api_view(["GET"])
def winter_alerts_view(request):
    """GET /api/alerts/winter/?state=MN — live NWS winter alerts only."""
    state = request.query_params.get("state")
    if state and state.lower() in ("all", "none", "null", ""):
        state = None
    return Response(get_winter_alerts(state=state))
