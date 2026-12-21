from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.models import FireDetection, RiskPrediction, WeatherReading
from core.risk import band_for, doy_features, explain, load_bundle


class Command(BaseCommand):
    help = "Score every grid cell using the latest weather features and the deployed model."

    def handle(self, *a, **o):
        bundle = load_bundle()
        if not bundle:
            raise CommandError("No trained model. Run train_risk first.")
        latest = WeatherReading.objects.order_by("-day").first()
        if not latest:
            raise CommandError("No weather yet. Run fetch_weather first.")
        day = latest.day
        now = timezone.now()
        n = 0
        for w in WeatherReading.objects.filter(day=day):
            sin_d, cos_d = doy_features(day)
            row = dict(temp_max=w.temp_max, rh_min=w.rh_min, wind_max=w.wind_max, rain_1d=w.rain_1d,
                       rain_7d=w.rain_7d, dry_days=w.dry_days, elevation=w.elevation,
                       sin_doy=sin_d, cos_doy=cos_d,
                       fires_7d=FireDetection.objects.filter(cell=w.cell, acq_time__gte=now - timedelta(days=7)).exclude(confidence="l").count(),
                       fires_30d=FireDetection.objects.filter(cell=w.cell, acq_time__gte=now - timedelta(days=30)).exclude(confidence="l").count())
            score, drivers = explain(bundle, row)
            RiskPrediction.objects.update_or_create(
                cell=w.cell, day=day, defaults=dict(
                    latitude=w.latitude, longitude=w.longitude, district=w.district, score=score,
                    band=band_for(score, bundle["edges"]), drivers=drivers,
                    model_name=bundle["name"], is_demo=w.is_demo))
            n += 1
        self.stdout.write(self.style.SUCCESS(f"Scored {n} cells for {day}."))
