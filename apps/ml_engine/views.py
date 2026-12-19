"""API views for 7-day environmental risk predictions and engine status."""

from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.data_engineering.dataset_metadata.categories import CATEGORIES
from apps.ml_engine.prediction.seven_day_predictor import generate_seven_day_predictions
from apps.ml_engine.services.registry import list_all_model_statuses


@api_view(["GET"])
def seven_day_predictions_view(request):
    category = request.query_params.get("category", "snowfall")
    if category not in CATEGORIES:
        return Response({"error": "Invalid category."}, status=400)
    state = request.query_params.get("state")
    if state and state.lower() in ("all", "none", "null", ""):
        state = None

    try:
        payload = generate_seven_day_predictions(category, state_abbr=state)
        return Response(payload)
    except Exception as exc:
        return Response(
            {
                "category": category,
                "prediction_available": False,
                "error": f"Unable to fetch 7-day forecast: {exc}",
                "daily_outlook": [],
                "state_outlook": [],
            },
            status=503,
        )


@api_view(["GET"])
def model_status_view(request):
    return Response({"models": list_all_model_statuses()})
