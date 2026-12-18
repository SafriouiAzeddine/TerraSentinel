from django.urls import path

from apps.dashboard.views import (
    dashboard_home,
    offline_page,
    service_worker,
    web_manifest,
)

urlpatterns = [
    path("", dashboard_home, name="dashboard-home"),
    path("sw.js", service_worker, name="service-worker"),
    path("manifest.webmanifest", web_manifest, name="web-manifest"),
    path("offline/", offline_page, name="offline"),
]
