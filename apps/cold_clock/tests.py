"""Unit and API tests for Cold Clock (no network calls)."""

from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from apps.cold_clock.services import (
    COOLING_CONSTANTS,
    effective_tau,
    find_threshold_crossings,
    simulate_cooling,
)


class CoolingPhysicsTests(TestCase):
    def test_converges_toward_outdoor_temperature(self):
        # With 0 people and constant -10C outside, indoor temp must approach -10C.
        curve = simulate_cooling(
            hourly_out_c=[-10.0] * 120,
            hourly_wind_kmh=[0.0] * 120,
            initial_indoor_c=20.0,
            insulation="poor",
            people=0,
        )
        self.assertLess(curve[-1]["temp_in_c"], -9.5)
        self.assertGreaterEqual(curve[-1]["temp_in_c"], -10.0)

    def test_is_monotonically_decreasing_when_colder_outside(self):
        curve = simulate_cooling(
            hourly_out_c=[-5.0] * 48,
            hourly_wind_kmh=[10.0] * 48,
            initial_indoor_c=20.0,
            insulation="average",
            people=0,
        )
        temps = [pt["temp_in_c"] for pt in curve]
        for prev, cur in zip(temps, temps[1:]):
            self.assertLess(cur, prev)

    def test_handles_tau_changes_for_insulation_and_wind(self):
        poor = simulate_cooling([-10.0] * 12, [0.0] * 12, 20.0, insulation="poor", people=0)
        average = simulate_cooling([-10.0] * 12, [0.0] * 12, 20.0, insulation="average", people=0)
        good = simulate_cooling([-10.0] * 12, [0.0] * 12, 20.0, insulation="good", people=0)
        # Better insulation retains more heat after 12 hours.
        self.assertLess(poor[-1]["temp_in_c"], average[-1]["temp_in_c"])
        self.assertLess(average[-1]["temp_in_c"], good[-1]["temp_in_c"])

        # High wind shortens effective tau.
        calm_tau = effective_tau(12.0, 5.0)
        windy_tau = effective_tau(12.0, 60.0)
        self.assertEqual(calm_tau, 12.0)
        self.assertLess(windy_tau, calm_tau)

    def test_body_heat_slows_cooling(self):
        alone = simulate_cooling([-10.0] * 24, [0.0] * 24, 20.0, insulation="average", people=0)
        family = simulate_cooling([-10.0] * 24, [0.0] * 24, 20.0, insulation="average", people=4)
        self.assertGreater(family[-1]["temp_in_c"], alone[-1]["temp_in_c"])

    def test_threshold_crossings(self):
        curve = simulate_cooling([-15.0] * 72, [0.0] * 72, 20.0, insulation="poor", people=0)
        crossings = find_threshold_crossings(curve, 20.0)
        h16 = crossings["getting_cold"]["hours_until"]
        h12 = crossings["dangerous"]["hours_until"]
        h5 = crossings["hypothermia"]["hours_until"]
        self.assertIsNotNone(h16)
        self.assertIsNotNone(h12)
        self.assertIsNotNone(h5)
        self.assertLess(h16, h12)
        self.assertLess(h12, h5)


class ColdClockApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    @patch("apps.cold_clock.services.fetch_hourly_forecast")
    def test_cold_clock_endpoint_returns_curve_and_thresholds(self, mock_fetch):
        mock_fetch.return_value = {
            "hourly": {
                "time": [f"2026-12-20T{h % 24:02d}:00" for h in range(72)],
                "temperature_2m": [-12.0] * 72,
                "wind_speed_10m": [25.0] * 72,
            }
        }
        resp = self.client.get("/api/cold-clock/", {
            "state": "MN",
            "indoor_temp": "68",
            "unit": "F",
            "insulation": "average",
            "people": "2",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["place"]["state_abbr"], "MN")
        self.assertAlmostEqual(data["inputs"]["indoor_temp_c"], 20.0, places=1)
        self.assertEqual(len(data["hourly"]), COOLING_CONSTANTS["forecast_hours"])
        self.assertIn("hours_until_unsafe", data)
        self.assertIsNotNone(data["hours_until_unsafe"])
        self.assertIn("never use a gas stove", data["safety_guidance"].lower())

    def test_cold_clock_requires_state_or_coords(self):
        resp = self.client.get("/api/cold-clock/")
        self.assertEqual(resp.status_code, 400)
