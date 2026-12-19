from django.urls import path

from apps.community_alerts.views import (
    community_report_confirm_view,
    community_report_detail_view,
    community_report_flag_view,
    community_report_resolve_view,
    community_reports_collection_view,
    community_reports_map_view,
    community_reports_mine_view,
)

urlpatterns = [
    path("", community_reports_collection_view, name="community-reports-list"),
    path("map/", community_reports_map_view, name="community-reports-map"),
    path("mine/", community_reports_mine_view, name="community-reports-mine"),
    path("<int:report_id>/", community_report_detail_view, name="community-report-detail"),
    path("<int:report_id>/confirm/", community_report_confirm_view, name="community-report-confirm"),
    path("<int:report_id>/resolve/", community_report_resolve_view, name="community-report-resolve"),
    path("<int:report_id>/flag/", community_report_flag_view, name="community-report-flag"),
]
