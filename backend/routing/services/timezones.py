"""Resolve the driver's local departure time and per-checkpoint time zones."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

from timezonefinder import TimezoneFinder


@lru_cache(maxsize=1)
def _finder() -> TimezoneFinder:
    return TimezoneFinder(in_memory=True)


@lru_cache(maxsize=4096)
def zone_name_at(lat: float, lng: float) -> str:
    name = _finder().timezone_at(lat=lat, lng=lng)
    return name or "UTC"


def zone_at(lat: float, lng: float) -> ZoneInfo:
    return ZoneInfo(zone_name_at(round(lat, 3), round(lng, 3)))


def localize(naive: datetime, zone: ZoneInfo) -> tuple[datetime, str | None]:
    """Attach ``zone`` to a wall-clock time, handling DST edges.

    * A time skipped by spring-forward moves to the first valid minute.
    * A time repeated by fall-back takes the first occurrence (fold=0).
    Returns the aware datetime and a warning when either case applied.
    """
    first = naive.replace(tzinfo=zone, fold=0)
    second = naive.replace(tzinfo=zone, fold=1)
    roundtrip = first.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
    if roundtrip != naive:
        # Non-existent local time: walk forward minute by minute to valid time.
        probe = naive
        for _ in range(24 * 60):
            probe += timedelta(minutes=1)
            cand = probe.replace(tzinfo=zone)
            if cand.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) == probe:
                return cand, (
                    f"{naive:%H:%M} does not exist on {naive:%Y-%m-%d} in {zone.key} "
                    f"(clocks spring forward); using {probe:%H:%M}."
                )
    if first.utcoffset() != second.utcoffset():
        return first, (
            f"{naive:%H:%M} occurs twice on {naive:%Y-%m-%d} in {zone.key} "
            "(clocks fall back); using the first occurrence."
        )
    return first, None
