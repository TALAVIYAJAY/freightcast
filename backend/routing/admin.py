from django.contrib import admin

from .models import TripAnalysis, WeatherCache


@admin.register(TripAnalysis)
class TripAnalysisAdmin(admin.ModelAdmin):
    list_display = (
        "origin_label",
        "destination_label",
        "departure_time",
        "load_weight_lb",
        "interval_miles",
        "recommended_route_index",
        "created_at",
    )
    list_filter = ("interval_miles", "briefing_source")
    search_fields = ("origin_label", "destination_label")


@admin.register(WeatherCache)
class WeatherCacheAdmin(admin.ModelAdmin):
    list_display = ("cell_key", "lat", "lon", "fetched_at")
    search_fields = ("cell_key",)
