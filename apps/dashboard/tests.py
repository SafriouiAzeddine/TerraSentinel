"""Lightweight integration tests for ClimaGuard USA views and APIs (without executing ML training)."""

import re
from django.test import Client, TestCase


class ClimaGuardPlatformTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_dashboard_page_renders(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "TerraSentinel")
        self.assertNotContains(resp, "ClimaGuard USA")
        self.assertContains(resp, "Next 7 Days")

    def test_plan_form_only_exposes_supported_hazards(self):
        response = self.client.get("/")
        html = response.content.decode("utf-8")
        hazard_fieldset = re.search(
            r'<fieldset class="cg-hazard-fieldset">(.*?)</fieldset>', html, re.S
        ).group(1)
        hazards = re.findall(
            r'<input type="radio" name="hazard" value="([^"]+)" required>',
            hazard_fieldset,
        )
        self.assertEqual(hazards, ["winter", "storm", "flood", "earthquake"])
        self.assertLess(html.index("cg-plan-form-card"), html.index("cg-plan-result-card"))

    def test_every_sidebar_view_has_matching_container_and_title(self):
        resp = self.client.get("/")
        html = resp.content.decode("utf-8")
        nav_views = re.findall(r'data-view="([a-z0-9-]+)"', html)
        self.assertNotIn("cold-clock", nav_views)
        self.assertNotIn("ghost-storm", nav_views)
        self.assertNotIn("categories", nav_views)
        self.assertNotIn("risk", nav_views)
        self.assertNotIn("reports", nav_views)
        for view_id in nav_views:
            self.assertIn(f'id="view-{view_id}"', html)

    def test_removed_endpoints_return_404(self):
        self.assertEqual(self.client.get("/api/cold-clock/").status_code, 404)
        self.assertEqual(self.client.get("/api/predictions/ghost-storms/").status_code, 404)

    def test_filter_options_endpoint(self):
        resp = self.client.get("/api/climate/filters/?category=drought")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["category"], "drought")

    def test_invalid_category_rejected(self):
        resp = self.client.get("/api/climate/dashboard/?category=invalid_cat")
        self.assertEqual(resp.status_code, 400)

    def test_ml_registry_status_endpoint(self):
        resp = self.client.get("/api/predictions/models/")
        self.assertEqual(resp.status_code, 200)
        models = resp.json()["models"]
        self.assertEqual(len(models), 6)

    def test_quality_reports_endpoint(self):
        resp = self.client.get("/api/historical/quality-reports/")
        self.assertEqual(resp.status_code, 200)
        reports = resp.json()["reports"]
        self.assertEqual(len(reports), 6)
