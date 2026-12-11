"""Corridor weather heatmap: hourly frames 0..48 h from the departure hour.

Payload shape is columnar so the client can scrub without refetching:

    points.lat[i], points.lng[i]             one entry per point
    frames.<variable>[hour][i]               small integers, -1 = no data

The first ``grid.corridor_points`` points are the corridor grid; the rest are
the plan's checkpoints (deduplicated), which ``routes[].checkpoint_points``
indexes in route order. Precipitation at hour h is the total for the hour
ending at h (Open-Meteo semantics); wind is the value at h.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import flexpolyline
from django.conf import settings
from django.core.cache import cache

from ..domain.corridor import corridor_cells
from ..domain.models import METERS_PER_MILE
from ..domain.risk import risk_level
from ..domain.weather_match import HourlySeries, floor_hour
from ..errors import ApiError, Unprocessable
from . import clock
from .plan_trip import get_plan
from .weather import fetch_series, grid_key

VARIABLES = ("risk", "wind_mph", "rain_in_hr_x100", "snow_in_hr_x100")
ENCODING = {
    "missing": -1,
    "risk": {"0": "low", "1": "moderate", "2": "high", "3": "severe", "4": "no_travel"},
    "wind_mph": "sustained wind in whole mph",
    "rain_in_hr_x100": "rain + showers in hundredths of an inch for the hour ending at the frame time",
    "snow_in_hr_x100": "snowfall in hundredths of an inch for the hour ending at the frame time",
}
HOUR = timedelta(hours=1)


def heatmap(trip_id: str, hour_from: int, hour_to: int, variables: tuple[str, ...]) -> dict:
    full = _full_heatmap(trip_id)
    frames = {v: full["frames"][v][hour_from : hour_to + 1] for v in variables}
    return {
        **{k: v for k, v in full.items() if k not in ("frames", "times_utc")},
        "hour_from": hour_from,
        "hour_to": hour_to,
        "times_utc": full["times_utc"][hour_from : hour_to + 1],
        "frames": frames,
    }


def _full_heatmap(trip_id: str) -> dict:
    key = f"heatmap:{trip_id}"
    cached = cache.get(key)
    if cached is not None:
        return cached

    plan = get_plan(trip_id)
    if plan is None:
        raise ApiError(
            "Trip not found or expired. Plan the trip again to get a heatmap.",
            code="not_found",
            status_code=404,
        )
    hours = settings.HEATMAP["HOURS"]
    departure = datetime.fromisoformat(plan["request"]["departure_utc"].replace("Z", "+00:00"))
    start = floor_hour(departure)
    # A plan replayed later may start in the past: never show frames before now.
    start = max(start, floor_hour(clock.now()))
    end = start + hours * HOUR
    load = plan["request"]["load_weight_lb"]

    polylines = [flexpolyline.decode(r["polyline"]) for r in plan["routes"]]
    if not polylines:
        raise Unprocessable("This trip has no routes to draw a corridor around.", code="no_truck_route")
    cfg = settings.HEATMAP
    cells, cell_deg = corridor_cells(
        polylines,
        buffer_m=cfg["BUFFER_MI"] * METERS_PER_MILE,
        cell_deg=cfg["CELL_DEG"],
        max_points=cfg["MAX_POINTS"],
    )

    # Points: corridor cells, then distinct checkpoint cells.
    points: list[tuple[float, float]] = list(cells)
    index: dict[tuple[float, float], int] = {}
    routes_out = []
    for r in plan["routes"]:
        idxs, eta_hours = [], []
        for cp in r["checkpoints"]:
            k = grid_key(cp["lat"], cp["lng"])
            if k not in index:
                index[k] = len(points)
                points.append(k)
            idxs.append(index[k])
            eta = datetime.fromisoformat(cp["eta_utc"].replace("Z", "+00:00"))
            eta_hours.append(round((eta - start) / HOUR, 2))
        routes_out.append({"id": r["id"], "checkpoint_points": idxs, "checkpoint_eta_hours": eta_hours})

    series, source, warnings = fetch_series(points, start, end)
    frames = _frames([series.get(p) for p in points], start, hours, load)
    missing = sum(1 for p in points if series.get(p) is None)
    if source and missing:
        warnings = warnings + [f"No forecast for {missing} of {len(points)} points; shown as -1."]

    result = {
        "trip_id": trip_id,
        "generated_at": _iso(clock.now()),
        "data_source": source,
        "departure_utc": plan["request"]["departure_utc"],
        "load_weight_lb": load,
        "start_utc": _iso(start),
        "hours": hours,
        "times_utc": [_iso(start + h * HOUR) for h in range(hours + 1)],
        "grid": {
            "cell_deg": cell_deg,
            "buffer_mi": cfg["BUFFER_MI"],
            "corridor_points": len(cells),
            "total_points": len(points),
        },
        "points": {"lat": [p[0] for p in points], "lng": [p[1] for p in points]},
        "routes": routes_out,
        "encoding": ENCODING,
        "frames": frames,
        "warnings": warnings,
    }
    cache.set(key, result, settings.CACHE_TTLS["heatmap"])
    return result


def _frames(series: list[HourlySeries | None], start: datetime, hours: int, load: int) -> dict:
    n = len(series)
    risk = [[-1] * n for _ in range(hours + 1)]
    wind = [[-1] * n for _ in range(hours + 1)]
    rain = [[-1] * n for _ in range(hours + 1)]
    snow = [[-1] * n for _ in range(hours + 1)]
    level_cache: dict[tuple, int] = {}
    for i, s in enumerate(series):
        if s is None:
            continue
        offset = round((start - s.start) / HOUR)
        for h in range(hours + 1):
            j = offset + h
            if not 0 <= j < s.hours:
                continue
            w, r, sn = s.wind_mph[j], s.rain_in[j], s.snow_in[j]
            if w is None or r is None or sn is None:
                continue
            w_r, r_r, s_r = round(w, 1), round(r, 2), round(sn, 2)
            key = (w_r, r_r, s_r)
            lvl = level_cache.get(key)
            if lvl is None:
                lvl = level_cache[key] = int(risk_level(w_r, r_r, s_r, load))
            risk[h][i] = lvl
            wind[h][i] = round(w)
            rain[h][i] = round(r_r * 100)
            snow[h][i] = round(s_r * 100)
    return {"risk": risk, "wind_mph": wind, "rain_in_hr_x100": rain, "snow_in_hr_x100": snow}


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
