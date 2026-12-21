import uuid

from django.db import models


class TripAnalysis(models.Model):
    """Persisted route weather analysis for recent trip history and instant reload."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    origin_label = models.CharField(max_length=255)
    origin_lat = models.FloatField()
    origin_lon = models.FloatField()
    destination_label = models.CharField(max_length=255)
    destination_lat = models.FloatField()
    destination_lon = models.FloatField()
    departure_time = models.DateTimeField()
    load_weight_lb = models.FloatField()
    interval_miles = models.PositiveSmallIntegerField(default=25)
    recommended_route_index = models.PositiveSmallIntegerField(default=0)
    recommended_summary = models.JSONField(default=dict)
    routes_payload = models.JSONField(default=list)
    heatmap_payload = models.JSONField(default=dict)
    briefing_text = models.TextField(blank=True, default="")
    briefing_source = models.CharField(max_length=32, blank=True, default="deterministic")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Trip Analysis"
        verbose_name_plural = "Trip Analyses"

    def __str__(self) -> str:
        return f"{self.origin_label} -> {self.destination_label} ({self.load_weight_lb:.0f} lb)"


class WeatherCache(models.Model):
    """Caches 0–48h hourly Open-Meteo forecasts per rounded coordinate cell."""

    cell_key = models.CharField(max_length=64, unique=True, db_index=True)
    lat = models.FloatField()
    lon = models.FloatField()
    hourly_payload = models.JSONField(default=dict)
    fetched_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        verbose_name = "Weather Cache Entry"
        verbose_name_plural = "Weather Cache Entries"

    def __str__(self) -> str:
        return f"{self.cell_key} ({self.fetched_at.isoformat()})"
