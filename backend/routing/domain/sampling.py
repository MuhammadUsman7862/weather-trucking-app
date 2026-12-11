"""Checkpoints every N miles along a route, each with its arrival time."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from .geometry import lerp, point_at_distance
from .models import METERS_PER_MILE, Checkpoint, RawRoute

ALLOWED_INTERVALS_MI = (10, 25, 50)


def sample_checkpoints(route: RawRoute, interval_mi: int, departure: datetime) -> list[Checkpoint]:
    """Origin, every whole multiple of the interval, and the destination.

    ETA = departure + the route's interpolated driving time (no rest stops).
    ``segment_m`` runs midpoint-to-midpoint between neighbours, so the
    segments of one route always add up to its length.
    """
    if interval_mi <= 0:
        raise ValueError("interval_mi must be positive")
    if departure.tzinfo is None:
        raise ValueError("departure must be timezone-aware")

    step = interval_mi * METERS_PER_MILE
    length = route.length_m
    targets = [0.0]
    k = 1
    while k * step < length - 1e-6:
        targets.append(k * step)
        k += 1
    if length > 0:
        targets.append(length)

    pts = route.polyline
    cum = route.cum_dist_m
    times = route.cum_time_s
    raw: list[tuple[float, float, float, datetime]] = []
    for d in targets:
        (lat, lng), i, f = point_at_distance(pts, cum, d)
        t = lerp(times[i], times[i + 1], f) if len(pts) > 1 else 0.0
        raw.append((d, lat, lng, departure + timedelta(seconds=t)))

    checkpoints = []
    last = len(raw) - 1
    for idx, (d, lat, lng, eta) in enumerate(raw):
        prev_d = raw[idx - 1][0] if idx > 0 else d
        next_d = raw[idx + 1][0] if idx < last else d
        segment = (d - prev_d) / 2 + (next_d - d) / 2
        kind = "origin" if idx == 0 else "destination" if idx == last else "interval"
        checkpoints.append(Checkpoint(idx, kind, d, lat, lng, eta, segment))
    return checkpoints


def expected_checkpoint_count(length_m: float, interval_mi: int) -> int:
    """Origin + interior multiples + destination (used by tests and docs)."""
    step = interval_mi * METERS_PER_MILE
    interior = max(0, math.ceil(length_m / step - 1e-9) - 1)
    return 2 + interior if length_m > 0 else 1
