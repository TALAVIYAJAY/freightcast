"""OSRM routing service that guarantees 3 candidate route options."""

import math
from typing import Any

import requests
from django.conf import settings

from .geo_service import haversine_miles

METERS_PER_MILE = 1609.344


def _osrm_request(waypoints_lon_lat: list[tuple[float, float]], alternatives: bool = False) -> list[dict[str, Any]]:
    coords_str = ";".join(f"{lon:.5f},{lat:.5f}" for lon, lat in waypoints_lon_lat)
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coords_str}"
    params = {
        "overview": "full",
        "geometries": "geojson",
        "alternatives": "true" if alternatives else "false",
    }
    resp = requests.get(url, params=params, timeout=12)
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("code") != "Ok":
        return []
    return payload.get("routes") or []


def _offset_midpoint(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    fraction_offset: float,
) -> tuple[float, float]:
    """Return a perpendicular midpoint offset as (lon, lat) to discover alternate highway corridors."""
    mid_lat = (origin_lat + dest_lat) / 2.0
    mid_lon = (origin_lon + dest_lon) / 2.0

    cos_lat = max(0.2, math.cos(math.radians(mid_lat)))
    dx = (dest_lon - origin_lon) * cos_lat
    dy = dest_lat - origin_lat
    dist = math.hypot(dx, dy)
    if dist == 0:
        return mid_lon, mid_lat

    perp_x = -dy / dist
    perp_y = dx / dist

    offset_deg = dist * fraction_offset
    new_lat = mid_lat + perp_y * offset_deg
    new_lon = mid_lon + (perp_x * offset_deg) / cos_lat
    return new_lon, new_lat


def _route_signature(route: dict[str, Any]) -> str:
    """Coarse signature to filter out near-duplicate routes."""
    coords = route["geometry"]["coordinates"]
    mid = coords[len(coords) // 2]
    dist_bucket = round(route["distance"] / (METERS_PER_MILE * 5))
    return f"{dist_bucket}:{round(mid[0], 1)}:{round(mid[1], 1)}"


def _normalize_route(raw: dict[str, Any], idx: int, label: str) -> dict[str, Any]:
    coords = raw["geometry"]["coordinates"]
    # Simplify ultra-dense polylines slightly for snappy browser rendering
    step = max(1, len(coords) // 350)
    simplified = coords[::step]
    if simplified[-1] != coords[-1]:
        simplified.append(coords[-1])

    distance_miles = float(raw["distance"]) / METERS_PER_MILE
    duration_minutes = float(raw["duration"]) / 60.0

    return {
        "index": idx,
        "name": label,
        "distance_miles": round(distance_miles, 1),
        "duration_minutes": round(duration_minutes, 1),
        "geometry": {
            "type": "LineString",
            "coordinates": [[round(c[0], 5), round(c[1], 5)] for c in simplified],
        },
    }


def fetch_three_routes(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
) -> list[dict[str, Any]]:
    """Return up to 3 distinct route alternatives between origin and destination."""
    raw_routes: list[dict[str, Any]] = []
    seen_sigs: set[str] = set()

    def _add_if_distinct(candidate: dict[str, Any]) -> bool:
        sig = _route_signature(candidate)
        if sig in seen_sigs:
            return False
        seen_sigs.add(sig)
        raw_routes.append(candidate)
        return True

    direct_routes = _osrm_request([(origin_lon, origin_lat), (dest_lon, dest_lat)], alternatives=True)
    for r in direct_routes:
        _add_if_distinct(r)
        if len(raw_routes) >= 3:
            break

    # Guarantee 3 options via perpendicular midpoint offsets when OSRM returns < 3
    if len(raw_routes) < 3:
        trip_miles = haversine_miles(origin_lat, origin_lon, dest_lat, dest_lon)
        offsets = [0.16, -0.16, 0.28, -0.28] if trip_miles > 40 else [0.22, -0.22]
        for off in offsets:
            if len(raw_routes) >= 3:
                break
            via_lon, via_lat = _offset_midpoint(origin_lat, origin_lon, dest_lat, dest_lon, off)
            try:
                alt = _osrm_request([(origin_lon, origin_lat), (via_lon, via_lat), (dest_lon, dest_lat)], alternatives=False)
                if alt:
                    _add_if_distinct(alt[0])
            except requests.RequestException:
                continue

    if not raw_routes:
        raise RuntimeError("Routing service could not find a drivable route between those locations.")

    labels = ["Route A", "Route B", "Route C"]
    # Keep fastest first before risk ranking reassigns recommendation
    raw_routes.sort(key=lambda r: float(r["duration"]))
    return [_normalize_route(r, idx, labels[idx] if idx < len(labels) else f"Route {idx + 1}") for idx, r in enumerate(raw_routes[:3])]
