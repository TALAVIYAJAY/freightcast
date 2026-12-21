"""Geocoding, Haversine distance, and route checkpoint interpolation utilities."""

import math
from datetime import datetime, timedelta
from typing import Any

import requests
from django.conf import settings

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def geocode_places(query: str, count: int = 5) -> list[dict[str, Any]]:
    """Search places via Open-Meteo Geocoding API (free, no API key required)."""
    q = (query or "").strip()
    if len(q) < 2:
        return []

    resp = requests.get(
        settings.OPEN_METEO_GEOCODING_URL,
        params={"name": q, "count": count, "language": "en", "format": "json"},
        timeout=8,
    )
    resp.raise_for_status()
    results = resp.json().get("results") or []

    places: list[dict[str, Any]] = []
    for item in results:
        parts = [item.get("name"), item.get("admin1"), item.get("country_code")]
        label = ", ".join(p for p in parts if p)
        places.append(
            {
                "label": label,
                "name": item.get("name", ""),
                "lat": float(item["latitude"]),
                "lon": float(item["longitude"]),
                "admin1": item.get("admin1") or "",
                "country": item.get("country") or "",
            }
        )
    return places


def resolve_place(query: str) -> dict[str, Any]:
    """Resolve a free-text place name to its best lat/lon match."""
    matches = geocode_places(query, count=1)
    if not matches:
        raise ValueError(f"Could not find location: '{query}'. Please try a city name (e.g. 'Chicago, IL').")
    return matches[0]


def sample_route_checkpoints(
    coords_lon_lat: list[list[float]],
    total_distance_miles: float,
    total_duration_minutes: float,
    departure_time: datetime,
    interval_miles: int,
    max_checkpoints: int = 80,
) -> list[dict[str, Any]]:
    """Sample checkpoints along a GeoJSON [lon, lat] polyline every `interval_miles`.

    Includes origin (0 mi) and destination (total distance). Caps checkpoints on very long
    cross-country trips so API responses stay fast and serverless-safe.
    """
    if len(coords_lon_lat) < 2:
        return []

    # Build cumulative distances along the polyline
    cum_miles = [0.0]
    for i in range(1, len(coords_lon_lat)):
        lon1, lat1 = coords_lon_lat[i - 1]
        lon2, lat2 = coords_lon_lat[i]
        cum_miles.append(cum_miles[-1] + haversine_miles(lat1, lon1, lat2, lon2))

    polyline_total = cum_miles[-1]
    if polyline_total <= 0.0:
        return []

    effective_interval = float(interval_miles)
    if total_distance_miles / effective_interval > max_checkpoints:
        effective_interval = max(effective_interval, math.ceil(total_distance_miles / max_checkpoints))

    targets: list[float] = [0.0]
    d = effective_interval
    while d < total_distance_miles - 0.5:
        targets.append(d)
        d += effective_interval
    targets.append(total_distance_miles)

    checkpoints: list[dict[str, Any]] = []
    seg_idx = 0
    for idx, dist_mi in enumerate(targets):
        frac = min(1.0, max(0.0, dist_mi / total_distance_miles)) if total_distance_miles > 0 else 0.0
        target_poly_mi = frac * polyline_total

        while seg_idx < len(cum_miles) - 2 and cum_miles[seg_idx + 1] < target_poly_mi:
            seg_idx += 1

        seg_start = cum_miles[seg_idx]
        seg_end = cum_miles[seg_idx + 1]
        seg_len = seg_end - seg_start
        t = (target_poly_mi - seg_start) / seg_len if seg_len > 0 else 0.0

        lon1, lat1 = coords_lon_lat[seg_idx]
        lon2, lat2 = coords_lon_lat[seg_idx + 1]
        lon = lon1 + (lon2 - lon1) * t
        lat = lat1 + (lat2 - lat1) * t

        eta_minutes = frac * total_duration_minutes
        eta = departure_time + timedelta(minutes=eta_minutes)

        checkpoints.append(
            {
                "index": idx,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "distance_miles": round(dist_mi, 1),
                "eta_minutes": round(eta_minutes, 1),
                "eta": eta.isoformat(),
            }
        )

    return checkpoints
