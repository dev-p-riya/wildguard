from django.contrib import admin
from .models import Alert, FireDetection, ModelRun, RiskPrediction, WeatherReading

for m in (Alert, FireDetection, ModelRun, RiskPrediction, WeatherReading):
    admin.site.register(m)
