from datetime import timedelta, timezone

from rest_framework import serializers

from .models import TripAnalysis


class RouteAnalyzeRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=255)
    destination = serializers.CharField(max_length=255)
    origin_lat = serializers.FloatField(required=False, allow_null=True, min_value=-90, max_value=90)
    origin_lon = serializers.FloatField(required=False, allow_null=True, min_value=-180, max_value=180)
    destination_lat = serializers.FloatField(required=False, allow_null=True, min_value=-90, max_value=90)
    destination_lon = serializers.FloatField(required=False, allow_null=True, min_value=-180, max_value=180)
    departure_time = serializers.DateTimeField()
    load_weight_lb = serializers.FloatField(min_value=0, max_value=120000)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate_departure_time(self, value):
        from django.utils import timezone as dj_timezone

        dt = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        now = dj_timezone.now()
        if dt < now - timedelta(minutes=15):
            raise serializers.ValidationError("Departure time cannot be in the past.")
        if dt > now + timedelta(days=3):
            raise serializers.ValidationError("Departure time must be within the next 72 hours for accurate forecasting.")
        return dt


class TripHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TripAnalysis
        fields = [
            "id",
            "origin_label",
            "destination_label",
            "departure_time",
            "load_weight_lb",
            "interval_miles",
            "recommended_route_index",
            "recommended_summary",
            "briefing_source",
            "created_at",
        ]


class TripDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = TripAnalysis
        fields = [
            "id",
            "origin_label",
            "origin_lat",
            "origin_lon",
            "destination_label",
            "destination_lat",
            "destination_lon",
            "departure_time",
            "load_weight_lb",
            "interval_miles",
            "recommended_route_index",
            "recommended_summary",
            "routes_payload",
            "heatmap_payload",
            "briefing_text",
            "briefing_source",
            "created_at",
        ]
