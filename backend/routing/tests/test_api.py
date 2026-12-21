from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone as dj_timezone
from rest_framework.test import APIClient

from routing.models import TripAnalysis
from routing.services.briefing_service import generate_driver_briefing
from routing.services.route_service import fetch_three_routes


class RoutingApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health_endpoint(self):
        resp = self.client.get("/api/health/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["status"], "ok")

    @patch("routing.views.generate_driver_briefing", return_value=("Route A is recommended.", "deterministic"))
    @patch("routing.views.get_hourly_forecasts")
    @patch("routing.views.fetch_three_routes")
    def test_analyze_routes_end_to_end_persists_trip(self, mock_routes, mock_weather, _mock_briefing):
        mock_routes.return_value = [
            {
                "index": 0,
                "name": "Route A",
                "distance_miles": 100.0,
                "duration_minutes": 100.0,
                "geometry": {"type": "LineString", "coordinates": [[-87.6, 41.8], [-86.1, 39.7]]},
            },
            {
                "index": 1,
                "name": "Route B",
                "distance_miles": 115.0,
                "duration_minutes": 120.0,
                "geometry": {"type": "LineString", "coordinates": [[-87.6, 41.8], [-86.8, 40.9], [-86.1, 39.7]]},
            },
            {
                "index": 2,
                "name": "Route C",
                "distance_miles": 125.0,
                "duration_minutes": 135.0,
                "geometry": {"type": "LineString", "coordinates": [[-87.6, 41.8], [-87.1, 40.1], [-86.1, 39.7]]},
            },
        ]

        # Return calm forecast for all cells
        times = [f"2026-12-21T{h:02d}:00" for h in range(24)] + [f"2026-12-22T{h:02d}:00" for h in range(24)] + [
            f"2026-12-23T{h:02d}:00" for h in range(24)
        ]
        hourly = {
            "time": times,
            "wind_speed_10m": [12.0] * len(times),
            "rain": [0.0] * len(times),
            "snowfall": [0.0] * len(times),
            "precipitation": [0.0] * len(times),
        }

        def fake_forecasts(coords):
            return {f"{round(lat, 1):.1f},{round(lon, 1):.1f}": hourly for lat, lon in coords}

        mock_weather.side_effect = fake_forecasts

        resp = self.client.post(
            "/api/routes/analyze/",
            data={
                "origin": "Chicago, IL",
                "origin_lat": 41.8781,
                "origin_lon": -87.6298,
                "destination": "Indianapolis, IN",
                "destination_lat": 39.7684,
                "destination_lon": -86.1581,
                "departure_time": (dj_timezone.now() + timedelta(hours=1)).isoformat(),
                "load_weight_lb": 42000,
                "interval_miles": 25,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(len(resp.data["routes_payload"]), 3)
        self.assertEqual(resp.data["recommended_route_index"], 0)
        self.assertIn("points", resp.data["heatmap_payload"])
        self.assertEqual(TripAnalysis.objects.count(), 1)

        # Verify history endpoint
        list_resp = self.client.get("/api/trips/")
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(len(list_resp.data["trips"]), 1)

    def test_departure_time_validation_rejects_past_and_far_future(self):
        base_payload = {
            "origin": "Chicago, IL",
            "destination": "Denver, CO",
            "load_weight_lb": 30000,
            "interval_miles": 25,
        }
        past_resp = self.client.post(
            "/api/routes/analyze/",
            data={**base_payload, "departure_time": (dj_timezone.now() - timedelta(hours=2)).isoformat()},
            format="json",
        )
        self.assertEqual(past_resp.status_code, 400)
        self.assertIn("departure_time", past_resp.data)

        future_resp = self.client.post(
            "/api/routes/analyze/",
            data={**base_payload, "departure_time": (dj_timezone.now() + timedelta(days=5)).isoformat()},
            format="json",
        )
        self.assertEqual(future_resp.status_code, 400)
        self.assertIn("departure_time", future_resp.data)

    @override_settings(GEMINI_API_KEY="fake-key", GEMINI_MODEL="primary-m", GEMINI_BACKUP_MODEL="backup-m")
    @patch("routing.services.briefing_service._call_gemini")
    def test_gemini_falls_back_to_backup_then_deterministic(self, mock_call):
        routes = [
            {
                "name": "Route A",
                "summary": {
                    "total_distance_miles": 100.0,
                    "duration_minutes": 120.0,
                    "no_travel_miles": 0.0,
                    "severe_miles": 0.0,
                    "high_miles": 0.0,
                    "avg_risk_score": 1.0,
                    "has_no_travel": False,
                },
            }
        ]
        # Primary returns None, backup succeeds
        mock_call.side_effect = [None, "Backup model briefing."]
        text, source = generate_driver_briefing("A", "B", 30000, routes, 0, "Best route.")
        self.assertEqual(source, "gemini")
        self.assertEqual(text, "Backup model briefing.")

        # Both models fail -> deterministic fallback
        mock_call.side_effect = [None, None]
        text, source = generate_driver_briefing("A", "B", 30000, routes, 0, "Best route.")
        self.assertEqual(source, "deterministic")
        self.assertIn("Route A", text)

    @patch("routing.services.route_service._osrm_request")
    def test_route_service_generates_three_options_with_offset_fallback(self, mock_osrm):
        def fake_route(dist, mid_lon, mid_lat, dur):
            return {
                "distance": dist,
                "duration": dur,
                "geometry": {"type": "LineString", "coordinates": [[-87.6, 41.8], [mid_lon, mid_lat], [-86.1, 39.7]]},
            }

        mock_osrm.side_effect = [
            [fake_route(160934, -86.8, 40.7, 10000)],  # Direct returns only 1 route
            [fake_route(175000, -86.1, 41.2, 11200)],  # Offset +1
            [fake_route(182000, -87.4, 40.1, 11800)],  # Offset -1
        ]
        routes = fetch_three_routes(41.8, -87.6, 39.7, -86.1)
        self.assertEqual(len(routes), 3)
        self.assertEqual([r["name"] for r in routes], ["Route A", "Route B", "Route C"])
