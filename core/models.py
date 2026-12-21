from django.db import models


class FireDetection(models.Model):
    """One satellite hotspot (a VIIRS 375 m pixel flagged by the active-fire algorithm)."""
    latitude = models.FloatField()
    longitude = models.FloatField()
    acq_time = models.DateTimeField(db_index=True)
    satellite = models.CharField(max_length=24, default="VIIRS_SNPP")
    brightness = models.FloatField(null=True, blank=True)   # I-4 brightness temperature (K)
    frp = models.FloatField(null=True, blank=True)          # fire radiative power (MW)
    confidence = models.CharField(max_length=1, default="n")  # l / n / h
    daynight = models.CharField(max_length=1, default="D")
    district = models.CharField(max_length=40, blank=True)
    cell = models.CharField(max_length=24, blank=True, db_index=True)
    is_demo = models.BooleanField(default=False)

    class Meta:
        ordering = ["-acq_time"]
        unique_together = ("latitude", "longitude", "acq_time", "satellite")

    def __str__(self):
        return f"{self.satellite} {self.latitude:.3f},{self.longitude:.3f} {self.acq_time:%Y-%m-%d %H:%M}"


class WeatherReading(models.Model):
    """Latest weather features for a grid cell (one row per cell per day)."""
    cell = models.CharField(max_length=24, db_index=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    district = models.CharField(max_length=40, blank=True)
    day = models.DateField(db_index=True)
    temp_max = models.FloatField()
    rh_min = models.FloatField()
    wind_max = models.FloatField()
    wind_dir = models.FloatField(default=0)
    rain_1d = models.FloatField(default=0)
    rain_7d = models.FloatField(default=0)
    dry_days = models.FloatField(default=0)
    elevation = models.FloatField(default=0)
    is_demo = models.BooleanField(default=False)

    class Meta:
        unique_together = ("cell", "day")


class RiskPrediction(models.Model):
    cell = models.CharField(max_length=24, db_index=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    district = models.CharField(max_length=40, blank=True)
    day = models.DateField(db_index=True)
    score = models.FloatField()
    band = models.CharField(max_length=10)   # low / moderate / high / critical
    drivers = models.JSONField(default=list)  # top factors for this cell
    model_name = models.CharField(max_length=40, blank=True)
    is_demo = models.BooleanField(default=False)

    class Meta:
        unique_together = ("cell", "day")


class Alert(models.Model):
    SEVERITY = [("low", "Low"), ("moderate", "Moderate"), ("high", "High"), ("critical", "Critical")]
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    kind = models.CharField(max_length=12)  # detection / risk
    severity = models.CharField(max_length=10, choices=SEVERITY)
    latitude = models.FloatField()
    longitude = models.FloatField()
    district = models.CharField(max_length=40, blank=True)
    message = models.TextField()
    key = models.CharField(max_length=60, unique=True)   # stops duplicate alerts
    acknowledged = models.BooleanField(default=False)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    channel = models.CharField(max_length=20, default="dashboard")
    notified = models.BooleanField(default=False)
    is_demo = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created"]


class ModelRun(models.Model):
    created = models.DateTimeField(auto_now_add=True)
    best_model = models.CharField(max_length=40)
    metrics = models.JSONField(default=dict)
    importance = models.JSONField(default=list)
    meta = models.JSONField(default=dict)
    is_demo = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created"]
