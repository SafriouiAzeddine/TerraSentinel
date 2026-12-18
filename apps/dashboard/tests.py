"""Lightweight integration tests for ClimaGuard USA views and APIs (without executing ML training)."""

from django.test import Client, TestCase


class ClimaGuardPlatformTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_dashboard_page_renders(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "ClimaGuard USA")
        self.assertContains(resp, "Next 7 Days — Environmental Risk Outlook")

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
