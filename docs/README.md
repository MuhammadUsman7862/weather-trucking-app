# Weather-Aware Truck Routing

Plan a truck trip and see which of up to three routes is safest to drive given
the forecast at the time the truck will actually be there. Enter an origin,
destination, departure time and load weight. The app samples each route every
10, 25 or 50 miles, looks up the forecast at each checkpoint's ETA, classifies
wind, rain and snow risk with the load-weight rules, and recommends the route
with the fewest Severe miles, then High miles, then the lowest average risk,
then the shortest drive. A map shows the routes in risk colours, and a 0–48 hour
slider plays corridor weather along all of them.

* `backend/`: Django REST API (Python 3.12+), the risk engine, providers, and
  446 offline tests.
* `frontend/`: React 19 + TypeScript + Vite app with a MapLibre map, and 68 tests.

![Map with corridor risk heatmap](../frontend/docs/screenshots/map-heatmap.png)

**New here? Follow the [step-by-step setup guide](SETUP-GUIDE.md).**

## Contents

1. [Quick start](#quick-start)
2. [Configuration](#configuration)
3. [Using the app](#using-the-app)
4. [API](#api)
5. [Risk and load rules](#risk-and-load-rules)
6. [Ranking](#ranking)
7. [Architecture and decisions](#architecture-and-decisions)
8. [Performance](#performance)
9. [Security](#security)
10. [Testing and checks](#testing-and-checks)
11. [Deploying](#deploying)
12. [Known limitations](#known-limitations)

## Quick start

Needs Python 3.12+ and Node 20+. With no API keys, everything runs offline
on deterministic simulated data, and every screen says so.

```bash
# Backend: http://localhost:8000
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # works as-is: debug on, simulated data allowed
python manage.py migrate        # first run only
python manage.py runserver

# Frontend: http://localhost:5173 (a second terminal)
cd frontend
npm install
npm run dev                     # proxies /api to localhost:8000
```

Open http://localhost:5173, enter `Denver` to `Chicago`, a departure within the
next 7 days, `42000` lb, and press **Plan routes**. The simulated weather has a
storm over the central US, so the three routes come back with different risk.
Set `MOCK_WEATHER_SCENARIO=calm` for clear skies.

For real data, put a HERE key in `backend/.env` (`HERE_API_KEY`, free tier at
developer.here.com). TomTom (`TOMTOM_API_KEY`) is an optional fallback.
Open-Meteo needs no key.

## Configuration

### Backend (`backend/.env`, or real environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `DJANGO_DEBUG` | `false` | Debug mode. Also the default for `ALLOW_MOCK_FALLBACK`. |
| `DJANGO_SECRET_KEY` | required unless debug | |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` in debug | Comma-separated host names. |
| `CORS_ALLOWED_ORIGINS` | the Vite dev origins in debug | Frontend origins allowed to call `/api/*`. |
| `HERE_API_KEY`, `TOMTOM_API_KEY` | empty | Provider keys. Never logged or sent to the client. |
| `ROUTING_PROVIDER`, `GEOCODING_PROVIDER` | `auto` | `auto` (HERE, then TomTom, by available key), `here`, `tomtom`, `mock`. |
| `WEATHER_PROVIDER` | `open_meteo` | `open_meteo` or `mock`. |
| `ALLOW_MOCK_FALLBACK` | = `DJANGO_DEBUG` | Use simulated data when a key is missing or a provider fails. Flagged in every response. |
| `MOCK_WEATHER_SCENARIO` | `storm` | `storm` or `calm`. |
| `OPEN_METEO_URL`, `OPEN_METEO_API_KEY` | public endpoint, empty | For Open-Meteo's paid tier. |
| `REDIS_URL` | empty | Shared cache across workers. Without it, each process has its own memory cache. |
| `LOCMEM_CACHE_MAX_ENTRIES` | `1000` | Bound on the in-memory cache (plans are ~90 KB, heatmaps ~200 KB). |
| `PLAN_RATE_LIMIT`, `PLACES_RATE_LIMIT`, `HEATMAP_RATE_LIMIT` | `30/hour`, `600/hour`, `120/hour` | Per-client-IP limits. |
| `TRUSTED_PROXY_COUNT` | `0` | Reverse proxies in front of Django. `0` ignores `X-Forwarded-For`, which clients can forge. Set `1` behind one load balancer. |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS` | off | HTTPS hardening when not in debug. |
| `HTTP_TIMEOUT_S`, `HTTP_RETRIES`, `HTTP_BACKOFF_S` | `10`, `2`, `0.5` | Outbound calls retry on network errors, 429 and 5xx with jittered backoff. |
| `HEATMAP_BUFFER_MI`, `HEATMAP_CELL_DEG`, `HEATMAP_MAX_POINTS` | `25`, `0.25`, `400` | Corridor width each side of the routes, starting grid size, and the point cap. |

Business-rule assumptions, all configurable:

| Variable | Default | Assumption |
|---|---|---|
| `TARE_WEIGHT_LB` | `35000` | Gross weight sent to the truck router = load + tare. Risk rules use the load as entered. |
| `MAX_LOAD_WEIGHT_LB` | `80000` | Largest accepted load. |
| `NO_TRAVEL_RANKS_LAST` | `true` | Any No Travel mile ranks a route below every route without one. `false` counts No Travel miles as Severe. |
| `DETOUR_MAX_LENGTH_RATIO`, `DETOUR_MAX_DURATION_RATIO` | `1.4`, `1.5` | Alternatives this much longer or slower than the best are dropped. |
| `ROUTE_MAX_OVERLAP` | `0.8` | Alternatives sharing 80% or more of the shorter route are near-copies and dropped. |
| `DEPARTURE_PAST_GRACE_MIN`, `DEPARTURE_MAX_DAYS_AHEAD` | `15`, `7` | Accepted departure window. |
| `WEATHER_GRID_DEG`, `MIN_WEATHER_COVERAGE` | `0.05`, `0.9` | Forecast dedup grid; below 90% coverage a route is marked incomplete. |

### Frontend (`frontend/.env`)

| Variable | Default | Meaning |
|---|---|---|
| `VITE_API_BASE_URL` | empty (same origin) | API origin when the frontend is hosted apart from Django, e.g. `https://api.example.com`. Add the frontend's origin to `CORS_ALLOWED_ORIGINS`. |
| `VITE_API_PROXY_TARGET` | `http://localhost:8000` | Dev-server proxy target for `/api`. |
| `VITE_MAP_STYLE_URL` | OpenFreeMap "liberty" | Any MapLibre style JSON. If it cannot load, the map falls back to a plain background and still draws routes and weather. |

## Using the app

**Form.** Origin and destination autocomplete as you type (keyboard and
screen-reader friendly). Picking a suggestion pins exact coordinates; typed text
is geocoded by the server, and if it matches several places the error banner
lists them to pick from. Departure is wall-clock time at the origin, with a
"Leave now" shortcut. Load accepts `42,000`. The interval selector picks 10, 25
or 50 miles between checkpoints. Validation runs on blur and submit and mirrors
the server; server errors land on the field they concern.

**Loading and errors.** While planning, the form locks, the button shows
progress and **Cancel** aborts the request. Every API error code has a clear
banner; network failures, timeouts, rate limits (with a `Retry-After`
countdown) and provider outages offer **Try again**. A map failure, such as no
WebGL, is contained to the map panel.

**Results.** A "why" box says what decided the recommendation, e.g. *"Route 1
has the fewest High miles: 0 mi vs 50 mi on route 2. Both tie on severe
miles."* A comparison table lines up No Travel, Severe and High miles, average
risk and drive time for each route, marks the best value per row and highlights
the deciding row. Route cards show distance, drive time, arrival in local time
and a risk-miles bar. "Watch out" lists the selected route's High, Severe, No
Travel and no-forecast checkpoints with ETA, weather and reasons.

**Map.** All routes are drawn. The selected one is coloured by risk at each
checkpoint's ETA, with checkpoint dots; tap a dot for its ETA, weather and
reasons, or tap a numbered badge or dashed line to switch routes. The corridor
layer shows Risk (for this load), Wind, Rain or Snow, with colour bands on the
brief's thresholds. The slider scrubs hours 0–48 after departure (or plays
them), labelled in the origin's time zone, with a truck marker showing where the
selected route's truck would be at that hour and a tick at its arrival.

## API

Base path `/api/v1/`. JSON in and out. Full details, including response
examples, are in [`backend/README.md`](../backend/README.md).

| Method and path | Purpose |
|---|---|
| `GET /health` | Status and active providers (no secrets). |
| `GET /places/suggest?q=den&at=lat,lng&limit=5` | Place autocomplete. |
| `POST /trips/plan` | Geocode, route, sample, forecast, classify and rank. |
| `GET /trips/{trip_id}` | Replay a plan (cached 24 h). |
| `GET /trips/{trip_id}/heatmap?hours=0-48&variables=risk,wind_mph` | Corridor weather frames for the slider. |

```bash
curl -s -X POST localhost:8000/api/v1/trips/plan -H 'Content-Type: application/json' -d '{
  "origin": {"query": "Denver, CO"},
  "destination": {"label": "Chicago yard", "lat": 41.8781, "lng": -87.6298},
  "departure_local": "2026-12-11T08:00",
  "load_weight_lb": 42000,
  "interval_mi": 25
}'
```

A plan returns `trip_id`, the resolved request (time zone, gross weight),
`data_sources`, `recommended_route_id`, `safe_route_available`, and up to three
`routes`, each with rank, `decided_by`, distance, duration, arrival, a HERE
flexible polyline, a risk summary (`miles_by_level`, `avg_risk`, `worst_level`,
coverage) and its `checkpoints` (ETA, forecast, risk level and reasons).

The heatmap is columnar, `frames[variable][hour][point]` as small integers with
`-1` for no forecast, so the client loads it once and the slider only indexes
arrays. It is bounded to about 400 points whatever the trip length (about
22–33 KB gzipped).

Errors always use `{"error": {"code", "message", "field"?, "details"?}}`:

| HTTP | `code` | When |
|---|---|---|
| 400 | `validation_error` | Bad or missing field (`field` names it); origin and destination under 1 mile apart. |
| 400 | `invalid_json` | Body is not a JSON object. |
| 404 | `not_found` | Unknown path or expired trip. |
| 405 | `method_not_allowed` | |
| 413 | `payload_too_large` | Body over 64 KB. |
| 415 | `unsupported_media_type` | Body is not `application/json`. |
| 422 | `geocode_not_found`, `geocode_ambiguous` | No match, or several (`details.candidates`). |
| 422 | `no_truck_route` | No legal truck route. Never replaced by a simulated one. |
| 422 | `departure_out_of_range` | More than 15 min in the past or 7 days ahead. |
| 429 | `rate_limited` | Per-IP limit; `Retry-After` set. |
| 502 | `provider_error` | Every live provider failed and simulated fallback is off. |
| 503 | `provider_not_configured` | No key for a required provider and fallback is off. |

## Risk and load rules

Each checkpoint takes the forecast at its ETA. Wind, rain and snow each get a
level; the checkpoint's level is the worst of the three, then raised (never
lowered) by the load rules.

| Level | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
|---|---|---|---|
| Low | under 25 | under 0.10 | under 0.5 |
| Moderate | 25–34 | 0.10–0.24 | 0.5–0.9 |
| High | 35–44 | 0.25–0.49 | 1.0–1.9 |
| Severe | 45–54 | 0.50–1.00 | 2.0–3.0 |
| No Travel | 55 and over | over 1.00 | over 3.0 |

Load rules, on the load weight as entered:

* Wind 45–54 mph and load over 30,000 lb: **No Travel**.
* Wind 35–44 mph and load over 40,000 lb: at least **Severe**.

Boundary decisions (configurable in `backend/routing/domain/thresholds.py`):
wind bands are half-open, so 25.0 mph is Moderate. Rain and snow edges that the
brief gives to two bands go to the higher one. "No Travel" for rain and snow is
strictly above 1.00 and 3.0 in/hr, so those exact values stay Severe. "Over
30,000 / 40,000 lb" is strict. Gusts are reported, and warned at 55 mph or more,
but not classified, since the brief's thresholds are for sustained wind.
Precipitation uses the hour ending at or after the ETA; wind is interpolated
between the surrounding hours.

Each checkpoint stands for the miles from the midpoint with its previous
checkpoint to the midpoint with its next, so a route's level miles add up to
its length. Average risk is distance-weighted on Low 0 … No Travel 4 over
miles with a forecast. Miles with no forecast count toward no level and are
shown as "unknown".

## Ranking

Routes are sorted by:

0. **No Travel gate**: a route with any No Travel checkpoint ranks below every
   route without one (`NO_TRAVEL_RANKS_LAST`). If every route has No Travel
   miles, nothing is recommended and the app says so.
1. Fewest **Severe** miles.
2. Fewest **High** miles.
3. Lowest **average risk**.
4. Shortest **travel time**.

Values are rounded first (0.1 mi, 0.01 score, whole minutes) so float noise
never decides a tie. Each route's `decided_by` names the criterion that placed
it, and the frontend explains the recommendation with the same order and
rounding.

## Architecture and decisions

```
Browser (React + MapLibre)
   │  /api/v1 (JSON)
   ▼
Django REST API ── views / serializers (validation, one error envelope)
   │
   ├─ services/plan_trip    geocode → routes → checkpoints → weather → risk → rank
   ├─ services/heatmap      corridor grid × 49 hourly frames, cached
   ├─ domain/               pure logic: thresholds, risk, aggregation, ranking,
   │                        sampling, corridor, geometry (no Django, no HTTP)
   └─ providers/            HERE, TomTom, Open-Meteo, mock; shared HTTP client
                            with timeouts, retries, backoff; provider chains
```

* **Providers.** HERE Routing v8 with the truck profile and gross weight, plus
  HERE geocoding; TomTom as fallback; Open-Meteo for hourly forecasts (free, no
  key). Rejected: openrouteservice (hosted alternatives capped at 100 km),
  Google Routes (no truck profile), Mapbox (only two alternatives).
* **Three distinct routes.** Ask for the fastest route plus alternatives, drop
  detours and near-copies, and if fewer than three remain, route through via
  points offset either side of the fastest route. Fewer than three are returned
  with a warning rather than invented.
* **Stateless API.** No database models; plans and heatmaps live in the cache
  (Redis in production) keyed by an unguessable trip id.
* **Graceful degradation.** Provider chain HERE → TomTom → simulated (only when
  allowed). A forecast outage still returns routes, with every checkpoint
  `unknown`. A real "no truck route" is never replaced by a simulated one.
  Anything simulated is named in `data_sources` and `warnings`.
* **Pure domain layer.** Risk, aggregation and ranking are plain Python and
  unit-tested at every band edge.
* **Frontend.** The form, results and API client have no map dependency.
  MapLibre loads lazily after the first plan. The map is driven imperatively
  from React effects: React decides what to show, effects push it into map
  sources. MapLibre + OpenFreeMap needs no key; any MapLibre style works.
* **Time.** The client sends wall-clock departure time at the origin; the
  server finds the zone, handles DST gaps and overlaps with a warning, and all
  ETAs are shown in local time at their place.

```
frontend/src/
├── api/         client (timeout, abort, error envelope), endpoints, error copy, types
├── components/  Banner, ErrorBanner, ErrorBoundary, Spinner, ServerStatus
├── features/
│   ├── trip-form/  form, place autocomplete, interval selector, validation, plan hook
│   ├── results/    comparison table + explanation, route cards, risk bar, hazards
│   └── map/        MapView (MapLibre), MapPanel, TimeSlider, Legend, layers, map data, heatmap hook
└── lib/         geometry, dates, risk labels, debounce
```

## Performance

* **Heatmap payload** is columnar, integer-encoded and gzipped (about 22 KB for
  Denver–Chicago, 33 KB for Los Angeles–New York), fetched once per trip. The
  backend fetches forecasts in batches of 100 points, 4 at a time, and caches
  per point; a cached heatmap returns in about 10 ms.
* **Scrubbing** never touches map source data. Each corridor cell is a feature
  whose colour reads `feature-state`. On a slider change, one
  `requestAnimationFrame` callback compares the new hour's values with what is
  already on the map and calls `setFeatureState` only for cells that changed.
  Frames are pre-packed into `Int16Array`s. Measured in headless Chrome with
  software rendering: about 0.2 ms of React work per slider event, and the
  first frame after an input lands in about 32 ms (idle frame 17 ms).
* **Memoisation.** Decoded route geometry, risk segments, checkpoint hours and
  the time formatter are memoised per plan; the slider and legend are memoised
  components; the map instance is created once per trip.
* **Bundle.** The form ships in about 84 KB gzipped; MapLibre (about 310 KB
  gzipped) and its worker load only when the first plan arrives.
* **Network hygiene.** Autocomplete is debounced (250 ms) and aborts stale
  requests; a new plan cancels the one in flight.

## Security

* Provider keys stay on the server, are never logged (secret query parameters
  are masked) and are never returned; `/health` only says whether a key is set.
* Rate limits per client IP. `TRUSTED_PROXY_COUNT` (default 0) stops clients
  from dodging them with a forged `X-Forwarded-For`, which DRF's default
  setting trusts.
* Request bodies are capped at 64 KB (`413 payload_too_large`); only JSON
  objects are accepted; all fields are validated with explicit ranges.
* CORS is limited to configured origins and to `/api/*`. Responses send
  `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`,
  `X-Frame-Options: DENY` and a same-origin opener policy; HTTPS redirect and
  HSTS are switches for production.
* Map popups are built with DOM APIs and `textContent`, never `innerHTML`, since
  place labels come from outside services.
* No authentication: the API is public by design for this assessment. Trip ids
  are random UUIDs, and plans expire after 24 hours.

## Testing and checks

```bash
cd backend && pytest && ruff check .        # 446 tests, offline, about 10 s
cd frontend && npm test && npm run typecheck && npm run lint && npm run build   # 68 tests
```

Backend tests cover every band edge of wind, rain and snow (just below, on, just
above); every wind band against loads 0, 29,999, 30,000, 30,001, 39,999, 40,000,
40,001 and 80,000 lb; level monotonicity; aggregation and the score scale;
ranking with each criterion deciding when the ones above tie, rounding ties,
order stability, and the No Travel gate both ways; sampling, corridor, heatmap
shape and slicing; providers with faked HTTP; and the API contract including
validation edges, forged proxy headers, oversized and non-object bodies,
security headers, and provider outages with and without fallback.

Frontend tests cover validation rules and edges; the API client (error
envelope, `Retry-After`, non-JSON errors, network failure, timeout, abort);
autocomplete; the full form flow (invalid submit, loading, results, server
field errors, retry, ambiguous places); the recommendation explanation and
comparison table; route geometry, risk segments, truck position and heatmap
cells; heat colour scales; the time slider; the map panel with a stubbed map;
and the error boundary.

## Deploying

* **Backend:** `gunicorn config.wsgi` behind HTTPS. Set `DJANGO_DEBUG=false`,
  `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` (the
  frontend URL), `HERE_API_KEY`, `REDIS_URL` if you run more than one worker,
  `TRUSTED_PROXY_COUNT` for your proxy setup, and `SECURE_SSL_REDIRECT` /
  `SECURE_HSTS_SECONDS`. Leave `ALLOW_MOCK_FALLBACK` off unless a demo needs it.
* **Frontend:** `npm run build` and serve `frontend/dist/` from any static host,
  with `VITE_API_BASE_URL` set at build time to the API's URL.

## Known limitations

* **No Hours-of-Service breaks.** ETAs are continuous driving time from the
  router; real ETAs on long trips are later, so the forecast used for far
  checkpoints is earlier than when the truck would really be there.
* **Gusts are not classified**, only reported and warned at 55 mph or more.
* **Forecast quality and limits.** Open-Meteo's free tier is for
  non-commercial use, allows about 10,000 point-calls a day (about 25 uncached
  heatmaps), and forecasts beyond 2–3 days are less reliable. A commercial launch
  needs its paid plan (`OPEN_METEO_API_KEY`).
* **Corridor resolution.** The heatmap grid starts at 0.25° and coarsens until
  it fits 400 points, so very long trips get coarser cells.
* **Three routes are not guaranteed.** In some regions the router has fewer
  than three distinct legal truck routes; the app returns what exists, with a
  warning.
* **Client-side departure check is loose on purpose**, because the departure is
  in the origin's zone, which may differ from the browser's. The server's exact
  check is authoritative and its message appears on the field.
* **Caching per process** without Redis: plans and heatmaps aren't shared
  between workers, and rate limits are per worker.
* **The map needs WebGL.** Without it, the map panel shows a message and the
  rest of the app still works.
* **No authentication or saved trips**; plans expire after 24 hours.
* **Verified in a sandbox without outside access.** The end-to-end checks ran on
  simulated data with the base map falling back to a plain background, because
  the sandbox blocks OpenFreeMap, HERE and Open-Meteo. Live HERE and Open-Meteo
  responses are covered by tests with recorded-shape fakes, not live calls.
