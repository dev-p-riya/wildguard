from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.geo import grid_cells, in_state, nearest_district
from core.models import Alert, FireDetection, RiskPrediction
from core.risk import band_for


class GeoTests(TestCase):
    def test_dehradun_is_inside(self):
        self.assertTrue(in_state(30.32, 78.03))

    def test_delhi_is_outside(self):
        self.assertFalse(in_state(28.61, 77.21))

    def test_district_lookup(self):
        self.assertEqual(nearest_district(30.32, 78.03), "Dehradun")

    def test_grid_has_cells(self):
        self.assertGreater(len(grid_cells(0.25)), 50)


class RiskTests(TestCase):
    def test_band_edges(self):
        edges = [0.1, 0.3, 0.6]
        self.assertEqual(band_for(0.05, edges), "low")
        self.assertEqual(band_for(0.1, edges), "moderate")
        self.assertEqual(band_for(0.4, edges), "high")
        self.assertEqual(band_for(0.9, edges), "critical")


class AlertTests(TestCase):
    def _fire(self, conf, frp):
        return FireDetection.objects.create(
            latitude=30.1, longitude=78.5, acq_time=timezone.now() - timedelta(hours=2),
            confidence=conf, frp=frp, district="Pauri Garhwal", cell="30.125_78.625")

    def test_high_confidence_creates_alert_once(self):
        self._fire("h", 35)
        call_command("run_alerts"); call_command("run_alerts")
        self.assertEqual(Alert.objects.count(), 1)
        self.assertEqual(Alert.objects.first().severity, "critical")

    def test_low_confidence_is_ignored(self):
        self._fire("l", 50)
        call_command("run_alerts")
        self.assertEqual(Alert.objects.count(), 0)


class PageTests(TestCase):
    def test_pages_load_empty(self):
        for name in ("overview", "map", "risk", "weather", "analytics", "alerts", "reports", "method"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_apis_and_csv(self):
        for u in ("/api/summary/", "/api/risk/", "/api/detections/", "/api/analytics/", "/reports/alerts.csv"):
            self.assertEqual(self.client.get(u).status_code, 200, u)

    def test_acknowledge(self):
        a = Alert.objects.create(kind="risk", severity="high", latitude=30, longitude=79, message="x", key="k1")
        self.client.post(reverse("ack", args=[a.pk]))
        a.refresh_from_db()
        self.assertTrue(a.acknowledged)
