"""Build the training table: one row per (grid cell, day).

Label = at least one non-low-confidence VIIRS detection inside the cell on the NEXT day.
"""
import time
from datetime import date

import numpy as np
import pandas as pd
import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.geo import cell_id, grid_cells
from core.models import FireDetection
from core.risk import daily_features, doy_features

API = "https://archive-api.open-meteo.com/v1/archive"
HOURLY = "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,precipitation"


class Command(BaseCommand):
    help = "Download historical weather and join it with stored fire detections -> data/risk_dataset.csv"

    def add_arguments(self, p):
        p.add_argument("--start", default="2019-01-01")
        p.add_argument("--end", default="2025-12-31")

    def handle(self, *a, **o):
        if not FireDetection.objects.filter(is_demo=False).exists():
            raise CommandError("No real detections yet. Run fetch_firms with --start/--end first.")
        cells = grid_cells(settings.GRID_STEP)
        start, end = o["start"], o["end"]
        fires = pd.DataFrame(list(FireDetection.objects.filter(is_demo=False)
                                  .exclude(confidence="l").values("cell", "acq_time")))
        fires["day"] = pd.to_datetime(fires["acq_time"]).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None).dt.normalize()
        counts = fires.groupby(["cell", "day"]).size().rename("n").reset_index()

        frames = []
        for i in range(0, len(cells), 10):
            chunk = cells[i:i + 10]
            for yr in range(int(start[:4]), int(end[:4]) + 1):
                params = {"latitude": ",".join(str(c[0]) for c in chunk),
                          "longitude": ",".join(str(c[1]) for c in chunk),
                          "start_date": f"{yr}-01-01" if yr > int(start[:4]) else start,
                          "end_date": f"{yr}-12-31" if yr < int(end[:4]) else end,
                          "hourly": HOURLY, "timezone": "Asia/Kolkata", "wind_speed_unit": "kmh"}
                for attempt in range(4):
                    r = requests.get(API, params=params, timeout=180)
                    if r.status_code == 429:
                        time.sleep(30 * (attempt + 1)); continue
                    r.raise_for_status(); break
                data = r.json(); data = data if isinstance(data, list) else [data]
                for (lat, lon), item in zip(chunk, data):
                    h = pd.DataFrame(item["hourly"]); h["time"] = pd.to_datetime(h["time"])
                    df = daily_features(h.set_index("time"))
                    df["cell"] = cell_id(lat, lon); df["elevation"] = item.get("elevation", 0)
                    frames.append(df.reset_index(names="day"))
                self.stdout.write(f"cells {i}-{i+len(chunk)} year {yr} done")
        ds = pd.concat(frames, ignore_index=True)
        # rain_7d / dry_days were computed per year chunk; recompute across the full series
        ds = ds.sort_values(["cell", "day"])
        ds = ds.merge(counts, on=["cell", "day"], how="left").fillna({"n": 0})
        g = ds.groupby("cell")["n"]
        ds["fires_1d"] = ds["n"]
        ds["fires_7d"] = g.transform(lambda s: s.rolling(7, min_periods=1).sum())
        ds["fires_30d"] = g.transform(lambda s: s.rolling(30, min_periods=1).sum())
        ds["label"] = (g.shift(-1).fillna(0) > 0).astype(int)
        sc = ds["day"].apply(lambda d: doy_features(d.date()))
        ds["sin_doy"] = [s[0] for s in sc]; ds["cos_doy"] = [s[1] for s in sc]
        ds = ds.dropna(subset=["temp_max", "rh_min", "wind_max"])
        out = settings.DATA_DIR / "risk_dataset.csv"
        ds.drop(columns=["n"]).to_csv(out, index=False)
        self.stdout.write(self.style.SUCCESS(
            f"{len(ds)} rows, positive rate {ds['label'].mean():.3%} -> {out}"))
