"""Tests for My Next Plan rules, wind chill, alerts and the
missing-data behaviour the deployed site depends on. No network is used:
Open-Meteo and NWS responses are mocked."""

import copy
import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase

from apps.storm_plan.rules import (
    HAZARD_LABELS,
    build_plan_groups,
    frostbite_band,
    wind_chill_c,
)
from apps.storm_plan.services import (
    ForecastUnavailable,
    _is_dangerous_day,
    build_storm_plan,
)


class WindChillTests(SimpleTestCase):
    def test_nws_chart_value(self):
        # NWS chart: 0 F with 15 mph wind feels like about -19 F.
        # In metric: -17.8 C, 24.1 km/h -> about -28.3 C.
        self.assertAlmostEqual(wind_chill_c(-17.8, 24.1), -28.3, delta=0.6)

    def test_warm_or_calm_returns_air_temperature(self):
        self.assertEqual(wind_chill_c(15.0, 40.0), 15.0)   # above 50 F
        self.assertEqual(wind_chill_c(-5.0, 2.0), -5.0)    # wind too light

    def test_colder_and_windier_is_colder(self):
        self.assertLess(wind_chill_c(-20, 50), wind_chill_c(-20, 10))
        self.assertLess(wind_chill_c(-20, 10), -20)

    def test_frostbite_bands(self):
        self.assertIn("30 minutes", frostbite_band(-30))
        self.assertIn("10 minutes", frostbite_band(-42))
        self.assertIn("5 minutes", frostbite_band(-50))
        self.assertIn("low frostbite risk", frostbite_band(0))


def _context(**overrides):
    ctx = {
        "household": {},
        "dangerous": True,
        "heavy_snow": True,
        "extreme_cold": True,
        "high_wind": False,
        "ice_risk": False,
        "hours_until": 38,
        "has_alerts": False,
    }
    ctx.update(overrides)
    return ctx


def _all_items(groups):
    return [
        item["action"] if isinstance(item, dict) else item
        for group in groups for item in group["items"]
    ]


class PlanRulesTests(SimpleTestCase):
    def test_four_phases_in_order(self):
        groups = build_plan_groups(_context())
        self.assertEqual(
            [g["key"] for g in groups],
            ["next_24h", "before", "during", "after"],
        )
        self.assertTrue(all(g["items"] for g in groups))

    def test_household_checkboxes_change_advice(self):
        plain = " ".join(_all_items(build_plan_groups(_context())))
        self.assertNotIn("medical-device", plain)
        self.assertNotIn("Bring pets inside", plain)

        flagged = " ".join(_all_items(build_plan_groups(_context(household={
            "medical_electric": True, "pets": True, "elderly": True,
            "no_car": True, "electric_heating": True, "lives_alone": True,
            "young_children": True, "rural": True,
        }))))
        for phrase in [
            "medical-device batteries",
            "Bring pets inside",
            "older household member",
            "Arrange rides",
            "electricity fails",
            "morning and evening check-in",
            "child-care supplies",
            "extra fuel",
        ]:
            self.assertIn(phrase, flagged)

    def test_calm_forecast_gives_preparedness_not_alarm(self):
        groups = build_plan_groups(_context(
            dangerous=False, heavy_snow=False, extreme_cold=False))
        text = " ".join(_all_items(groups))
        self.assertIn("winter kit while weather is calm", text)
        self.assertNotIn("Store extra fuel", text)

    def test_active_alert_is_first_advice(self):
        groups = build_plan_groups(_context(has_alerts=True))
        self.assertIn("NWS alert", groups[0]["items"][0]["action"])

    def test_all_hazards_have_ordered_phases_and_structured_items(self):
        expected = {
            "winter": ["next_24h", "before", "during", "after"],
            "storm": ["next_24h", "before", "during", "after"],
            "flood": ["next_24h", "before", "during", "after"],
            "heat": ["next_24h", "before", "during", "after"],
            "drought": ["next_24h", "before", "during", "after"],
            "earthquake": ["before", "during", "after"],
        }
        for hazard, phase_keys in expected.items():
            groups = build_plan_groups(_context(), hazard)
            self.assertEqual([group["key"] for group in groups], phase_keys)
            self.assertTrue(all(group["items"] for group in groups), hazard)
            self.assertTrue(all(
                {"id", "action", "why", "priority"} <= item.keys()
                for item in _all_structured_items(groups)
            ))

    def test_hazard_household_flags_change_relevant_advice(self):
        examples = {
            "storm": ("medical_electric", "medical equipment"),
            "flood": ("rural", "low roads"),
            "heat": ("elderly", "older adults"),
            "drought": ("pets", "pets"),
            "earthquake": ("medical_electric", "medical equipment"),
        }
        for hazard, (flag, phrase) in examples.items():
            plain = " ".join(_all_items(build_plan_groups(_context(), hazard)))
            flagged = " ".join(_all_items(build_plan_groups(
                _context(household={flag: True}), hazard
            )))
            self.assertNotIn(phrase.lower(), plain.lower())
            self.assertIn(phrase.lower(), flagged.lower())

    def test_earthquake_includes_drop_cover_hold_on(self):
        text = " ".join(_all_items(build_plan_groups(_context(), "earthquake")))
        self.assertIn("Drop, cover, and hold on", text)


def _all_structured_items(groups):
    return [item for group in groups for item in group["items"]]


class HazardThresholdTests(SimpleTestCase):
    def test_forecast_thresholds(self):
        self.assertTrue(_is_dangerous_day({"snowfall_sum": 5}, "winter"))
        self.assertTrue(_is_dangerous_day({
            "wind_gusts_10m_max": 70, "precipitation_sum": 0,
        }, "storm"))
        self.assertTrue(_is_dangerous_day({
            "wind_gusts_10m_max": 50, "precipitation_sum": 20,
        }, "storm"))
        self.assertTrue(_is_dangerous_day({
            "precipitation_sum": 35, "wind_gusts_10m_max": 0,
        }, "flood"))
        self.assertTrue(_is_dangerous_day({
            "temperature_2m_max": 35, "apparent_temperature_max": 0,
        }, "heat"))
        self.assertTrue(_is_dangerous_day({
            "temperature_2m_max": 0, "apparent_temperature_max": 38,
        }, "heat"))
        self.assertFalse(_is_dangerous_day({"snowfall_sum": 40}, "earthquake"))

    @patch("apps.storm_plan.services.get_hazard_alerts", return_value={
        "available": True, "alerts": [], "message": None,
    })
    @patch("apps.storm_plan.services.fetch_place_forecast")
    def test_flood_seven_day_and_drought_water_balance_triggers(
        self, forecast, _alerts
    ):
        flood_raw = copy.deepcopy(FAKE_FORECAST)
        flood_raw["daily"]["precipitation_sum"] = [30.0, 30.0, 30.0]
        flood_raw["daily"]["rain_sum"] = [30.0, 30.0, 30.0]
        forecast.return_value = flood_raw
        flood = build_storm_plan("MN", hazard="flood")
        self.assertEqual(flood["summary"]["rainfall_7d_mm"], 90.0)
        self.assertTrue(flood["daily_forecast"][0]["dangerous"])

        drought_raw = copy.deepcopy(FAKE_FORECAST)
        drought_raw["daily"]["precipitation_sum"] = [1.0, 1.0, 1.0]
        drought_raw["daily"]["et0_fao_evapotranspiration"] = [8.0, 8.0, 8.0]
        forecast.return_value = drought_raw
        drought = build_storm_plan("MN", hazard="drought")
        self.assertEqual(drought["summary"]["water_balance_7d_mm"], -21.0)
        self.assertEqual(drought["level"], "High")
        self.assertIn("Slow-moving drought indicators", drought["headline"])


FAKE_FORECAST = {
    "utc_offset_seconds": -21600,
    "daily": {
        "time": ["2026-12-20", "2026-12-21", "2026-12-22"],
        "temperature_2m_max": [-4.0, -6.0, -2.0],
        "temperature_2m_min": [-12.0, -18.0, -8.0],
        "apparent_temperature_max": [-10.0, -14.0, -7.0],
        "apparent_temperature_min": [-20.0, -28.0, -15.0],
        "precipitation_sum": [12.0, 3.0, 0.0],
        "rain_sum": [0.0, 0.0, 0.0],
        "snowfall_sum": [14.0, 3.0, 0.0],
        "precipitation_hours": [10.0, 4.0, 0.0],
        "wind_speed_10m_max": [35.0, 30.0, 15.0],
        "wind_gusts_10m_max": [65.0, 50.0, 25.0],
        "shortwave_radiation_sum": [3.0, 4.0, 5.0],
        "et0_fao_evapotranspiration": [0.4, 0.3, 0.5],
    },
    "hourly": {
        "time": ["2026-12-20T00:00", "2026-12-20T06:00"],
        "temperature_2m": [-10.0, -12.0],
        "snowfall": [0.2, 1.5],
        "wind_speed_10m": [25.0, 35.0],
        "wind_gusts_10m": [45.0, 65.0],
    },
}

FAKE_ALERTS = {
    "available": True, "count": 1, "alerts": [{
        "event": "Winter Storm Warning", "level": "red",
        "headline": "Winter Storm Warning", "area": "Hennepin, MN",
        "states": ["MN"], "severity": "Severe", "urgency": "Expected",
        "effective": "", "expires": "", "instruction": "", "url": "",
    }],
    "by_state": {"MN": {"level": "red", "count": 1,
                        "events": ["Winter Storm Warning"]}},
    "message": None,
}


class StormPlanEndpointTests(TestCase):
    def setUp(self):
        self.client = Client()

    @patch("apps.storm_plan.services.get_winter_alerts", return_value=FAKE_ALERTS)
    @patch("apps.storm_plan.services.fetch_place_forecast", return_value=FAKE_FORECAST)
    def test_plan_endpoint(self, _forecast, _alerts):
        resp = self.client.post(
            "/api/plan/",
            data=json.dumps({"state": "MN", "flags": ["elderly", "pets"]}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("Winter weather risk", data["headline"])
        self.assertEqual(data["level"], "Critical")
        self.assertEqual(data["hazard"], "winter")
        self.assertTrue(data["forecast_available"])
        self.assertTrue(data["model_risk"]["available"])
        self.assertIsNotNone(data["model_risk"]["peak_score"])
        self.assertEqual(len(data["groups"]), 4)
        self.assertIn("call 911", data["disclaimer"])
        self.assertEqual(data["alerts"][0]["event"], "Winter Storm Warning")
        text = " ".join(_all_items(data["groups"]))
        self.assertIn("Bring pets inside", text)

    def test_plan_requires_valid_state(self):
        self.assertEqual(self.client.get("/api/plan/").status_code, 400)
        self.assertEqual(
            self.client.get("/api/plan/", {"state": "XX"}).status_code, 400)

    def test_unknown_hazard_is_rejected(self):
        response = self.client.get(
            "/api/plan/", {"state": "MN", "hazard": "volcano"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Unknown hazard", response.json()["error"])

    @patch("apps.storm_plan.services.get_winter_alerts", return_value=FAKE_ALERTS)
    @patch("apps.storm_plan.services.fetch_place_forecast", return_value=FAKE_FORECAST)
    def test_missing_hazard_keeps_existing_winter_contract(self, _forecast, _alerts):
        response = self.client.get("/api/plan/", {"state": "MN"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["hazard"], "winter")
        self.assertEqual(data["hazard_label"], HAZARD_LABELS["winter"])
        self.assertEqual(len(data["groups"]), 4)

    @patch("apps.storm_plan.services.get_hazard_alerts", return_value={
        "available": True, "alerts": [], "message": None,
    })
    @patch("apps.storm_plan.services.fetch_place_forecast", return_value=FAKE_FORECAST)
    def test_api_accepts_each_hazard_and_earthquake_skips_forecast(
        self, forecast, _alerts
    ):
        for hazard in HAZARD_LABELS:
            response = self.client.post(
                "/api/plan/",
                data=json.dumps({"state": "MN", "hazard": hazard}),
                content_type="application/json",
            )
            self.assertEqual(response.status_code, 200, hazard)
            data = response.json()
            self.assertEqual(data["hazard"], hazard)
            self.assertEqual(data["hazard_label"], HAZARD_LABELS[hazard])
            self.assertIn("forecast_available", data)
            self.assertIn("groups", data)
            self.assertIn("guidance_sources", data)
            if hazard == "earthquake":
                self.assertFalse(data["forecast_available"])
                self.assertEqual(len(data["groups"]), 3)
                self.assertIsNone(data["model_risk"])
            else:
                self.assertTrue(data["forecast_available"])
        self.assertEqual(forecast.call_count, len(HAZARD_LABELS) - 1)

    @patch("apps.storm_plan.services.get_winter_alerts", return_value=FAKE_ALERTS)
    @patch("apps.storm_plan.services.fetch_place_forecast", side_effect=ForecastUnavailable("offline"))
    def test_forecast_outage_returns_general_checklist(self, _forecast, _alerts):
        response = self.client.get(
            "/api/plan/", {"state": "MN", "hazard": "winter"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertFalse(data["forecast_available"])
        self.assertIn("unavailable", data["headline"])
        self.assertEqual(len(data["groups"]), 4)


class WinterAlertsTests(TestCase):
    def _nws_feature(self, event, ugc):
        return {"properties": {
            "event": event, "headline": f"{event} headline",
            "areaDesc": "Somewhere", "severity": "Severe",
            "geocode": {"UGC": ugc},
        }}

    @patch("apps.news.services.requests.get")
    def test_only_winter_events_and_state_grouping(self, mock_get):
        from django.core.cache import cache
        cache.clear()
        mock_get.return_value = Mock(
            status_code=200,
            json=lambda: {"features": [
                self._nws_feature("Winter Storm Warning", ["MNZ060"]),
                self._nws_feature("Winter Weather Advisory", ["MNZ061", "WIZ001"]),
                self._nws_feature("Heat Advisory", ["TXZ001"]),      # filtered out
                self._nws_feature("Flood Warning", ["MNZ062"]),      # filtered out
            ]},
        )
        mock_get.return_value.raise_for_status = Mock()
        resp = self.client.get("/api/alerts/winter/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["available"])
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["by_state"]["MN"]["level"], "red")
        self.assertEqual(data["by_state"]["WI"]["level"], "amber")
        # Proper User-Agent is sent to NWS.
        headers = mock_get.call_args.kwargs["headers"]
        self.assertIn("TerraSentinel", headers["User-Agent"])

    @patch("apps.news.services.requests.get", side_effect=Exception("down"))
    def test_nws_failure_is_friendly_not_500(self, _mock_get):
        from django.core.cache import cache
        cache.clear()
        # requests.get raising a generic Exception simulates a network
        # failure path only if it is a RequestException; use the real type.
        import requests as requests_lib
        _mock_get.side_effect = requests_lib.ConnectionError("down")
        resp = self.client.get("/api/alerts/winter/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertFalse(data["available"])
        self.assertEqual(data["alerts"], [])


class HazardAlertsTests(TestCase):
    @patch("apps.news.services.requests.get")
    def test_hazard_alerts_use_category_event_mappings(self, mock_get):
        from django.core.cache import cache
        from apps.news.services import get_hazard_alerts

        cache.clear()
        features = [
            {"id": "https://api.weather.gov/alerts/1", "properties": {
                "event": "Severe Thunderstorm Warning",
                "areaDesc": "Hennepin, MN",
                "geocode": {"UGC": ["MNZ060"]},
            }},
            {"id": "https://api.weather.gov/alerts/2", "properties": {
                "event": "Heat Advisory",
                "areaDesc": "Hennepin, MN",
                "geocode": {"UGC": ["MNZ060"]},
            }},
            {"id": "https://api.weather.gov/alerts/3", "properties": {
                "event": "Flood Warning",
                "areaDesc": "Hennepin, MN",
                "geocode": {"UGC": ["MNZ060"]},
            }},
        ]
        mock_get.return_value = Mock(
            status_code=200,
            json=lambda: {"features": features},
        )
        mock_get.return_value.raise_for_status = Mock()
        storm = get_hazard_alerts("storm", "MN")
        heat = get_hazard_alerts("heat", "MN")
        flood = get_hazard_alerts("flood", "MN")
        self.assertEqual([a["event"] for a in storm["alerts"]], ["Severe Thunderstorm Warning"])
        self.assertEqual([a["event"] for a in heat["alerts"]], ["Heat Advisory"])
        self.assertEqual([a["event"] for a in flood["alerts"]], ["Flood Warning"])
        self.assertTrue(all(a["url"].startswith("https://") for a in storm["alerts"]))


class MissingDataTests(TestCase):
    """The deployed site has no data/ folder: nothing may 500."""

    def test_historical_endpoints_degrade(self):
        import pandas as pd

        with patch(
            "apps.climate_events.services.query_service.load_category_frame",
            return_value=pd.DataFrame(),
        ):
            for url in [
                "/api/climate/dashboard/?category=snowfall",
                "/api/climate/filters/?category=snowfall",
                "/api/climate/geography-summary/?state=MN",
                "/api/historical/quality-reports/",
            ]:
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200, url)
            dashboard = self.client.get(
                "/api/climate/dashboard/?category=snowfall").json()
            self.assertIn(dashboard["data_source"],
                          ("none", "precomputed_summary"))

    def test_pwa_routes(self):
        resp = self.client.get("/sw.js")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("javascript", resp["Content-Type"])
        self.assertEqual(resp["Service-Worker-Allowed"], "/")
        resp = self.client.get("/manifest.webmanifest")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("manifest", resp["Content-Type"])
        self.assertContains(resp, "TerraSentinel")
        resp = self.client.get("/offline/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "911")
        self.assertContains(resp, "TerraSentinel")

    def test_dashboard_is_winter_first(self):
        resp = self.client.get("/")
        self.assertContains(
            resp,
            "TerraSentinel — Environmental Intelligence and Climate Risk Monitoring Platform.",
        )
        self.assertContains(resp, "My Next Plan")
        self.assertContains(resp, "Other hazards")


class ExportDataSamplesTests(TestCase):
    def test_command_summarizes_parquet_and_skips_missing(self):
        import pandas as pd
        from django.conf import settings

        frame = pd.DataFrame({
            "category": ["snowfall"] * 3,
            "date": pd.to_datetime(["2024-01-05", "2024-01-06", "2025-02-01"]),
            "year": [2024, 2024, 2025],
            "month": [1, 1, 2],
            "state_abbr": ["MN", "MN", "WI"],
            "state_name": ["Minnesota", "Minnesota", "Wisconsin"],
            "state_fips": ["27", "27", "55"],
            "city_name": ["Minneapolis", "Minneapolis", "Madison"],
            "latitude": [44.9, 44.9, 43.1],
            "longitude": [-93.2, -93.2, -89.4],
            "risk_label": [1, 0, 1],
            "severity_score": [0.9, 0.2, 0.8],
            "snowfall_sum": [20.0, 2.0, 15.0],
        })
        data_dir = settings.BASE_DIR / "data" / "processed" / "snowfall"
        created = not data_dir.exists()
        data_dir.mkdir(parents=True, exist_ok=True)
        parquet = data_dir / "snowfall_clean.parquet"
        backup = parquet.read_bytes() if parquet.exists() else None
        try:
            frame.to_parquet(parquet)
            from apps.climate_events.services.query_service import (
                load_category_frame,
            )
            load_category_frame.cache_clear()
            with tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "summary.json"
                call_command("export_data_samples", output=str(output))
                payload = json.loads(output.read_text())
            entry = payload["categories"]["snowfall"]
            self.assertEqual(entry["total_records"], 3)
            self.assertEqual(entry["kpis"]["high_risk_events"], 2)
            self.assertEqual(len(entry["map_states"]), 2)
        finally:
            load_category_frame.cache_clear()
            if backup is not None:
                parquet.write_bytes(backup)
            elif parquet.exists():
                parquet.unlink()
            if created:
                try:
                    data_dir.rmdir()
                    data_dir.parent.rmdir()
                    data_dir.parent.parent.rmdir()
                except OSError:
                    pass
