"""Geospatial API views for hierarchical US State, County, and City boundaries."""

from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.geospatial.services.boundaries import (
    ensure_states_geojson,
    get_cities_for_bbox,
    get_counties_for_state,
)


@api_view(["GET"])
def states_geojson_view(request):
    return Response(ensure_states_geojson())


@api_view(["GET"])
def counties_geojson_view(request):
    state = request.query_params.get("state")
    if not state:
        return Response({"type": "FeatureCollection", "features": []})
    return Response(get_counties_for_state(state))


@api_view(["GET"])
def cities_geojson_view(request):
    try:
        west = float(request.query_params.get("west", -125.0))
        south = float(request.query_params.get("south", 24.0))
        east = float(request.query_params.get("east", -66.0))
        north = float(request.query_params.get("north", 50.0))
    except ValueError:
        return Response({"error": "Invalid bounding box coordinates."}, status=400)

    state = request.query_params.get("state")
    return Response(get_cities_for_bbox(west, south, east, north, state_identifier=state))
