"""Feature engineering, model loading, banding and per-cell explanations."""
import math
from datetime import date

import joblib
import numpy as np
import pandas as pd
from django.conf import settings

WEATHER_FEATURES = ["temp_max", "rh_min", "wind_max", "rain_1d", "rain_7d", "dry_days",
                    "elevation", "sin_doy", "cos_doy"]
HISTORY_FEATURES = ["fires_7d", "fires_30d"]

LABELS = {
    "temp_max": "High daytime temperature", "rh_min": "Low humidity",
    "wind_max": "Strong wind", "rain_1d": "No rain today", "rain_7d": "Little rain this week",
    "dry_days": "Long dry spell", "elevation": "Elevation band",
    "sin_doy": "Time of year", "cos_doy": "Time of year",
    "fires_7d": "Recent fires nearby (7 d)", "fires_30d": "Recent fires nearby (30 d)",
}

BAND_ORDER = ["low", "moderate", "high", "critical"]
MODEL_FILE = "risk_model.joblib"


def doy_features(day):
    d = day.timetuple().tm_yday if isinstance(day, date) else int(day)
    ang = 2 * math.pi * d / 365.25
    return math.sin(ang), math.cos(ang)


def daily_features(hourly: pd.DataFrame) -> pd.DataFrame:
    """hourly: index=DatetimeIndex(local time); columns temperature_2m, relative_humidity_2m,
    wind_speed_10m, wind_direction_10m, precipitation. Returns one row per day."""
    h = hourly.copy()
    g = h.resample("D")
    out = pd.DataFrame({
        "temp_max": g["temperature_2m"].max(),
        "rh_min": g["relative_humidity_2m"].min(),
        "wind_max": g["wind_speed_10m"].max(),
        "wind_dir": g["wind_direction_10m"].mean(),
        "rain_1d": g["precipitation"].sum(),
    })
    out["rain_7d"] = out["rain_1d"].rolling(7, min_periods=1).sum()
    wet_day = out.index.to_series().where(out["rain_1d"] >= 2.5)
    last_wet = wet_day.ffill()
    out["dry_days"] = (out.index.to_series() - last_wet).dt.days.fillna(30).clip(upper=30)
    return out


def load_bundle():
    p = settings.DATA_DIR / MODEL_FILE
    return joblib.load(p) if p.exists() else None


def band_for(score, edges):
    b = 0
    for i, e in enumerate(edges):
        if score >= e:
            b = i + 1
    return BAND_ORDER[b]


def explain(bundle, row: dict, top=3):
    """Perturbation explanation: swap each feature for its training median and see how
    much the score drops. Simple, model-agnostic, and easy to defend in a viva."""
    feats = bundle["features"]
    x = pd.DataFrame([[row[f] for f in feats]], columns=feats)
    base = float(bundle["model"].predict_proba(x)[0, 1])
    effects = []
    for f in feats:
        y = x.copy()
        y[f] = bundle["medians"][f]
        effects.append((base - float(bundle["model"].predict_proba(y)[0, 1]), f))
    effects.sort(reverse=True)
    seen, drivers = set(), []
    for eff, f in effects:
        label = LABELS.get(f, f)
        if eff <= 0 or label in seen:
            continue
        seen.add(label)
        drivers.append({"feature": f, "label": label, "value": round(float(row[f]), 1),
                        "effect": round(eff, 4)})
        if len(drivers) == top:
            break
    return base, drivers
