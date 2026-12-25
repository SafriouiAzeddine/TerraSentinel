from django.urls import path

from apps.community_alerts.views import (
    community_report_confirm_view,
    community_report_detail_view,
    community_report_flag_view,
    community_report_resolve_view,
    community_reports_collection_view,
    community_reports_map_view,
    community_reports_mine_view,
    leaderboard_api_view,
    public_user_reputation_view,
    reputation_history_view,
    reputation_me_view,
    reputation_preferences_view,
)

urlpatterns = [
    path("", community_reports_collection_view, name="community-reports-list"),
    path("map/", community_reports_map_view, name="community-reports-map"),
    path("mine/", community_reports_mine_view, name="community-reports-mine"),
    path("leaderboard/", leaderboard_api_view, name="community-leaderboard-api"),
    path("reputation/me/", reputation_me_view, name="reputation-me"),
    path("reputation/me/preferences/", reputation_preferences_view, name="reputation-preferences"),
    path("reputation/history/", reputation_history_view, name="reputation-history"),
    path("users/<str:username>/reputation/", public_user_reputation_view, name="public-user-reputation"),
    path("<int:report_id>/", community_report_detail_view, name="community-report-detail"),
    path("<int:report_id>/confirm/", community_report_confirm_view, name="community-report-confirm"),
    path("<int:report_id>/resolve/", community_report_resolve_view, name="community-report-resolve"),
    path("<int:report_id>/flag/", community_report_flag_view, name="community-report-flag"),
]
