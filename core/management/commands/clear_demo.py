from django.core.management.base import BaseCommand

from core.models import Alert, FireDetection, ModelRun, RiskPrediction, WeatherReading


class Command(BaseCommand):
    help = "Delete every synthetic demo row so only real data remains."

    def handle(self, *a, **o):
        for m in (Alert, ModelRun, RiskPrediction, WeatherReading, FireDetection):
            n, _ = m.objects.filter(is_demo=True).delete()
            self.stdout.write(f"{m.__name__}: removed {n}")
