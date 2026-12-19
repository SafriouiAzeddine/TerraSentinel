from django.urls import path

from apps.ml_engine.views import (
    ghost_storms_view,
    model_status_view,
    seven_day_predictions_view,
)

urlpatterns = [
    path("seven-day/", seven_day_predictions_view, name="ml-seven-day"),
    path("models/", model_status_view, name="ml-models-status"),
    path("ghost-storms/", ghost_storms_view, name="ml-ghost-storms"),
]
