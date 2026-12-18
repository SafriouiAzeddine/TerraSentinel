from django.urls import path

from apps.climate_events.views import (
    dashboard_data_view,
    filter_options_view,
    geography_summary_view,
)

urlpatterns = [
    path("filters/", filter_options_view, name="climate-filters"),
    path("dashboard/", dashboard_data_view, name="climate-dashboard"),
    path("geography-summary/", geography_summary_view, name="climate-geography-summary"),
]
