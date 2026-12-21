from datetime import timedelta

import requests
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import Alert, FireDetection, RiskPrediction


def send_telegram(text):
    if not (settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID):
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
                          data={"chat_id": settings.TELEGRAM_CHAT_ID, "text": text}, timeout=15)
        return r.ok
    except requests.RequestException:
        return False


class Command(BaseCommand):
    help = "Turn fresh high-confidence detections and critical-risk cells into alerts (and notify)."

    def handle(self, *a, **o):
        since = timezone.now() - timedelta(hours=24)
        new = []
        cells = {}
        for d in FireDetection.objects.filter(acq_time__gte=since, confidence="h"):
            cells.setdefault(d.cell, []).append(d)
        for cell, ds in cells.items():
            top = max(ds, key=lambda x: x.frp or 0)
            frp = top.frp or 0
            sev = "critical" if frp >= 30 else "high" if frp >= 10 else "moderate"
            key = f"det:{cell}:{top.acq_time.date()}"
            msg = (f"Satellite hotspot near {top.district or 'Uttarakhand'} "
                   f"({top.latitude:.3f}, {top.longitude:.3f}), {len(ds)} high-confidence pixel(s), "
                   f"peak FRP {frp:.1f} MW, seen {top.acq_time:%d %b %H:%M} UTC.")
            a, made = Alert.objects.get_or_create(key=key, defaults=dict(
                kind="detection", severity=sev, latitude=top.latitude, longitude=top.longitude,
                district=top.district, message=msg, is_demo=top.is_demo))
            if made: new.append(a)
        latest = RiskPrediction.objects.order_by("-day").first()
        if latest:
            for r in RiskPrediction.objects.filter(day=latest.day, band="critical"):
                why = ", ".join(x["label"].lower() for x in r.drivers) or "weather conditions"
                a, made = Alert.objects.get_or_create(key=f"risk:{r.cell}:{r.day}", defaults=dict(
                    kind="risk", severity="critical", latitude=r.latitude, longitude=r.longitude,
                    district=r.district, is_demo=r.is_demo,
                    message=f"Critical fire-risk conditions in {r.district} cell ({r.latitude:.2f}, {r.longitude:.2f}): {why}."))
                if made: new.append(a)
        for a in new:
            if send_telegram(f"WildGuard [{a.severity.upper()}] {a.message}"):
                a.channel, a.notified = "telegram", True
                a.save(update_fields=["channel", "notified"])
        self.stdout.write(self.style.SUCCESS(f"{len(new)} new alert(s)."))
