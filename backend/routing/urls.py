from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health_check, name="health"),
    path("geocode/", views.geocode, name="geocode"),
    path("routes/analyze/", views.analyze_routes, name="analyze-routes"),
    path("trips/", views.list_trips, name="list-trips"),
    path("trips/<uuid:trip_id>/", views.trip_detail, name="trip-detail"),
]
