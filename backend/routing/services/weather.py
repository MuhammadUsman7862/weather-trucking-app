"""Forecast lookups for checkpoints, deduplicated on a coarse grid."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.conf import settings
from django.core.cache import cache

from ..domain.models import Checkpoint, LatLng, WeatherSample
from ..domain.weather_match import HourlySeries, ceil_hour, floor_hour, sample_at
from ..providers.base import ProviderError
from ..providers.registry import weather_chain

log = logging.getLogger(__name__)

GridKey = tuple[float, float]


@dataclass
class WeatherResult:
    samples: list[list[WeatherSample | None]]  # per route, per checkpoint
    source: str | None
    warnings: list[str] = field(default_factory=list)


def grid_key(lat: float, lng: float) -> GridKey:
    step = settings.TRIP_RULES["WEATHER_GRID_DEG"]
    return (round(round(lat / step) * step, 4), round(round(lng / step) * step, 4))


def weather_for(routes_checkpoints: Sequence[Sequence[Checkpoint]]) -> WeatherResult:
    """Match each checkpoint's ETA with the forecast at its grid cell."""
    all_cps = [cp for cps in routes_checkpoints for cp in cps]
    if not all_cps:
        return WeatherResult([], None)
    start = floor_hour(min(cp.eta for cp in all_cps))
    # Fetch at least the heatmap's 48 h so its checkpoint frames hit the cache.
    end = max(ceil_hour(max(cp.eta for cp in all_cps)), start + timedelta(hours=settings.HEATMAP["HOURS"]))
    keys = sorted({grid_key(cp.lat, cp.lng) for cp in all_cps})

    series, source, warnings = fetch_series(keys, start, end)
    samples = []
    beyond = 0
    for cps in routes_checkpoints:
        row = []
        for cp in cps:
            s = series.get(grid_key(cp.lat, cp.lng))
            sample = sample_at(s, cp.eta) if s is not None else None
            if s is not None and sample is None:
                beyond += 1
            row.append(sample)
        samples.append(row)
    if beyond:
        warnings.append(f"{beyond} checkpoint(s) fall outside the forecast window; their risk is unknown.")
    return WeatherResult(samples, source, warnings)


def fetch_series(
    keys: Sequence[GridKey], start: datetime, end: datetime
) -> tuple[dict[GridKey, HourlySeries | None], str | None, list[str]]:
    """Hourly series for each (lat, lng) key over [start, end], cached per key.

    Tries each weather provider in order; if all fail, returns no series and
    a warning so callers can mark the weather unknown.
    """
    series: dict[GridKey, HourlySeries | None] = {}
    chain = weather_chain()
    failures: list[str] = []
    stamp = f"{start:%Y%m%d%H}"

    for provider in chain:
        # One entry per point and start hour; it serves any request that ends
        # no later than the end it was fetched for.
        cache_keys = {k: f"wx:{provider.name}:{k[0]}:{k[1]}:{stamp}" for k in keys}
        hits = cache.get_many(list(cache_keys.values()))
        missing = []
        for k in keys:
            hit = hits.get(cache_keys[k])
            if hit is not None and hit[1] >= end:
                series[k] = hit[0]
            else:
                missing.append(k)
        if not missing:
            return series, provider.name, _source_warning(provider.name, failures)
        try:
            fetched = provider.hourly([LatLng(*k) for k in missing], start, end)
            if len(fetched) != len(missing):
                # Never pair forecasts with the wrong places.
                raise ProviderError(provider.name, f"returned {len(fetched)} series for {len(missing)} points")
        except ProviderError as exc:
            log.warning("weather provider %s failed: %s", provider.name, exc)
            failures.append(str(exc))
            series.clear()
            continue
        to_cache = {}
        for k, s in zip(missing, fetched, strict=True):
            series[k] = s
            if s is not None:
                to_cache[cache_keys[k]] = (s, end)
        if to_cache:
            cache.set_many(to_cache, settings.CACHE_TTLS["weather"])
        return series, provider.name, _source_warning(provider.name, failures)

    # Every provider failed: keep the routes, mark weather unknown.
    return {}, None, [
        "Weather is unavailable right now, so every checkpoint's risk is unknown ("
        + "; ".join(failures) + ")."
    ]


def _source_warning(name: str, failures: list[str]) -> list[str]:
    if name == "mock":
        reason = f" because the live forecast failed ({'; '.join(failures)})" if failures else ""
        return [f"Weather is simulated{reason}; do not use it for real trips."]
    return []
