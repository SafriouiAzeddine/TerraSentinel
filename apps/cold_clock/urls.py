from django.urls import path

from apps.cold_clock.views import cold_clock_view

urlpatterns = [
    path("", cold_clock_view, name="cold-clock"),
]
