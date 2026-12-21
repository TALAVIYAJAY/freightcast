from datetime import datetime, timezone

from django.test import SimpleTestCase

from routing.services.geo_service import sample_route_checkpoints
from routing.services.risk_engine import (
    RiskLevel,
    classify_rain_risk,
    classify_snow_risk,
    classify_wind_risk,
    evaluate_checkpoint_risk,
    recommend_best_route,
)


class RiskEngineTests(SimpleTestCase):
    def test_wind_thresholds_light_load(self):
        self.assertEqual(classify_wind_risk(24.9, 10000)[0], RiskLevel.LOW)
        self.assertEqual(classify_wind_risk(25.0, 10000)[0], RiskLevel.MODERATE)
        self.assertEqual(classify_wind_risk(34.9, 10000)[0], RiskLevel.MODERATE)
        self.assertEqual(classify_wind_risk(35.0, 10000)[0], RiskLevel.HIGH)
        self.assertEqual(classify_wind_risk(44.9, 10000)[0], RiskLevel.HIGH)
        self.assertEqual(classify_wind_risk(45.0, 10000)[0], RiskLevel.SEVERE)
        self.assertEqual(classify_wind_risk(54.9, 10000)[0], RiskLevel.SEVERE)
        self.assertEqual(classify_wind_risk(55.0, 10000)[0], RiskLevel.NO_TRAVEL)

    def test_load_weight_override_rules(self):
        # 45–54 mph + >30,000 lb -> No Travel
        level, reason = classify_wind_risk(45.0, 30001)
        self.assertEqual(level, RiskLevel.NO_TRAVEL)
        self.assertIsNotNone(reason)

        # Exactly 30,000 lb stays Severe (rule is strictly >30,000)
        level, reason = classify_wind_risk(45.0, 30000)
        self.assertEqual(level, RiskLevel.SEVERE)
        self.assertIsNone(reason)

        # 35–44 mph + >40,000 lb -> Severe
        level, reason = classify_wind_risk(38.0, 40001)
        self.assertEqual(level, RiskLevel.SEVERE)
        self.assertIsNotNone(reason)

        # Exactly 40,000 lb stays High (rule is strictly >40,000)
        level, reason = classify_wind_risk(38.0, 40000)
        self.assertEqual(level, RiskLevel.HIGH)
        self.assertIsNone(reason)

        # >=55 mph -> No Travel for any load
        level, _ = classify_wind_risk(55.0, 0)
        self.assertEqual(level, RiskLevel.NO_TRAVEL)

    def test_rain_thresholds(self):
        self.assertEqual(classify_rain_risk(0.09), RiskLevel.LOW)
        self.assertEqual(classify_rain_risk(0.10), RiskLevel.MODERATE)
        self.assertEqual(classify_rain_risk(0.25), RiskLevel.HIGH)
        self.assertEqual(classify_rain_risk(0.50), RiskLevel.SEVERE)
        self.assertEqual(classify_rain_risk(1.01), RiskLevel.NO_TRAVEL)

    def test_snow_thresholds(self):
        self.assertEqual(classify_snow_risk(0.49), RiskLevel.LOW)
        self.assertEqual(classify_snow_risk(0.50), RiskLevel.MODERATE)
        self.assertEqual(classify_snow_risk(1.00), RiskLevel.HIGH)
        self.assertEqual(classify_snow_risk(2.00), RiskLevel.SEVERE)
        self.assertEqual(classify_snow_risk(3.01), RiskLevel.NO_TRAVEL)

    def test_overall_checkpoint_risk_takes_max(self):
        result = evaluate_checkpoint_risk(wind_mph=10, rain_in_hr=0.0, snow_in_hr=2.5, load_weight_lb=15000)
        self.assertEqual(result["risk_level"], "severe")
        self.assertEqual(result["snow_risk"], "severe")
        self.assertEqual(result["wind_risk"], "low")

    def test_recommend_best_route_priority_order(self):
        routes = [
            {
                "name": "Route A",
                "summary": {
                    "no_travel_miles": 0.0,
                    "severe_miles": 25.0,
                    "high_miles": 0.0,
                    "avg_risk_score": 1.4,
                    "duration_minutes": 180.0,
                    "has_no_travel": False,
                },
            },
            {
                "name": "Route B",
                "summary": {
                    "no_travel_miles": 0.0,
                    "severe_miles": 0.0,
                    "high_miles": 50.0,
                    "avg_risk_score": 1.8,
                    "duration_minutes": 240.0,
                    "has_no_travel": False,
                },
            },
            {
                "name": "Route C",
                "summary": {
                    "no_travel_miles": 0.0,
                    "severe_miles": 0.0,
                    "high_miles": 25.0,
                    "avg_risk_score": 1.6,
                    "duration_minutes": 300.0,
                    "has_no_travel": False,
                },
            },
        ]
        idx, reason = recommend_best_route(routes)
        self.assertEqual(idx, 2)
        self.assertIn("High-risk", reason)

    def test_recommend_avoids_no_travel_even_if_faster(self):
        routes = [
            {
                "name": "Fast Danger",
                "summary": {
                    "no_travel_miles": 10.0,
                    "severe_miles": 0.0,
                    "high_miles": 0.0,
                    "avg_risk_score": 1.3,
                    "duration_minutes": 120.0,
                    "has_no_travel": True,
                },
            },
            {
                "name": "Longer Safe",
                "summary": {
                    "no_travel_miles": 0.0,
                    "severe_miles": 10.0,
                    "high_miles": 20.0,
                    "avg_risk_score": 2.1,
                    "duration_minutes": 210.0,
                    "has_no_travel": False,
                },
            },
        ]
        idx, _ = recommend_best_route(routes)
        self.assertEqual(idx, 1)

    def test_checkpoint_sampling_includes_endpoints(self):
        coords = [[-87.6298, 41.8781], [-86.1581, 39.7684]]
        dep = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
        cps = sample_route_checkpoints(coords, total_distance_miles=180.0, total_duration_minutes=180.0, departure_time=dep, interval_miles=50)
        self.assertEqual(cps[0]["distance_miles"], 0.0)
        self.assertEqual(cps[-1]["distance_miles"], 180.0)
        self.assertEqual(len(cps), 5)  # 0, 50, 100, 150, 180
