import logging
from datetime import datetime, timezone

import requests
from django.conf import settings
from django.db import connection
from django.utils import timezone as dj_timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .db_init import ensure_schema
from .models import TripAnalysis
from .serializers import RouteAnalyzeRequestSerializer, TripDetailSerializer, TripHistorySerializer
from .services.briefing_service import generate_driver_briefing
from .services.geo_service import geocode_places, resolve_place, sample_route_checkpoints
from .services.risk_engine import evaluate_checkpoint_risk, recommend_best_route, summarize_route_risk
from .services.route_service import fetch_three_routes
from .services.weather_service import (
    _cell_key,
    build_corridor_heatmap,
    get_hourly_forecasts,
    sample_weather_at_time,
)

logger = logging.getLogger(__name__)


@api_view(["GET"])
def health_check(request):
    db_ok = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            db_ok = True
    except Exception as exc:
        logger.warning("Health check DB error: %s", exc)

    return Response(
        {
            "status": "ok" if db_ok else "degraded",
            "service": "freightcast-api",
            "database": "postgresql" if "postgresql" in connection.vendor else connection.vendor,
            "gemini_enabled": bool(settings.GEMINI_API_KEY),
        }
    )


@api_view(["GET"])
def geocode(request):
    query = request.query_params.get("q", "").strip()
    if len(query) < 2:
        return Response({"results": []})
    try:
        results = geocode_places(query, count=6)
        return Response({"results": results})
    except requests.RequestException as exc:
        logger.warning("Geocoding failed for '%s': %s", query, exc)
        return Response({"error": "Geocoding service temporarily unavailable."}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["POST"])
def analyze_routes(request):
    ensure_schema()
    serializer = RouteAnalyzeRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    departure_time = data["departure_time"]
    if departure_time.tzinfo is None:
        departure_time = departure_time.replace(tzinfo=timezone.utc)
    else:
        departure_time = departure_time.astimezone(timezone.utc)

    load_weight_lb = float(data["load_weight_lb"])
    interval_miles = int(data["interval_miles"])

    # 1. Resolve origin & destination coordinates
    try:
        if data.get("origin_lat") is not None and data.get("origin_lon") is not None:
            origin = {"label": data["origin"], "lat": float(data["origin_lat"]), "lon": float(data["origin_lon"])}
        else:
            origin = resolve_place(data["origin"])

        if data.get("destination_lat") is not None and data.get("destination_lon") is not None:
            dest = {
                "label": data["destination"],
                "lat": float(data["destination_lat"]),
                "lon": float(data["destination_lon"]),
            }
        else:
            dest = resolve_place(data["destination"])
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except requests.RequestException as exc:
        logger.warning("Geocoding error during route analysis: %s", exc)
        return Response({"error": "Could not reach geocoding service."}, status=status.HTTP_502_BAD_GATEWAY)

    # 2. Fetch 3 route alternatives from OSRM
    try:
        raw_routes = fetch_three_routes(origin["lat"], origin["lon"], dest["lat"], dest["lon"])
    except RuntimeError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except requests.RequestException as exc:
        logger.warning("Routing error: %s", exc)
        return Response({"error": "Routing service temporarily unavailable."}, status=status.HTTP_502_BAD_GATEWAY)

    # 3. Sample checkpoints at 10 / 25 / 50 mile intervals along each route
    all_coords: list[tuple[float, float]] = []
    checkpoints_by_route: list[list[dict]] = []
    for route in raw_routes:
        cps = sample_route_checkpoints(
            coords_lon_lat=route["geometry"]["coordinates"],
            total_distance_miles=route["distance_miles"],
            total_duration_minutes=route["duration_minutes"],
            departure_time=departure_time,
            interval_miles=interval_miles,
        )
        checkpoints_by_route.append(cps)
        all_coords.extend((cp["lat"], cp["lon"]) for cp in cps)

    # 4. Batch-fetch 0–48h hourly weather forecasts (DB-cached)
    try:
        forecasts_by_cell = get_hourly_forecasts(all_coords)
    except requests.RequestException as exc:
        logger.warning("Weather API error: %s", exc)
        return Response({"error": "Weather forecast service temporarily unavailable."}, status=status.HTTP_502_BAD_GATEWAY)

    # 5. Evaluate deterministic weather & load-rule risk at each checkpoint's ETA
    evaluated_routes: list[dict] = []
    for route, cps in zip(raw_routes, checkpoints_by_route):
        enriched_cps = []
        for cp in cps:
            key = _cell_key(cp["lat"], cp["lon"])
            hourly = forecasts_by_cell.get(key) or {}
            eta_dt = datetime.fromisoformat(cp["eta"])
            weather = sample_weather_at_time(hourly, eta_dt)
            risk = evaluate_checkpoint_risk(
                wind_mph=weather["wind_mph"],
                rain_in_hr=weather["rain_in_hr"],
                snow_in_hr=weather["snow_in_hr"],
                load_weight_lb=load_weight_lb,
            )
            enriched_cps.append({**cp, **weather, **risk})

        summary = summarize_route_risk(
            checkpoints=enriched_cps,
            total_distance_miles=route["distance_miles"],
            duration_minutes=route["duration_minutes"],
        )
        evaluated_routes.append(
            {
                "index": route["index"],
                "name": route["name"],
                "geometry": route["geometry"],
                "summary": summary,
                "checkpoints": enriched_cps,
            }
        )

    # 6. Recommend best route (strict priority rules)
    rec_index, rec_reason = recommend_best_route(evaluated_routes)
    for idx, r in enumerate(evaluated_routes):
        r["is_recommended"] = idx == rec_index

    # 7. Build pre-computed 0–48h corridor heatmap for smooth client-side scrubbing
    heatmap = build_corridor_heatmap(
        forecasts_by_cell=forecasts_by_cell,
        sampled_points=all_coords,
        departure_time=departure_time,
        load_weight_lb=load_weight_lb,
        hours=49,
    )

    # 8. Generate optional Gemini driver briefing (with deterministic fallback)
    briefing_text, briefing_source = generate_driver_briefing(
        origin_label=origin["label"],
        destination_label=dest["label"],
        load_weight_lb=load_weight_lb,
        routes=evaluated_routes,
        recommended_index=rec_index,
        recommendation_reason=rec_reason,
    )

    rec_summary = {
        **evaluated_routes[rec_index]["summary"],
        "name": evaluated_routes[rec_index]["name"],
        "reason": rec_reason,
    }

    # 9. Persist analysis to Neon DB / SQLite (update in place on exact duplicate inputs)
    trip, _ = TripAnalysis.objects.update_or_create(
        origin_label=origin["label"],
        destination_label=dest["label"],
        departure_time=departure_time,
        load_weight_lb=load_weight_lb,
        interval_miles=interval_miles,
        defaults={
            "origin_lat": origin["lat"],
            "origin_lon": origin["lon"],
            "destination_lat": dest["lat"],
            "destination_lon": dest["lon"],
            "recommended_route_index": rec_index,
            "recommended_summary": rec_summary,
            "routes_payload": evaluated_routes,
            "heatmap_payload": heatmap,
            "briefing_text": briefing_text,
            "briefing_source": briefing_source,
            "created_at": dj_timezone.now(),
        },
    )

    return Response(TripDetailSerializer(trip).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def list_trips(request):
    ensure_schema()
    trips = TripAnalysis.objects.all()[:15]
    return Response({"trips": TripHistorySerializer(trips, many=True).data})


@api_view(["GET", "DELETE"])
def trip_detail(request, trip_id):
    ensure_schema()
    try:
        trip = TripAnalysis.objects.get(id=trip_id)
    except TripAnalysis.DoesNotExist:
        return Response({"error": "Trip not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "DELETE":
        trip.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    return Response(TripDetailSerializer(trip).data)
