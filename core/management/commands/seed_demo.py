"""Fill the database with SYNTHETIC data so the dashboard can be shown without any API keys.
Every row is flagged is_demo=True and the site shows a visible banner while demo rows exist.
Never quote numbers from this data in the report."""
import math
from datetime import date, datetime, timedelta, timezone as dt_tz

import numpy as np
import pandas as pd
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from core.geo import cell_id, grid_cells, nearest_district
from core.models import Alert, FireDetection, ModelRun, RiskPrediction, WeatherReading
from core.risk import doy_features

MONTH_W = [.3, .6, 1.5, 3, 4, 3, .3, .1, .1, .4, .6, .3]


def elev(lat, lon, rng):
    return max(180, 250 + (lat - 28.8) * 950 + rng.normal(0, 250))


class Command(BaseCommand):
    help = "Create synthetic demo data (flagged is_demo) and run the full pipeline on it."

    def add_arguments(self, p):
        p.add_argument("--season", choices=["fire", "winter"], default="fire")

    def handle(self, *a, **o):
        rng = np.random.default_rng(11)
        for m in (Alert, ModelRun, RiskPrediction, WeatherReading, FireDetection):
            m.objects.filter(is_demo=True).delete()
        cells = grid_cells(settings.GRID_STEP)
        today = date.today()

        # 1) weather today
        fire = o["season"] == "fire"
        for lat, lon in cells:
            e = elev(lat, lon, rng)
            base_t = (36 if fire else 22) - e / 160
            WeatherReading.objects.create(
                cell=cell_id(lat, lon), latitude=lat, longitude=lon, district=nearest_district(lat, lon),
                day=today, temp_max=base_t + rng.normal(0, 2), rh_min=max(6, (18 if fire else 40) + e / 120 + rng.normal(0, 6)),
                wind_max=max(3, rng.normal(22 if fire else 12, 6)), wind_dir=rng.uniform(200, 320),
                rain_1d=0, rain_7d=max(0, rng.normal(0.5 if fire else 6, 1.5)),
                dry_days=min(30, max(0, rng.normal(26 if fire else 12, 5))), elevation=e, is_demo=True)

        # 2) detections: seasonal history + a recent cluster
        rows = []
        mid = [c for c in cells if 400 < elev(c[0], c[1], np.random.default_rng(1)) < 2200] or cells
        for yr in range(2022, today.year + 1):
            for _ in range(900):
                m = rng.choice(12, p=np.array(MONTH_W) / sum(MONTH_W)) + 1
                d = date(yr, m, int(rng.integers(1, 28)))
                if d > today: continue
                lat, lon = mid[rng.integers(len(mid))]
                rows.append((d, lat + rng.uniform(-.12, .12), lon + rng.uniform(-.12, .12)))
        for k in range(70):
            d = today - timedelta(days=int(rng.exponential(5)) % 30)
            lat, lon = mid[rng.integers(len(mid))]
            rows.append((d, lat + rng.uniform(-.1, .1), lon + rng.uniform(-.1, .1)))
        seen = set()
        objs = []
        for d, lat, lon in rows:
            t = datetime(d.year, d.month, d.day, int(rng.choice([8, 9, 20, 21])), int(rng.integers(0, 59)), tzinfo=dt_tz.utc)
            k = (round(lat, 4), round(lon, 4), t)
            if k in seen: continue
            seen.add(k)
            conf = rng.choice(["l", "n", "h"], p=[.2, .55, .25])
            c = (math.floor(lat / .25) * .25 + .125, math.floor(lon / .25) * .25 + .125)
            objs.append(FireDetection(latitude=lat, longitude=lon, acq_time=t, satellite="VIIRS_SNPP",
                                      brightness=float(rng.normal(340, 12)), frp=float(rng.lognormal(1.8, .8)),
                                      confidence=conf, daynight="D" if t.hour < 15 else "N",
                                      district=nearest_district(lat, lon), cell=cell_id(*c), is_demo=True))
        FireDetection.objects.bulk_create(objs, batch_size=500)

        # 3) synthetic training table with a plausible weather -> fire relationship
        days = pd.date_range("2019-01-01", "2025-12-31")
        n = len(cells)
        D = np.repeat(days.values, n)
        cell_idx = np.tile(np.arange(n), len(days))
        elevs = np.array([elev(c[0], c[1], np.random.default_rng(i)) for i, c in enumerate(cells)])
        month = pd.DatetimeIndex(D).month.values
        season = np.array(MONTH_W)[month - 1]
        e = elevs[cell_idx]
        temp = 12 + season * 4 + 14 - e / 220 + rng.normal(0, 3, len(D))
        rh = np.clip(70 - season * 9 + e / 90 + rng.normal(0, 12, len(D)), 5, 100)
        wind = np.clip(rng.normal(12 + season, 5, len(D)), 1, 60)
        rain7 = np.clip(rng.gamma(1.0, 14 - season * 2.5, len(D)) - 3, 0, None)
        dry = np.clip(rng.normal(6 + season * 6, 6, len(D)), 0, 30)
        z = -9 + 0.11 * (temp - 20) - 0.045 * (rh - 40) + 0.03 * (wind - 12) - 0.04 * rain7 + 0.05 * dry + 0.6 * season
        p = 1 / (1 + np.exp(-z))
        label = (rng.random(len(D)) < p).astype(int)
        sin_, cos_ = zip(*[doy_features(int(x)) for x in pd.DatetimeIndex(D).dayofyear.values])
        f7 = rng.poisson(label.mean() * 7, len(D)) + label * 2
        ds = pd.DataFrame(dict(day=D, cell=cell_idx, temp_max=temp, rh_min=rh, wind_max=wind,
                               rain_1d=np.where(rain7 > 8, 5, 0), rain_7d=rain7, dry_days=dry, elevation=e,
                               sin_doy=sin_, cos_doy=cos_, fires_7d=f7, fires_30d=f7 * 3, fires_1d=(f7 > 2).astype(int), label=label))
        out = settings.DATA_DIR / "risk_dataset_demo.csv"
        ds.to_csv(out, index=False)
        self.stdout.write(f"demo dataset: {len(ds)} rows, positive rate {label.mean():.2%}")

        call_command("train_risk", dataset=str(out), demo=True, val_from="2023-01-01", test_from="2024-07-01")
        call_command("score_risk")
        call_command("run_alerts")
