"""Batched Open-Meteo 0–48h weather fetcher with DB caching and heatmap builder."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from django.conf import settings
from django.utils import timezone as dj_timezone

from routing.models import WeatherCache
from routing.services.risk_engine import evaluate_checkpoint_risk

# Batch size keeps URL lengths safe and well within Open-Meteo limits
OPEN_METEO_BATCH_SIZE = 40
CELL_DECIMALS = 1  # ~6–7 mile grid cell for cache reuse across nearby checkpoints


def _cell_key(lat: float, lon: float) -> str:
    return f"{round(lat, CELL_DECIMALS):.1f},{round(lon, CELL_DECIMALS):.1f}"


def _parse_iso_hour(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fetch_open_meteo_batch(coords: list[tuple[float, float]]) -> list[dict[str, Any]]:
    """Fetch 72h hourly forecast in one HTTP request for up to OPEN_METEO_BATCH_SIZE coordinates.

    Explicit units:
      - wind_speed_unit=mph       -> wind_speed_10m in mph
      - precipitation_unit=inch   -> rain and snowfall in inches/hr
    """
    lats = ",".join(f"{lat:.4f}" for lat, _ in coords)
    lons = ",".join(f"{lon:.4f}" for _, lon in coords)

    resp = requests.get(
        settings.OPEN_METEO_FORECAST_URL,
        params={
            "latitude": lats,
            "longitude": lons,
            "hourly": "wind_speed_10m,rain,snowfall,precipitation",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "forecast_days": 4,
            "timezone": "UTC",
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    # Single-coordinate response returns a dict; multi-coordinate returns a list
    if isinstance(data, dict):
        return [data.get("hourly") or {}]
    return [item.get("hourly") or {} for item in data]


def get_hourly_forecasts(coords: list[tuple[float, float]]) -> dict[str, dict[str, Any]]:
    """Return hourly weather payloads keyed by rounded cell_key, using DB cache when fresh."""
    unique_cells: dict[str, tuple[float, float]] = {}
    for lat, lon in coords:
        key = _cell_key(lat, lon)
        if key not in unique_cells:
            unique_cells[key] = (round(lat, CELL_DECIMALS), round(lon, CELL_DECIMALS))

    if not unique_cells:
        return {}

    ttl = timedelta(seconds=settings.WEATHER_CACHE_TTL_SECONDS)
    cutoff = dj_timezone.now() - ttl

    cached_rows = WeatherCache.objects.filter(cell_key__in=list(unique_cells.keys()), fetched_at__gte=cutoff)
    result: dict[str, dict[str, Any]] = {row.cell_key: row.hourly_payload for row in cached_rows}

    missing_keys = [k for k in unique_cells.keys() if k not in result]
    batches = [
        (missing_keys[i : i + OPEN_METEO_BATCH_SIZE], [unique_cells[k] for k in missing_keys[i : i + OPEN_METEO_BATCH_SIZE]])
        for i in range(0, len(missing_keys), OPEN_METEO_BATCH_SIZE)
    ]

    if batches:
        # Fetch batches concurrently so long 10-mile routes finish in seconds
        with ThreadPoolExecutor(max_workers=min(4, len(batches))) as pool:
            futures = [(batch_keys, batch_coords, pool.submit(_fetch_open_meteo_batch, batch_coords)) for batch_keys, batch_coords in batches]
            for batch_keys, batch_coords, future in futures:
                payloads = future.result()
                for key, (lat, lon), hourly in zip(batch_keys, batch_coords, payloads):
                    result[key] = hourly
                    WeatherCache.objects.update_or_create(
                        cell_key=key,
                        defaults={"lat": lat, "lon": lon, "hourly_payload": hourly},
                    )

    return result


def sample_weather_at_time(hourly: dict[str, Any], target_time: datetime) -> dict[str, float]:
    """Find the closest hourly forecast entry for `target_time`."""
    times: list[str] = hourly.get("time") or []
    if not times:
        return {"wind_mph": 0.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0, "precip_in_hr": 0.0}

    target_utc = target_time.astimezone(timezone.utc) if target_time.tzinfo else target_time.replace(tzinfo=timezone.utc)
    first_dt = _parse_iso_hour(times[0])
    idx = int(round((target_utc - first_dt).total_seconds() / 3600.0))
    idx = max(0, min(len(times) - 1, idx))

    winds = hourly.get("wind_speed_10m") or []
    rains = hourly.get("rain") or []
    snows = hourly.get("snowfall") or []
    precips = hourly.get("precipitation") or []

    return {
        "wind_mph": round(float(winds[idx] or 0.0) if idx < len(winds) else 0.0, 1),
        "rain_in_hr": round(float(rains[idx] or 0.0) if idx < len(rains) else 0.0, 3),
        "snow_in_hr": round(float(snows[idx] or 0.0) if idx < len(snows) else 0.0, 3),
        "precip_in_hr": round(float(precips[idx] or 0.0) if idx < len(precips) else 0.0, 3),
    }


def build_corridor_heatmap(
    forecasts_by_cell: dict[str, dict[str, Any]],
    sampled_points: list[tuple[float, float]],
    departure_time: datetime,
    load_weight_lb: float,
    hours: int = 49,
) -> dict[str, Any]:
    """Pre-compute compact 0–48h hourly weather grid so the frontend slider scrubs at 60fps."""
    # Deduplicate to unique grid cells (cap at ~90 points for fast JSON transfer)
    seen: set[str] = set()
    grid_points: list[tuple[str, float, float]] = []
    for lat, lon in sampled_points:
        key = _cell_key(lat, lon)
        if key not in seen:
            seen.add(key)
            grid_points.append((key, round(lat, 3), round(lon, 3)))

    step = max(1, len(grid_points) // 90)
    grid_points = grid_points[::step]

    base_utc = departure_time.astimezone(timezone.utc) if departure_time.tzinfo else departure_time.replace(tzinfo=timezone.utc)

    points_out: list[dict[str, Any]] = []
    for key, lat, lon in grid_points:
        hourly = forecasts_by_cell.get(key) or {}
        series: list[list[float]] = []
        for h in range(hours):
            w = sample_weather_at_time(hourly, base_utc + timedelta(hours=h))
            risk = evaluate_checkpoint_risk(w["wind_mph"], w["rain_in_hr"], w["snow_in_hr"], load_weight_lb)
            # Compact tuple: [risk_score (1..5), wind_mph, rain_in_hr, snow_in_hr]
            series.append([risk["risk_score"], w["wind_mph"], w["rain_in_hr"], w["snow_in_hr"]])
        points_out.append({"lat": lat, "lon": lon, "hourly": series})

    return {
        "base_time": base_utc.isoformat(),
        "hours": hours,
        "points": points_out,
    }
