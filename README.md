# WildGuard

Wildfire detection, risk prediction and early warning for Uttarakhand.
Django + scikit-learn + Leaflet. Data: NASA FIRMS (VIIRS 375 m hotspots) and Open-Meteo (weather).

Two things are kept separate on purpose:

* **Detection** – a satellite hotspot that really was observed (from FIRMS).
* **Risk** – a model's estimate of where conditions favour a fire tomorrow (from weather + terrain).

A hot day is not a fire, and the code never treats it as one.

## 1. First run (demo data, no keys needed)

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows   (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # synthetic data + trains + scores + makes alerts (~30 s)
python manage.py runserver
```

Open http://127.0.0.1:8000/. An amber banner says **DEMO DATA** while synthetic rows exist.
Never quote numbers from demo data in the report or the viva.

## 2. Real data (what you need for the report)

1. Get a free MAP_KEY from the NASA FIRMS website. Copy `.env.example` to `.env` and paste it.
2. `python manage.py clear_demo`
3. History, in chunks (the API allows 5 days per call, so this takes a while; you can stop and re-run, duplicates are ignored):
   `python manage.py fetch_firms --source VIIRS_SNPP_SP --start 2019-01-01 --end 2024-12-31`
   then recent months with `--source VIIRS_SNPP_NRT`.
4. `python manage.py build_dataset --start 2019-01-01 --end 2025-12-31`
   (downloads ERA5 weather per grid cell from Open-Meteo, joins fires, writes `data/risk_dataset.csv`; if you get HTTP 429 it waits and retries).
5. `python manage.py train_risk --val-from 2023-01-01 --test-from 2024-07-01`
   Prints the whole comparison table and stores it for the *Model & method* page. These are your real results.
6. Every few hours: `fetch_firms --days 2`, `fetch_weather`, `score_risk`, `run_alerts`.
   Schedule with Windows Task Scheduler or cron.

## 3. Telegram alerts

Create a bot with @BotFather, put the token in `.env` as `TELEGRAM_BOT_TOKEN`, send the bot a message,
then read your chat id from `https://api.telegram.org/bot<TOKEN>/getUpdates` and set `TELEGRAM_CHAT_ID`.
Without them, alerts still appear on the dashboard.

## 4. Git from day one

```bash
git init && git add . && git commit -m "WildGuard: first working version"
```
`.gitignore` already keeps `.env`, the database and big data files out.

## 5. Tests

`python manage.py test` (10 tests: geography, banding, alert de-duplication, every page and API).

## 6. Layout

```
core/geo.py            Uttarakhand outline, districts, grid
core/risk.py           features, banding, explanation
core/models.py         FireDetection, WeatherReading, RiskPrediction, Alert, ModelRun
core/management/commands/   fetch_firms, fetch_weather, build_dataset, train_risk, score_risk, run_alerts, seed_demo, clear_demo
core/views.py, templates/   dashboard pages and JSON APIs
```

## Honest limits (say these in the viva before anyone asks)

* A hotspot is a heat anomaly: crop-residue burning in the Terai and industrial heat appear too.
* The state outline and district centres are simplified; swap in an official GeoJSON for precision.
* Cells are about 25 km wide; the risk map is regional, not slope-level.
* Risk bands are relative (top 20 / 5 / 1 % of validation scores), not calibrated probabilities.
* No vegetation or fuel-moisture layer yet (NDVI is the obvious next feature).
