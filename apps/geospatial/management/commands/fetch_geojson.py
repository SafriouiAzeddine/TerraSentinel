"""Management command to pre-download US State and County GeoJSON boundary files."""

from django.core.management.base import BaseCommand

from apps.geospatial.services.boundaries import ensure_counties_geojson, ensure_states_geojson


class Command(BaseCommand):
    help = "Download and cache US State and County GeoJSON administrative boundaries."

    def handle(self, *args, **options):
        self.stdout.write("Fetching US State GeoJSON boundaries...")
        states = ensure_states_geojson()
        self.stdout.write(self.style.SUCCESS(f"States loaded: {len(states.get('features', []))} polygons"))

        self.stdout.write("Fetching US County GeoJSON boundaries...")
        counties = ensure_counties_geojson()
        self.stdout.write(self.style.SUCCESS(f"Counties loaded: {len(counties.get('features', []))} polygons"))
