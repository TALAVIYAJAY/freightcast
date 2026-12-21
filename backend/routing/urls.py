from django.urls import re_path

from . import views

# Accept both with and without trailing slashes so Next.js dev proxy,
# Vercel rewrites, and direct API clients never hit 301/500 APPEND_SLASH errors.
urlpatterns = [
    re_path(r"^health/?$", views.health_check, name="health"),
    re_path(r"^geocode/?$", views.geocode, name="geocode"),
    re_path(r"^routes/analyze/?$", views.analyze_routes, name="analyze-routes"),
    re_path(r"^trips/?$", views.list_trips, name="list-trips"),
    re_path(r"^trips/(?P<trip_id>[0-9a-fA-F-]{36})/?$", views.trip_detail, name="trip-detail"),
]
