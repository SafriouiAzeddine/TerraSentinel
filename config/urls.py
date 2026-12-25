"""URL configuration for ClimaGuard USA."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.conf.urls.static import static

from apps.community_alerts.auth_views import (
    delete_my_report_view,
    leaderboard_view,
    login_view,
    logout_view,
    my_profile_view,
    my_reports_view,
    public_profile_view,
    register_view,
    reputation_levels_view,
    toggle_leaderboard_visibility_view,
)
from apps.news.views import winter_alerts_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", login_view, name="login"),
    path("register/", register_view, name="register"),
    path("logout/", logout_view, name="logout"),
    path("profile/", my_profile_view, name="my-profile"),
    path("profile/leaderboard-visibility/", toggle_leaderboard_visibility_view, name="toggle-leaderboard-visibility"),
    path("users/<str:username>/", public_profile_view, name="public-profile"),
    path("leaderboard/", leaderboard_view, name="leaderboard"),
    path("levels/", reputation_levels_view, name="reputation-levels"),
    path("my-reports/", my_reports_view, name="my-reports"),
    path("my-reports/<int:report_id>/delete/", delete_my_report_view, name="delete-my-report"),
    path("", include("apps.dashboard.urls")),
    path("api/geospatial/", include("apps.geospatial.urls")),
    path("api/climate/", include("apps.climate_events.urls")),
    path("api/news/", include("apps.news.urls")),
    path("api/alerts/winter/", winter_alerts_view, name="winter-alerts"),
    path("api/plan/", include("apps.storm_plan.urls")),
    path("api/community-reports/", include("apps.community_alerts.urls")),
    path("api/predictions/", include("apps.ml_engine.urls")),
    path("api/historical/", include("apps.historical_analysis.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
