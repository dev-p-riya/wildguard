import json

import joblib
import numpy as np
import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from core.models import ModelRun
from core.risk import HISTORY_FEATURES, LABELS, MODEL_FILE, WEATHER_FEATURES


def make_models():
    return {
        "Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, class_weight="balanced")),
        "Random Forest": RandomForestClassifier(n_estimators=150, max_depth=12, min_samples_leaf=10,
                                                class_weight="balanced_subsample", n_jobs=-1, random_state=7),
        "Gradient Boosting": HistGradientBoostingClassifier(max_depth=6, learning_rate=0.08,
                                                           max_iter=250, random_state=7),
    }


def best_threshold(y, p):
    best_t, best_f = 0.5, -1
    for t in np.unique(np.quantile(p, np.linspace(0.5, 0.999, 120))):
        f = f1_score(y, p >= t, zero_division=0)
        if f > best_f:
            best_t, best_f = float(t), f
    return best_t


def evaluate(y, p, t):
    pred = p >= t
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"precision": round(precision_score(y, pred, zero_division=0), 4),
            "recall": round(recall_score(y, pred, zero_division=0), 4),
            "f1": round(f1_score(y, pred, zero_division=0), 4),
            "roc_auc": round(roc_auc_score(y, p), 4),
            "pr_auc": round(average_precision_score(y, p), 4),
            "threshold": round(t, 4), "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}


class Command(BaseCommand):
    help = "Train and compare risk models with a time-based split, then save the best weather-only model."

    def add_arguments(self, p):
        p.add_argument("--dataset", default=str(settings.DATA_DIR / "risk_dataset.csv"))
        p.add_argument("--val-from", default="2023-01-01")
        p.add_argument("--test-from", default="2024-07-01")
        p.add_argument("--demo", action="store_true", help="mark results as synthetic demo output")

    def handle(self, *a, **o):
        try:
            ds = pd.read_csv(o["dataset"], parse_dates=["day"])
        except FileNotFoundError:
            raise CommandError("Dataset not found. Run build_dataset first (or seed_demo for a demo).")
        tr = ds[ds["day"] < o["val_from"]]
        va = ds[(ds["day"] >= o["val_from"]) & (ds["day"] < o["test_from"])]
        te = ds[ds["day"] >= o["test_from"]]
        self.stdout.write(f"train {len(tr)}  val {len(va)}  test {len(te)}  "
                          f"positive rate {ds['label'].mean():.2%}")
        sets = {"weather_only": WEATHER_FEATURES, "weather_plus_fire_history": WEATHER_FEATURES + HISTORY_FEATURES}
        results, fitted = {}, {}
        for set_name, feats in sets.items():
            for name, model in make_models().items():
                model.fit(tr[feats], tr["label"])
                pv = model.predict_proba(va[feats])[:, 1]
                t = best_threshold(va["label"], pv)
                pt = model.predict_proba(te[feats])[:, 1]
                m = evaluate(te["label"], pt, t)
                m["val_pr_auc"] = round(average_precision_score(va["label"], pv), 4)
                results[f"{set_name}|{name}"] = m
                fitted[(set_name, name)] = (model, feats, pv, t)
                self.stdout.write(f"{set_name:28s}{name:20s} recall {m['recall']:.2f} prec {m['precision']:.2f} "
                                  f"f1 {m['f1']:.2f} pr-auc {m['pr_auc']:.3f}")
        # persistence baseline: "a fire burned in this cell today, so one will tomorrow"
        base = (te["fires_1d"] > 0).astype(int)
        results["baseline|Persistence (fire today)"] = {
            "precision": round(precision_score(te["label"], base, zero_division=0), 4),
            "recall": round(recall_score(te["label"], base, zero_division=0), 4),
            "f1": round(f1_score(te["label"], base, zero_division=0), 4)}

        # deploy the best weather-only model (risk is separate from detection)
        cands = [(v[2], k) for k, v in fitted.items() if k[0] == "weather_only"]
        best_key = max((k for _, k in cands), key=lambda k: results[f"{k[0]}|{k[1]}"]["val_pr_auc"])
        model, feats, pv, thr = fitted[best_key]
        edges = [float(np.quantile(pv, q)) for q in (0.80, 0.95, 0.99)]
        medians = {f: float(tr[f].median()) for f in feats}
        joblib.dump({"model": model, "features": feats, "edges": edges, "medians": medians,
                     "name": best_key[1], "threshold": thr}, settings.DATA_DIR / MODEL_FILE)

        # permutation importance on the test set for the deployed model
        from sklearn.inspection import permutation_importance
        sample = te.sample(min(len(te), 20000), random_state=1)
        pi = permutation_importance(model, sample[feats], sample["label"], scoring="average_precision",
                                    n_repeats=3, random_state=1, n_jobs=-1)
        merged = {}
        for f, v in zip(feats, pi.importances_mean):
            merged[LABELS.get(f, f)] = merged.get(LABELS.get(f, f), 0) + float(v)
        imp = sorted([{"label": k, "importance": round(v, 5)} for k, v in merged.items()],
                     key=lambda r: -r["importance"])

        ModelRun.objects.create(best_model=best_key[1], metrics=results, importance=imp, is_demo=o["demo"],
                                meta={"rows": len(ds), "train": len(tr), "val": len(va), "test": len(te),
                                      "positive_rate": round(float(ds["label"].mean()), 5),
                                      "val_from": o["val_from"], "test_from": o["test_from"],
                                      "first_day": str(ds["day"].min().date()), "last_day": str(ds["day"].max().date()),
                                      "band_edges": edges})
        self.stdout.write(self.style.SUCCESS(f"Deployed: {best_key[1]} (weather-only). Saved to data/{MODEL_FILE}"))
