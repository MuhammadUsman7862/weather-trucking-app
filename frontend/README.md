# Weather-Aware Truck Routing: React frontend

Vite + React 19 + TypeScript (strict) + MapLibre. A driver-focused trip planner
for the Django API in `../backend`: enter origin, destination, departure time,
load weight and checkpoint interval, get up to 3 ranked routes with their
weather risk, see them on a map, and scrub corridor weather over 0–48 hours.
The project overview, rules and decisions are in [`../README.md`](../README.md).

## Quick start

```bash
# 1. Backend (offline sample data, no keys needed)
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && cp .env.example .env
python manage.py migrate             # first run only
python manage.py runserver            # http://localhost:8000

# 2. Frontend
cd frontend
npm install
npm run dev                           # http://localhost:5173
```

In development the app calls `/api/*` on its own origin and Vite proxies it to
`VITE_API_PROXY_TARGET` (default `http://localhost:8000`), so no CORS setup is
needed.

| Script | What it does |
|---|---|
| `npm run dev` | Dev server with the API proxy |
| `npm test` | Vitest + Testing Library (68 tests, no network) |
| `npm run typecheck` | `tsc -b`, strict |
| `npm run lint` | oxlint |
| `npm run build` | Type-check and build to `dist/` (84 KB gzipped up front; MapLibre loads lazily) |

## Configuration

Copy `.env.example` to `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `VITE_API_BASE_URL` | empty (same origin) | Where the browser sends API calls when hosted apart from Django, e.g. `https://api.example.com`. Add the frontend's origin to the backend's `CORS_ALLOWED_ORIGINS`. |
| `VITE_API_PROXY_TARGET` | `http://localhost:8000` | Dev-server proxy target for `/api`. |
| `VITE_MAP_STYLE_URL` | OpenFreeMap liberty | Base map style. Falls back to a plain background if it can't load. |

## What's in the UI

* **Trip form.** Origin and destination with place autocomplete
  (`GET /places/suggest`, debounced 250 ms, keyboard-navigable ARIA combobox).
  Picking a suggestion pins exact coordinates; free text still works and is
  geocoded by the server. Swap button, "Leave now" shortcut, departure in the
  origin's local time, load in lb (accepts `42,000`), and a 10 / 25 / 50 mi
  checkpoint selector. Big tap targets (48 px), high contrast, light and dark.
* **Client-side validation** mirrors the server: places 3–200 characters or a
  picked suggestion, origin and destination different (same text, or picked
  points under 1 mile apart), load a whole number 0–80,000 lb, interval 10/25/50,
  and a departure window. Because the departure is wall-clock time at the
  *origin*, whose zone may differ from the browser's, the client only rejects
  times that are wrong in every plausible zone (picked origin: zone estimated
  from longitude ± 3 h; typed origin: ± 26 h). The server's exact check lands
  inline on the field. Errors show on blur or submit; submit focuses the first
  invalid field and announces the count to screen readers.
* **Loading state.** The form locks, the button shows a spinner and staged
  progress text, and **Cancel** aborts the request (`AbortController`) and
  restores the previous result. A new submit cancels the one in flight.
* **Error banners** for every API code, with a field error also shown on the
  field and focused. `geocode_ambiguous` lists the matches as buttons: picking one
  fills the field and re-plans. Retryable errors (network, timeout, 429, 5xx,
  provider failures) get **Try again**; a 429 counts down `Retry-After`.
* **Results.** Route cards ranked best first, with distance, drive time (and
  delta to the fastest), arrival in local time, a stacked risk-miles bar, worst
  level, and what decided the rank. Recommended and No Travel tags. A
  "Watch out" list of the selected route's High, Severe, No Travel and
  no-forecast checkpoints with ETA, weather and reasons. Banners for sample data,
  no safe route, and server warnings. The header pill shows whether the API is
  live, on sample data, or offline.

* **Comparison.** A "why" box explains the recommendation in the backend's
  ranking order, and a table lines up No Travel, Severe and High miles, average
  risk and drive time per route, marking the best value and the deciding row.
* **Map** (`features/map`). All routes; the selected one coloured by checkpoint
  risk with clickable checkpoint dots (ETA, weather, reasons); numbered badges
  to switch routes; A/B endpoints. Corridor heatmap for Risk, Wind, Rain or
  Snow from `GET /trips/{id}/heatmap`, a 0–48 h slider with play, labelled in
  the origin's zone, and a truck marker at the selected route's position.
  Scrubbing only calls `setFeatureState` for cells whose value changed, once per
  animation frame; source data is never rebuilt while scrubbing. A map crash
  (e.g. no WebGL) is contained by an error boundary.

## Layout

```
src/
├── api/            client.ts (fetch, timeout, abort, error envelope), endpoints.ts, errors.ts, types.ts
├── components/     Banner, ErrorBanner, ErrorBoundary, Spinner, ServerStatus
├── features/
│   ├── trip-form/  TripForm, PlaceInput, IntervalSelector, model.ts, validation.ts, useTripPlan.ts
│   ├── results/    RouteResults, RouteComparison, compare.ts, RouteCard, RiskBar, HazardList
│   └── map/        MapPanel, MapView (MapLibre, lazy), TimeSlider, Legend, layers.ts, mapData.ts, useHeatmap.ts, basemap.ts, popups.ts
├── lib/            geo (decode, measure, slice), datetime, risk labels, debounce, health
└── App.tsx         header + side panel + map panel
```

## Tests

`src/**/*.test.ts(x)`: validation rules and edges; the API client (error
envelope, Retry-After, non-JSON errors, network failure, timeout, abort);
autocomplete; full-app flows (invalid submit, loading then results, server
field error, retry, ambiguous place); the recommendation explanation and
comparison table; geometry, risk segments, truck position and heatmap cells;
heat colour scales; the time slider; the map panel with MapLibre stubbed; and
the error boundary. MapLibre itself needs WebGL, so the map was also checked in
headless Chrome against the running backend.
