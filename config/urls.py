"""URL configuration for ClimaGuard USA."""

from django.contrib import admin
from django.urls import include, path

from apps.news.views import winter_alerts_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.dashboard.urls")),
    path("api/geospatial/", include("apps.geospatial.urls")),
    path("api/climate/", include("apps.climate_events.urls")),
    path("api/news/", include("apps.news.urls")),
    path("api/alerts/winter/", winter_alerts_view, name="winter-alerts"),
    path("api/plan/", include("apps.storm_plan.urls")),
    path("api/cold-clock/", include("apps.cold_clock.urls")),
    path("api/predictions/", include("apps.ml_engine.urls")),
    path("api/historical/", include("apps.historical_analysis.urls")),
]
