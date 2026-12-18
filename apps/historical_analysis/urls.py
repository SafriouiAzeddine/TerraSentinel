from django.urls import path

from apps.historical_analysis.views import data_quality_reports_view

urlpatterns = [
    path("quality-reports/", data_quality_reports_view, name="historical-quality-reports"),
]
