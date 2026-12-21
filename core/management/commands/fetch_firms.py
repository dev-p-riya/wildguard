import csv
import io
from datetime import datetime, timedelta, timezone as dt_tz

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.geo import cell_center, cell_id, in_state, nearest_district
from core.models import FireDetection

URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{source}/{bbox}/{days}/{start}"


class Command(BaseCommand):
    help = "Download VIIRS 375 m active-fire detections for Uttarakhand from NASA FIRMS."

    def add_arguments(self, p):
        p.add_argument("--source", default="VIIRS_SNPP_NRT",
                       help="VIIRS_SNPP_NRT (live) or VIIRS_SNPP_SP (archive)")
        p.add_argument("--days", type=int, default=3, help="look-back days for a live pull")
        p.add_argument("--start", help="YYYY-MM-DD, for a historical pull")
        p.add_argument("--end", help="YYYY-MM-DD, for a historical pull")

    def handle(self, *a, **o):
        key = settings.FIRMS_MAP_KEY
        if not key:
            raise CommandError("Set FIRMS_MAP_KEY in .env (free key from the FIRMS website).")
        w, s, e, n = settings.STATE_BBOX
        bbox = f"{w},{s},{e},{n}"
        if o["start"]:
            d0 = datetime.strptime(o["start"], "%Y-%m-%d").date()
            d1 = datetime.strptime(o["end"] or o["start"], "%Y-%m-%d").date()
        else:
            d1 = timezone.now().date()
            d0 = d1 - timedelta(days=o["days"] - 1)
        total = 0
        cur = d0
        while cur <= d1:
            span = min(5, (d1 - cur).days + 1)   # the API allows at most 5 days per call
            url = URL.format(key=key, source=o["source"], bbox=bbox, days=span, start=cur)
            r = requests.get(url, timeout=60)
            if r.status_code != 200 or "latitude" not in r.text[:200]:
                self.stderr.write(f"{cur}: skipped ({r.status_code}) {r.text[:80]!r}")
            else:
                total += self._store(r.text, o["source"])
            cur += timedelta(days=span)
        self.stdout.write(self.style.SUCCESS(f"Stored {total} new detections inside Uttarakhand."))

    def _store(self, text, source):
        rows = []
        for r in csv.DictReader(io.StringIO(text)):
            lat, lon = float(r["latitude"]), float(r["longitude"])
            if not in_state(lat, lon):
                continue
            hhmm = r["acq_time"].zfill(4)
            t = datetime.strptime(f"{r['acq_date']} {hhmm}", "%Y-%m-%d %H%M").replace(tzinfo=dt_tz.utc)
            clat, clon = cell_center(lat, lon, settings.GRID_STEP)
            rows.append(FireDetection(
                latitude=lat, longitude=lon, acq_time=t, satellite=source,
                brightness=float(r.get("bright_ti4") or 0) or None,
                frp=float(r.get("frp") or 0) or None,
                confidence=(r.get("confidence") or "n")[0].lower(),
                daynight=r.get("daynight", "D"),
                district=nearest_district(lat, lon), cell=cell_id(clat, clon)))
        before = FireDetection.objects.count()
        FireDetection.objects.bulk_create(rows, ignore_conflicts=True, batch_size=500)
        return FireDetection.objects.count() - before
