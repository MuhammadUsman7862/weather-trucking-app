# Weather-Aware Truck Routing: Django API

Stateless Django REST API for the Spotter "Weather-Aware Truck Routing" assessment.
Given an origin, destination, departure time and load weight, it returns up to
3 truck routes with checkpoints every 10, 25 or 50 miles, each checkpoint's
ETA, the forecast at that ETA, a risk level from the brief's rules, and a
ranked recommendation.

Providers: HERE (geocoding and truck routing), TomTom (fallback), Open-Meteo
(hourly forecast). Without API keys it runs fully offline on deterministic
simulated data, which is clearly flagged in every response.

## Quick start

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # works as-is, offline, with simulated data
python manage.py migrate      # first run only
python manage.py runserver    # http://localhost:8000/api/v1/health
pytest                        # 446 tests, no network
ruff check .                  # lint
```

Try a plan:

```bash
curl -s -X POST localhost:8000/api/v1/trips/plan \
  -H 'Content-Type: application/json' \
  -d '{"origin": "Denver", "destination": "Chicago",
       "departure_local": "2026-12-11T08:00", "load_weight_lb": 42000, "interval_mi": 25}'
```

To use real data, set `HERE_API_KEY` (and optionally `TOMTOM_API_KEY`) in `.env`.
Open-Meteo needs no key.

## Configuration

All settings come from environment variables (or `.env`); see `.env.example`.

| Variable | Default | Meaning |
|---|---|---|
| `DJANGO_DEBUG` | `false` | Debug mode. Also the default for `ALLOW_MOCK_FALLBACK`. |
| `DJANGO_SECRET_KEY` | required unless debug | |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` in debug | Comma-separated. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,…` in debug | Frontend origins allowed on `/api/*`. |
| `HERE_API_KEY`, `TOMTOM_API_KEY` | empty | Provider keys. Never sent to the client or logged. |
| `ROUTING_PROVIDER`, `GEOCODING_PROVIDER` | `auto` | `auto` (HERE, then TomTom, by available key), `here`, `tomtom`, `mock`. |
| `WEATHER_PROVIDER` | `open_meteo` | `open_meteo` or `mock`. |
| `ALLOW_MOCK_FALLBACK` | = `DJANGO_DEBUG` | Use simulated data when a key is missing or a provider fails or is rate-limited. |
| `MOCK_WEATHER_SCENARIO` | `storm` | `storm` (a storm drifting east over the central US) or `calm`. |
| `REDIS_URL` | empty | Shared cache; in-process memory otherwise (`pip install redis` to use it). |
| `PLAN_RATE_LIMIT`, `PLACES_RATE_LIMIT`, `HEATMAP_RATE_LIMIT` | `30/hour`, `600/hour`, `120/hour` | Per-IP limits on this API. |
| `TRUSTED_PROXY_COUNT` | `0` | Proxies in front of Django. `0` ignores `X-Forwarded-For` (clients can forge it); `1` behind one load balancer. |
| `LOCMEM_CACHE_MAX_ENTRIES` | `1000` | Bound on the in-process cache when `REDIS_URL` is unset. |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS` | off, `0` | HTTPS hardening when debug is off. |
| `HEATMAP_BUFFER_MI`, `HEATMAP_CELL_DEG`, `HEATMAP_MAX_POINTS` | `25`, `0.25`, `400` | Corridor width each side of the routes, starting grid size, and the cap on grid points. |
| `HTTP_TIMEOUT_S`, `HTTP_RETRIES`, `HTTP_BACKOFF_S` | `10`, `2`, `0.5` | Outbound calls retry on network errors, 429 and 5xx with jittered backoff. |

Business-rule assumptions, all configurable:

| Variable | Default | Assumption |
|---|---|---|
| `TARE_WEIGHT_LB` | `35000` | Gross weight sent to the router = load + tare. Risk rules use the load as entered. |
| `NO_TRAVEL_RANKS_LAST` | `true` | Any No Travel mile ranks a route below all routes without one. `false` counts No Travel miles as Severe miles instead. |
| `DETOUR_MAX_LENGTH_RATIO`, `DETOUR_MAX_DURATION_RATIO` | `1.4`, `1.5` | Alternatives longer or slower than this vs the best are dropped. |
| `ROUTE_MAX_OVERLAP` | `0.8` | Alternatives sharing ≥ 80% of the shorter route (within 250 m) are near-copies and dropped. |
| `DEPARTURE_PAST_GRACE_MIN`, `DEPARTURE_MAX_DAYS_AHEAD` | `15`, `7` | Accepted departure window. |

## API

Base path `/api/v1/`. JSON in, JSON out.

| Method + path | Purpose |
|---|---|
| `GET /health` | Status and which providers are active (no secrets). |
| `GET /places/suggest?q=den&at=lat,lng&limit=5` | Place autocomplete. |
| `POST /trips/plan` | Geocode, route, sample, forecast, classify, rank. |
| `GET /trips/{trip_id}` | Replay a plan (cached 24 h). |
| `GET /trips/{trip_id}/heatmap?hours=0-48&variables=risk,wind_mph` | Corridor weather and risk frames, hour 0–48 from departure. |

### `POST /trips/plan`

```json
{
  "origin": {"query": "Denver, CO"},
  "destination": {"label": "Chicago yard", "lat": 41.8781, "lng": -87.6298},
  "departure_local": "2026-12-11T08:00",
  "load_weight_lb": 42000,
  "interval_mi": 25
}
```

* A place is `{"query": "..."}` (3–200 chars, geocoded on the server), a picked
  suggestion `{"label", "lat", "lng"}`, or a plain string as shorthand for `query`.
* `departure_local` is wall-clock time at the origin, `YYYY-MM-DDTHH:MM`. The
  server finds the origin's time zone. A time skipped by DST moves forward and an
  ambiguous one takes the first occurrence, each with a warning. An ISO time with
  an offset (`…Z`, `…-07:00`) is also accepted.
* `load_weight_lb`: integer 0–80,000. `interval_mi`: 10, 25 or 50 (default 25).

Response (trimmed):

```json
{
  "trip_id": "uuid",
  "request": {"origin": {…}, "destination": {…}, "departure_local": "2026-12-11T08:00-07:00",
              "departure_utc": "2026-12-11T15:00:00Z", "timezone": "America/Denver",
              "load_weight_lb": 42000, "gross_weight_lb": 77000, "interval_mi": 25},
  "data_sources": {"geocoding": "here", "routing": "here", "weather": "open_meteo"},
  "recommended_route_id": "r2",
  "safe_route_available": true,
  "routes": [{
    "id": "r2", "rank": 1, "recommended": true, "decided_by": "fewest High miles",
    "label": "via I-80, I-76", "distance_mi": 1012.4, "duration_s": 55800,
    "time_vs_fastest_s": 2400, "arrival_utc": "…", "arrival_local": "…",
    "polyline": "BFoz5xJ67i1B…", "polyline_format": "here_flexible_polyline",
    "bbox": [minLng, minLat, maxLng, maxLat],
    "summary": {"miles_by_level": {"low": 900.1, "moderate": 79.0, "high": 33.3,
                "severe": 0, "no_travel": 0, "unknown": 0},
                "avg_risk": 0.22, "worst_level": "high",
                "weather_coverage": 1.0, "forecast_incomplete": false,
                "has_no_travel": false, "no_travel_checkpoints": []},
    "checkpoints": [{
      "index": 1, "kind": "interval", "distance_mi": 25.0, "segment_mi": 25.0,
      "lat": 39.79, "lng": -104.61, "eta_utc": "…", "eta_local": "…", "timezone": "America/Denver",
      "weather": {"wind_mph": 38.2, "gust_mph": 51.0, "rain_in_hr": 0.0, "snow_in_hr": 0.3,
                  "forecast_hour_utc": "…"},
      "risk": {"level": "severe", "score": 3, "wind": "high", "rain": "low", "snow": "low",
               "load_rule": "35-44mph_gt_40000lb",
               "reasons": ["Wind 38.2 mph is high", "Load 42,000 lb over 40,000 lb in 35-44 mph wind: at least Severe"]}
    }],
    "warnings": []
  }],
  "warnings": []
}
```

Decode `polyline` on the client with `@here/flexpolyline` (precision 5). A
checkpoint with no forecast has `"weather": null` and `"risk": {"level": "unknown"}`.

### `GET /trips/{trip_id}/heatmap`

Call it after `POST /trips/plan`, with the returned `trip_id`. Query parameters:
`hours=FROM-TO` (default `0-48`) and `variables` (any of `risk`, `wind_mph`,
`rain_in_hr_x100`, `snow_in_hr_x100`; default all).

The payload is columnar so the client loads it once and the slider only
indexes arrays:

```json
{
  "start_utc": "2026-12-11T15:00:00Z", "hour_from": 0, "hour_to": 48,
  "times_utc": ["2026-12-11T15:00:00Z", "…49 entries"],
  "grid": {"cell_deg": 0.375, "buffer_mi": 25, "corridor_points": 252, "total_points": 390},
  "points": {"lat": [39.5625, …], "lng": [-105.1875, …]},
  "routes": [{"id": "r1", "checkpoint_points": [252, 253, …], "checkpoint_eta_hours": [0, 0.45, …]}],
  "frames": {"risk": [[0, 0, 1, …], …49 rows], "wind_mph": [[12, 14, …], …]},
  "encoding": {"missing": -1, "risk": {"0": "low", …, "4": "no_travel"}, …},
  "data_source": "open_meteo", "warnings": []
}
```

* `frames.<variable>[hour][point]` is a small integer; `-1` means no forecast.
  Rain and snow are hundredths of an inch for the hour ending at that frame;
  wind is whole mph at that hour. `risk` applies the same rules and load as the
  plan, so the corridor and the checkpoints never disagree.
* Points `0 … corridor_points-1` are grid-cell centres within 25 mi of any route;
  the rest are the plan's checkpoints. `checkpoint_eta_hours` says when the truck
  reaches each checkpoint, so the UI can mark where the truck is at hour h.
* Hour 0 is the departure hour (or the current hour, for a plan replayed later).

Speed and size: the grid starts at 0.25° and coarsens until it fits 400 points,
so payloads are bounded whatever the trip length. With all four variables, a
Denver–Chicago heatmap is about 180 KB of JSON and 22 KB gzipped; Los
Angeles–New York is about 340 KB and 33 KB gzipped. Forecasts are fetched in
batches of 100 points, 4 batches at a time. The plan already fetches 48 h for
every checkpoint, so the heatmap only fetches the corridor grid. The result is
cached for 30 minutes (`Cache-Control: private, max-age=600`), and a different
`hours` or `variables` is sliced from the cache. With simulated weather, a cold
heatmap takes 0.02–0.2 s and a cached one about 10 ms; with live Open-Meteo,
expect about 1–2 s cold.

Open-Meteo's free tier allows 10,000 calls a day, and each location counts.
At 400 corridor points that is about 25 uncached heatmaps a day, so set
`REDIS_URL` for a shared cache or lower `HEATMAP_MAX_POINTS` for a busy demo.

### Errors

Every error uses one envelope: `{"error": {"code", "message", "field"?, "details"?}}`.

| HTTP | `code` | When |
|---|---|---|
| 400 | `validation_error` | Bad or missing field (`field` names it, e.g. `origin.lat`, `hours`, `variables`); origin and destination under 1 mile apart. |
| 400 | `invalid_json` | Body is not a JSON object. |
| 404 | `not_found` | Unknown path or expired trip. |
| 405 | `method_not_allowed` | |
| 413 | `payload_too_large` | Body over 64 KB. |
| 415 | `unsupported_media_type` | Body is not `application/json`. |
| 422 | `geocode_not_found` | No place matches the query. |
| 422 | `geocode_ambiguous` | Several close matches; `details.candidates` lists up to 5 to pick from. |
| 422 | `no_truck_route` | The router found no legal truck route. Never replaced by a simulated route. |
| 422 | `departure_out_of_range` | More than 15 min in the past, or more than 7 days ahead. |
| 429 | `rate_limited` | This API's per-IP limit; `Retry-After` header set. |
| 502 | `provider_error` | Every live provider failed and mock fallback is off. |
| 503 | `provider_not_configured` | No API key for a required provider and mock fallback is off. |

### Resilience

* Provider chain per capability: HERE → TomTom → simulated (simulated only with
  `ALLOW_MOCK_FALLBACK`). A missing key skips a provider; errors and 429s after
  retries hand over to the next one.
* If the forecast fails entirely, routes are still returned with every checkpoint
  `unknown`, a warning, and `forecast_incomplete: true`.
* Anything simulated is named in `data_sources` and in `warnings`.
* Geocodes are cached 30 days, routes 15 min, forecasts 30 min per 0.05° cell,
  plans 24 h.

## How the logic works

The pure logic lives in `routing/domain/` (no Django, no HTTP) and is unit-tested.

1. **Routes** (`services/routes.py`, `domain/distinctness.py`): ask the router for
   the fastest truck route plus 2 alternatives with gross weight and departure
   time. Drop detours and near-copies. If fewer than 3 remain, request routes
   through a via point offset left, then right, of the fastest route's midpoint.
   Fewer than 3 distinct routes are returned with a warning rather than invented.
2. **Checkpoints** (`domain/sampling.py`): origin, every whole multiple of the
   interval, and the destination, interpolated along the route's cumulative
   distance and time (HERE per-span durations). ETA = departure + driving time
   (no rest stops). Each checkpoint represents the miles from the midpoint with
   its neighbours, so a route's checkpoint miles sum to its length.
3. **Weather** (`services/weather.py`, `domain/weather_match.py`): checkpoints of
   all routes are deduplicated on a 0.05° grid and fetched in batches of 100.
   Precipitation uses the hour ending at or after the ETA (Open-Meteo sums the
   preceding hour); wind is interpolated between the surrounding hours. Snow is
   converted to inches from whatever unit Open-Meteo reports.
4. **Risk** (`domain/thresholds.py`, `domain/risk.py`): worst of wind, rain and
   snow bands, then raised (never lowered) by the load rules. Band edges:
   half-open `[a, b)`, shared rain/snow edges go to the higher band, and exactly
   1.00 in/hr rain or 3.0 in/hr snow stay Severe (the brief says No Travel is
   strictly greater). "> 30,000 lb" and "> 40,000 lb" are strict. Gusts are
   reported, and warned at ≥ 55 mph, but not classified.
5. **Aggregation** (`domain/aggregation.py`): miles per level are the sum of
   checkpoint segment miles at that level; average risk is distance-weighted
   (Low 0 … No Travel 4) over known miles; unknown miles count toward no level;
   `has_no_travel` and `no_travel_checkpoints` flag blocked stretches.
6. **Ranking** (`domain/ranking.py`): `recommend()` sorts by one `RankKey`: No
   Travel gate, fewest Severe miles, fewest High miles, lowest average risk,
   shortest time (rounded to 0.1 mi, 0.01 score, whole minutes), then provider id
   for a stable order. Each route says which criterion decided its place. If
   every route has No Travel miles, `recommended_route_id` is `null`.

### Test coverage of the rules

* `test_risk.py`: every band edge of wind, rain and snow (just below, on, just
  above); every wind band against loads 0, 29,999, 30,000, 30,001, 39,999,
  40,000, 40,001 and 80,000 lb; combined conditions; and properties that the
  level never drops as wind, load, rain or snow rises.
* `test_aggregation.py`: segment weighting, the score scale, unknown miles,
  No Travel flags, and an end-to-end sample whose level miles add up to the route.
* `test_ranking.py`: each criterion deciding when the ones above tie, a higher
  criterion never outweighed by lower ones, rounding ties, stable order under
  all input permutations, the No Travel gate on and off, and the design doc's
  worked example.

## Project layout

```
backend/
├── config/            settings (env-driven), urls, wsgi/asgi, test settings
└── routing/
    ├── domain/        pure logic: models, thresholds, risk, aggregation, ranking, sampling, corridor, geometry
    ├── providers/     HERE, TomTom, Open-Meteo, mock; shared HTTP client; provider chains
    ├── services/      plan_trip orchestration, heatmap, geocoding, routes, weather, time zones
    ├── views.py, serializers.py, urls.py, errors.py
    └── tests/         446 offline tests (risk edges, aggregation, ranking, sampling, corridor, heatmap, providers, API, hardening)
```

## Deploying

Run with `gunicorn config.wsgi` behind HTTPS. Set `DJANGO_DEBUG=false`,
`DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` (the
frontend URL), the provider keys, and `REDIS_URL` if you run more than one
worker. Leave `ALLOW_MOCK_FALLBACK` off in production unless a demo needs it.

Open-Meteo's free API is for non-commercial use (CC BY 4.0 attribution); a
commercial launch needs its paid plan (`OPEN_METEO_API_KEY`, `OPEN_METEO_URL`).

## Not in this backend yet

* Hours-of-Service rest stops in ETAs.
