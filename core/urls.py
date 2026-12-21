from django.urls import path
from . import views

urlpatterns = [
    path("", views.overview, name="overview"),
    path("map/", views.fire_map, name="map"),
    path("risk/", views.risk, name="risk"),
    path("weather/", views.weather, name="weather"),
    path("analytics/", views.analytics, name="analytics"),
    path("alerts/", views.alerts, name="alerts"),
    path("alerts/<int:pk>/ack/", views.ack_alert, name="ack"),
    path("reports/", views.reports, name="reports"),
    path("reports/<str:kind>.csv", views.export_csv, name="export"),
    path("method/", views.method, name="method"),
    path("api/detections/", views.api_detections),
    path("api/risk/", views.api_risk),
    path("api/summary/", views.api_summary),
    path("api/analytics/", views.api_analytics),
]
