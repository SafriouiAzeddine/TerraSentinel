from django.urls import path

from apps.geospatial.views import cities_geojson_view, counties_geojson_view, states_geojson_view

urlpatterns = [
    path("states/", states_geojson_view, name="geo-states"),
    path("counties/", counties_geojson_view, name="geo-counties"),
    path("cities/", cities_geojson_view, name="geo-cities"),
]
