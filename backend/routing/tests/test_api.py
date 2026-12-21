from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone as dj_timezone
from rest_framework.test import APIClient

from routing.models import TripAnalysis


class RoutingApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health_endpoint(self):
        resp = self.client.get("/api/health/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["status"], "ok")

    @patch("routing.views.get_hourly_forecasts")
    @patch("routing.views.fetch_three_routes")
    def test_analyze_routes_end_to_end_persists_trip(self, mock_routes, mock_weather):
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
