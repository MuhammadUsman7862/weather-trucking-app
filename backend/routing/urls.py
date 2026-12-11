from django.urls import path

from . import views

urlpatterns = [
    path("health", views.HealthView.as_view(), name="health"),
    path("places/suggest", views.PlaceSuggestView.as_view(), name="places-suggest"),
    path("trips/plan", views.TripPlanView.as_view(), name="trips-plan"),
    path("trips/<str:trip_id>", views.TripDetailView.as_view(), name="trips-detail"),
    path("trips/<str:trip_id>/heatmap", views.TripHeatmapView.as_view(), name="trips-heatmap"),
]
