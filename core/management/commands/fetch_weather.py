from datetime import timedelta

import pandas as pd
import requests
from django.conf import settings
from django.core.management.base import BaseCommand

from core.geo import cell_id, grid_cells, nearest_district
from core.models import WeatherReading
from core.risk import daily_features

API = "https://api.open-meteo.com/v1/forecast"
HOURLY = "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,precipitation"


class Command(BaseCommand):
    help = "Pull the last 30 days of weather for every grid cell from Open-Meteo (no API key needed)."

    def handle(self, *a, **o):
        cells = grid_cells(settings.GRID_STEP)
        saved = 0
        for i in range(0, len(cells), 20):
            chunk = cells[i:i + 20]
            params = {"latitude": ",".join(str(c[0]) for c in chunk),
                      "longitude": ",".join(str(c[1]) for c in chunk),
                      "hourly": HOURLY, "past_days": 30, "forecast_days": 1,
                      "timezone": "Asia/Kolkata", "wind_speed_unit": "kmh"}
            r = requests.get(API, params=params, timeout=90)
            r.raise_for_status()
            data = r.json()
            data = data if isinstance(data, list) else [data]
            for (lat, lon), item in zip(chunk, data):
                h = pd.DataFrame(item["hourly"])
                h["time"] = pd.to_datetime(h["time"])
                h = h.set_index("time").dropna(how="all")
                day = daily_features(h).iloc[-1]
                d = day.name.date()
                WeatherReading.objects.update_or_create(
                    cell=cell_id(lat, lon), day=d, defaults=dict(
                        latitude=lat, longitude=lon, district=nearest_district(lat, lon),
                        temp_max=float(day.temp_max), rh_min=float(day.rh_min),
                        wind_max=float(day.wind_max), wind_dir=float(day.wind_dir),
                        rain_1d=float(day.rain_1d), rain_7d=float(day.rain_7d),
                        dry_days=float(day.dry_days), elevation=float(item.get("elevation", 0)),
                        is_demo=False))
                saved += 1
        self.stdout.write(self.style.SUCCESS(f"Weather features saved for {saved} cells."))
