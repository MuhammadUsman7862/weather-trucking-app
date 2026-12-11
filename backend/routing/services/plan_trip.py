"""Orchestrate a trip plan: geocode -> route -> sample -> weather -> risk -> rank."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import flexpolyline
from django.conf import settings
from django.core.cache import cache

from ..domain.aggregation import summarize
from ..domain.geometry import bbox, haversine_m
from ..domain.models import (
    KG_PER_LB,
    METERS_PER_MILE,
    Level,
    Place,
    ScoredCheckpoint,
    ScoredRoute,
)
from ..domain.ranking import recommend
from ..domain.risk import classify
from ..domain.sampling import sample_checkpoints
from ..errors import Unprocessable, ValidationFailed
from . import clock
from .geocoding import resolve_place
from .routes import find_routes
from .timezones import localize, zone_at, zone_name_at
from .weather import weather_for

FEDERAL_GROSS_LIMIT_LB = 80_000
MIN_TRIP_M = METERS_PER_MILE


@dataclass(frozen=True)
class TripRequest:
    origin: dict
    destination: dict
    departure_local: datetime | None  # naive wall-clock at the origin
    departure: datetime | None  # aware instant, if the client sent an offset
    load_weight_lb: int
    interval_mi: int


def plan_trip(req: TripRequest) -> dict:
    rules = settings.TRIP_RULES
    warnings: list[str] = []

    origin_r = resolve_place(req.origin, "origin")
    dest_r = resolve_place(req.destination, "destination")
    warnings += origin_r.warnings + [w for w in dest_r.warnings if w not in origin_r.warnings]
    origin, destination = origin_r.place, dest_r.place
    if haversine_m((origin.lat, origin.lng), (destination.lat, destination.lng)) < MIN_TRIP_M:
        raise ValidationFailed(
            "Origin and destination are the same place (less than 1 mile apart).",
            field="destination",
        )

    departure_utc, departure_local, tz_name, tz_warning = _resolve_departure(req, origin)
    if tz_warning:
        warnings.append(tz_warning)

    gross_lb = req.load_weight_lb + rules["TARE_WEIGHT_LB"]
    gross_kg = round(gross_lb * KG_PER_LB)
    if gross_lb > FEDERAL_GROSS_LIMIT_LB:
        warnings.append(
            f"Overweight: estimated gross {gross_lb:,} lb exceeds the 80,000 lb federal "
            "limit; a permit is required."
        )

    route_set = find_routes(origin, destination, departure_utc, gross_kg)
    warnings += route_set.warnings

    # r1..rN by ascending duration (stable ids), then rank.
    raw_routes = sorted(route_set.routes, key=lambda r: (r.duration_s, r.length_m))
    checkpoints = [sample_checkpoints(r, req.interval_mi, departure_utc) for r in raw_routes]
    wx = weather_for(checkpoints)
    warnings += wx.warnings

    scored: list[ScoredRoute] = []
    for i, (raw, cps, samples) in enumerate(zip(raw_routes, checkpoints, wx.samples or [[None] * len(c) for c in checkpoints], strict=True)):
        scps = [
            ScoredCheckpoint(cp, s, classify(s, req.load_weight_lb) if s is not None else None)
            for cp, s in zip(cps, samples, strict=True)
        ]
        sr = ScoredRoute(route=raw, checkpoints=scps, summary=summarize(scps), route_id=f"r{i + 1}")
        if sr.summary.weather_coverage < rules["MIN_WEATHER_COVERAGE"]:
            sr.warnings.append("Forecast incomplete for this route; unknown miles are not scored.")
        scored.append(sr)
    _assign_labels(scored)

    rec = recommend(scored, rules["NO_TRAVEL_RANKS_LAST"])
    ranked, safe = rec.ranked, rec.safe_route_available
    recommended = rec.recommended.route_id if rec.recommended else None
    if ranked and not safe:
        warnings.append("No safe route at this departure: every route has No Travel miles.")

    fastest_s = min(r.route.duration_s for r in ranked)
    trip_id = str(uuid.uuid4())
    response = {
        "trip_id": trip_id,
        "generated_at": _iso(clock.now()),
        "request": {
            "origin": _place_json(origin),
            "destination": _place_json(destination),
            "departure_local": departure_local.isoformat(timespec="minutes"),
            "departure_utc": _iso(departure_utc),
            "timezone": tz_name,
            "load_weight_lb": req.load_weight_lb,
            "gross_weight_lb": gross_lb,
            "interval_mi": req.interval_mi,
        },
        "data_sources": {
            "geocoding": _geo_source(origin_r.source, dest_r.source),
            "routing": route_set.source,
            "weather": wx.source,
        },
        "rules": {
            "no_travel_ranks_last": rules["NO_TRAVEL_RANKS_LAST"],
            "tare_weight_lb": rules["TARE_WEIGHT_LB"],
            "ranking": ["severe_miles", "high_miles", "avg_risk", "travel_time"],
        },
        "recommended_route_id": recommended,
        "safe_route_available": safe,
        "routes": [_route_json(r, r.route_id == recommended, fastest_s) for r in ranked],
        "warnings": _dedupe(warnings),
    }
    cache.set(f"plan:{trip_id}", response, settings.CACHE_TTLS["plan"])
    return response


def get_plan(trip_id: str) -> dict | None:
    return cache.get(f"plan:{trip_id}")


# --- helpers ---------------------------------------------------------------


def _resolve_departure(req: TripRequest, origin: Place):
    rules = settings.TRIP_RULES
    zone = zone_at(origin.lat, origin.lng)
    warning = None
    if req.departure is not None:
        dep = req.departure.astimezone(timezone.utc)
    else:
        local, warning = localize(req.departure_local, zone)
        dep = local.astimezone(timezone.utc)

    now = clock.now()
    grace = timedelta(minutes=rules["DEPARTURE_PAST_GRACE_MIN"])
    latest = now + timedelta(days=rules["DEPARTURE_MAX_DAYS_AHEAD"])
    if dep < now - grace:
        raise Unprocessable(
            "Departure time is in the past.", code="departure_out_of_range", field="departure_local"
        )
    if dep > latest:
        raise Unprocessable(
            f"Departure must be within {rules['DEPARTURE_MAX_DAYS_AHEAD']} days so the forecast covers the trip.",
            code="departure_out_of_range",
            field="departure_local",
        )
    if dep < now:
        dep = now.replace(second=0, microsecond=0)
    dep_local = dep.astimezone(zone)
    return dep, dep_local, zone.key, warning


def _assign_labels(routes: list[ScoredRoute]) -> None:
    for r in routes:
        names = list(dict.fromkeys(r.route.labels))[:2]
        r.label = "via " + ", ".join(names) if names else f"Route {r.route_id[1:]}"
    seen: dict[str, int] = {}
    for r in routes:
        seen[r.label] = seen.get(r.label, 0) + 1
    for r in routes:
        if seen[r.label] > 1:
            r.label = f"{r.label} · {r.route.length_m / METERS_PER_MILE:,.0f} mi"


def _route_json(r: ScoredRoute, recommended: bool, fastest_s: float) -> dict:
    s = r.summary
    raw = r.route
    arrival = r.checkpoints[-1].checkpoint.eta if r.checkpoints else None
    dest = r.checkpoints[-1].checkpoint if r.checkpoints else None
    miles = {lvl.api_name: round(s.miles_by_level[lvl], 1) for lvl in Level}
    miles["unknown"] = round(s.unknown_miles, 1)
    return {
        "id": r.route_id,
        "rank": r.rank,
        "recommended": recommended,
        "decided_by": r.decided_by,
        "label": r.label,
        "provider": raw.provider,
        "provider_route_id": raw.provider_id,
        "distance_mi": round(raw.length_m / METERS_PER_MILE, 1),
        "duration_s": round(raw.duration_s),
        "time_vs_fastest_s": round(raw.duration_s - fastest_s),
        "arrival_utc": _iso(arrival) if arrival else None,
        "arrival_local": _local_iso(arrival, dest.lat, dest.lng) if dest else None,
        "polyline": flexpolyline.encode(list(raw.polyline), precision=5),
        "polyline_format": "here_flexible_polyline",
        "bbox": [round(v, 5) for v in bbox(raw.polyline)],
        "via": {"lat": raw.via.lat, "lng": raw.via.lng} if raw.via else None,
        "summary": {
            "miles_by_level": miles,
            "avg_risk": round(s.avg_risk, 2) if s.avg_risk is not None else None,
            "worst_level": s.worst_level.api_name if s.worst_level is not None else "unknown",
            "weather_coverage": round(s.weather_coverage, 3),
            "forecast_incomplete": s.weather_coverage < settings.TRIP_RULES["MIN_WEATHER_COVERAGE"],
            "has_no_travel": s.has_no_travel,
            "no_travel_checkpoints": list(s.no_travel_checkpoints),
        },
        "checkpoints": [_checkpoint_json(sc) for sc in r.checkpoints],
        "warnings": r.warnings,
    }


def _checkpoint_json(sc: ScoredCheckpoint) -> dict:
    cp, w, risk = sc.checkpoint, sc.weather, sc.risk
    return {
        "index": cp.index,
        "kind": cp.kind,
        "distance_mi": round(cp.distance_m / METERS_PER_MILE, 1),
        "segment_mi": round(cp.segment_m / METERS_PER_MILE, 2),
        "lat": round(cp.lat, 5),
        "lng": round(cp.lng, 5),
        "eta_utc": _iso(cp.eta),
        "eta_local": _local_iso(cp.eta, cp.lat, cp.lng),
        "timezone": zone_name_at(round(cp.lat, 3), round(cp.lng, 3)),
        "weather": None if w is None else {
            "wind_mph": round(w.wind_mph, 1),
            "gust_mph": round(w.gust_mph, 1) if w.gust_mph is not None else None,
            "rain_in_hr": round(w.rain_in_hr, 2),
            "snow_in_hr": round(w.snow_in_hr, 2),
            "forecast_hour_utc": _iso(w.valid_time),
        },
        "risk": {"level": "unknown", "reasons": ["No forecast for this time and place"]}
        if risk is None
        else {
            "level": risk.level.api_name,
            "score": int(risk.level),
            "wind": risk.wind.api_name,
            "rain": risk.rain.api_name,
            "snow": risk.snow.api_name,
            "load_rule": risk.load_rule,
            "reasons": list(risk.reasons),
        },
    }


def _place_json(p: Place) -> dict:
    return {"label": p.label, "lat": round(p.lat, 6), "lng": round(p.lng, 6)}


def _geo_source(a: str, b: str) -> str:
    sources = [s for s in dict.fromkeys([a, b]) if s != "input"]
    return ",".join(sources) if sources else "input"


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _local_iso(t: datetime, lat: float, lng: float) -> str:
    return t.astimezone(zone_at(lat, lng)).isoformat(timespec="seconds")


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))
