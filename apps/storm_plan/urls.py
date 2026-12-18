from django.urls import path

from apps.storm_plan.views import responder_briefing_view, storm_plan_view

urlpatterns = [
    path("", storm_plan_view, name="storm-plan"),
    path("responder-briefing/", responder_briefing_view, name="responder-briefing"),
]
