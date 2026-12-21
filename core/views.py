import csv
from collections import Counter
from datetime import timedelta

from django.conf import settings
from django.db.models import Avg, Count, Max
from django.db.models.functions import TruncMonth
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .geo import DISTRICTS, STATE_POLYGON
from .models import Alert, FireDetection, ModelRun, RiskPrediction, WeatherReading

BAND_RANK = {"low": 0, "moderate": 1, "high": 2, "critical": 3}


def _latest_risk():
    last = RiskPrediction.objects.order_by("-day").first()
    return RiskPrediction.objects.filter(day=last.day) if last else RiskPrediction.objects.none()


def _summary():
    now = timezone.now()
    risk = list(_latest_risk())
    bands = Counter(r.band for r in risk)
    return {
        "det_24h": FireDetection.objects.filter(acq_time__gte=now - timedelta(hours=24)).count(),
        "det_7d": FireDetection.objects.filter(acq_time__gte=now - timedelta(days=7)).count(),
        "det_total": FireDetection.objects.count(),
        "open_alerts": Alert.objects.filter(acknowledged=False).count(),
        "critical": bands.get("critical", 0), "high": bands.get("high", 0),
        "moderate": bands.get("moderate", 0), "low": bands.get("low", 0),
        "cells": len(risk), "risk_day": risk[0].day.isoformat() if risk else None,
    }


def overview(request):
    s = _summary()
    now = timezone.now()
    recent = Alert.objects.all()[:7]
    top = sorted(_latest_risk(), key=lambda r: -r.score)[:5]
    run = ModelRun.objects.first()
    return render(request, "core/overview.html", {"page": "overview", "s": s, "recent": recent,
                                                  "top": top, "run": run,
                                                  "state": [[la, lo] for lo, la in STATE_POLYGON]})


def fire_map(request):
    return render(request, "core/map.html", {"page": "map", "state": [[la, lo] for lo, la in STATE_POLYGON]})


def risk(request):
    rows = sorted(_latest_risk(), key=lambda r: -r.score)
    by_d = {}
    for r in rows:
        d = by_d.setdefault(r.district, {"district": r.district, "cells": 0, "max": 0, "sum": 0, "band": "low"})
        d["cells"] += 1; d["sum"] += r.score; d["max"] = max(d["max"], r.score)
        if BAND_RANK[r.band] > BAND_RANK[d["band"]]: d["band"] = r.band
    districts = sorted(({**d, "avg": d["sum"] / d["cells"]} for d in by_d.values()), key=lambda d: -d["max"])
    return render(request, "core/risk.html", {"page": "risk", "rows": rows[:12], "districts": districts, "s": _summary()})


def weather(request):
    last = WeatherReading.objects.order_by("-day").first()
    qs = WeatherReading.objects.filter(day=last.day) if last else WeatherReading.objects.none()
    agg = {}
    for w in qs:
        a = agg.setdefault(w.district, {"n": 0, "t": 0, "rh": 0, "wind": 0, "rain": 0, "dry": 0})
        a["n"] += 1; a["t"] += w.temp_max; a["rh"] += w.rh_min; a["wind"] += w.wind_max
        a["rain"] += w.rain_7d; a["dry"] += w.dry_days
    cards = [{"district": d, "temp": a["t"] / a["n"], "rh": a["rh"] / a["n"], "wind": a["wind"] / a["n"],
              "rain": a["rain"] / a["n"], "dry": a["dry"] / a["n"]} for d, a in sorted(agg.items())]
    return render(request, "core/weather.html", {"page": "weather", "cards": cards, "day": last.day if last else None})


def analytics(request):
    return render(request, "core/analytics.html", {"page": "analytics"})


def alerts(request):
    sev = request.GET.get("severity", "")
    qs = Alert.objects.all()
    if sev: qs = qs.filter(severity=sev)
    return render(request, "core/alerts.html", {"page": "alerts", "alerts": qs[:100], "sev": sev,
                                                "open": Alert.objects.filter(acknowledged=False).count()})


@require_POST
def ack_alert(request, pk):
    a = get_object_or_404(Alert, pk=pk)
    a.acknowledged, a.acknowledged_at = True, timezone.now()
    a.save(update_fields=["acknowledged", "acknowledged_at"])
    return redirect(request.POST.get("next") or "alerts")


def reports(request):
    return render(request, "core/reports.html", {"page": "reports", "s": _summary(),
                                                 "now": timezone.now(), "run": ModelRun.objects.first()})


def method(request):
    run = ModelRun.objects.first()
    table = []
    if run:
        run.meta["positive_pct"] = round(run.meta.get("positive_rate", 0) * 100, 2)
        top = max([i["importance"] for i in run.importance] + [1e-9])
        for i in run.importance:
            i["bar"] = max(2, round(100 * max(i["importance"], 0) / top))
        for k, m in run.metrics.items():
            fs, name = k.split("|")
            table.append({"set": fs.replace("_", " "), "model": name, **m})
    return render(request, "core/method.html", {"page": "method", "run": run, "table": table})


def export_csv(request, kind):
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = f'attachment; filename="wildguard_{kind}.csv"'
    w = csv.writer(resp)
    if kind == "detections":
        w.writerow(["time_utc", "latitude", "longitude", "district", "confidence", "frp_mw", "brightness_k", "satellite", "demo"])
        for d in FireDetection.objects.all()[:50000]:
            w.writerow([d.acq_time.isoformat(), d.latitude, d.longitude, d.district, d.confidence, d.frp, d.brightness, d.satellite, d.is_demo])
    elif kind == "risk":
        w.writerow(["day", "district", "latitude", "longitude", "score", "band", "top_drivers", "demo"])
        for r in _latest_risk():
            w.writerow([r.day, r.district, r.latitude, r.longitude, round(r.score, 4), r.band, "; ".join(x["label"] for x in r.drivers), r.is_demo])
    elif kind == "alerts":
        w.writerow(["created", "kind", "severity", "district", "latitude", "longitude", "message", "acknowledged", "channel", "demo"])
        for a in Alert.objects.all():
            w.writerow([a.created.isoformat(), a.kind, a.severity, a.district, a.latitude, a.longitude, a.message, a.acknowledged, a.channel, a.is_demo])
    else:
        return HttpResponse(status=404)
    return resp


# ---------- JSON ----------
def api_detections(request):
    hours = int(request.GET.get("hours", 168))
    since = timezone.now() - timedelta(hours=hours)
    data = [{"lat": d.latitude, "lon": d.longitude, "t": d.acq_time.strftime("%d %b %Y %H:%M UTC"),
             "conf": d.confidence, "frp": round(d.frp or 0, 1), "district": d.district, "sat": d.satellite}
            for d in FireDetection.objects.filter(acq_time__gte=since)[:3000]]
    return JsonResponse({"count": len(data), "results": data})


def api_risk(request):
    step = settings.GRID_STEP / 2
    data = [{"lat": r.latitude, "lon": r.longitude, "step": step, "score": round(r.score, 4), "band": r.band,
             "district": r.district, "drivers": r.drivers} for r in _latest_risk()]
    return JsonResponse({"count": len(data), "results": data})


def api_summary(request):
    return JsonResponse(_summary())


def api_analytics(request):
    monthly = (FireDetection.objects.annotate(m=TruncMonth("acq_time")).values("m").annotate(n=Count("id")).order_by("m"))
    now = timezone.now()
    daily = Counter(d.acq_time.date().isoformat() for d in FireDetection.objects.filter(acq_time__gte=now - timedelta(days=30)))
    days = [(now - timedelta(days=i)).date().isoformat() for i in range(29, -1, -1)]
    by_district = FireDetection.objects.values("district").annotate(n=Count("id")).order_by("-n")[:10]
    conf = Counter(FireDetection.objects.values_list("confidence", flat=True))
    dn = Counter(FireDetection.objects.values_list("daynight", flat=True))
    return JsonResponse({
        "monthly": [{"m": r["m"].strftime("%Y-%m"), "n": r["n"]} for r in monthly],
        "daily": [{"d": d, "n": daily.get(d, 0)} for d in days],
        "districts": [{"d": r["district"], "n": r["n"]} for r in by_district],
        "confidence": {"low": conf.get("l", 0), "nominal": conf.get("n", 0), "high": conf.get("h", 0)},
        "daynight": {"day": dn.get("D", 0), "night": dn.get("N", 0)},
    })
