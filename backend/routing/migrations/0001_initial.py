import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="TripAnalysis",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("origin_label", models.CharField(max_length=255)),
                ("origin_lat", models.FloatField()),
                ("origin_lon", models.FloatField()),
                ("destination_label", models.CharField(max_length=255)),
                ("destination_lat", models.FloatField()),
                ("destination_lon", models.FloatField()),
                ("departure_time", models.DateTimeField()),
                ("load_weight_lb", models.FloatField()),
                ("interval_miles", models.PositiveSmallIntegerField(default=25)),
                ("recommended_route_index", models.PositiveSmallIntegerField(default=0)),
                ("recommended_summary", models.JSONField(default=dict)),
                ("routes_payload", models.JSONField(default=list)),
                ("heatmap_payload", models.JSONField(default=dict)),
                ("briefing_text", models.TextField(blank=True, default="")),
                ("briefing_source", models.CharField(blank=True, default="deterministic", max_length=32)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
            options={
                "verbose_name": "Trip Analysis",
                "verbose_name_plural": "Trip Analyses",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="WeatherCache",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cell_key", models.CharField(db_index=True, max_length=64, unique=True)),
                ("lat", models.FloatField()),
                ("lon", models.FloatField()),
                ("hourly_payload", models.JSONField(default=dict)),
                ("fetched_at", models.DateTimeField(auto_now=True, db_index=True)),
            ],
            options={
                "verbose_name": "Weather Cache Entry",
                "verbose_name_plural": "Weather Cache Entries",
            },
        ),
    ]
