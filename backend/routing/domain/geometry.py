"""Small spherical-geometry helpers (no external GIS dependency)."""

from __future__ import annotations

import math
from collections.abc import Sequence

EARTH_RADIUS_M = 6_371_008.8

Coord = tuple[float, float]  # (lat, lng)


def haversine_m(a: Coord, b: Coord) -> float:
    lat1, lng1 = math.radians(a[0]), math.radians(a[1])
    lat2, lng2 = math.radians(b[0]), math.radians(b[1])
    dlat, dlng = lat2 - lat1, lng2 - lng1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def lerp(a: float, b: float, f: float) -> float:
    return a + (b - a) * f


def lerp_coord(a: Coord, b: Coord, f: float) -> Coord:
    return (lerp(a[0], b[0], f), lerp(a[1], b[1], f))


def cumulative_distances(points: Sequence[Coord]) -> list[float]:
    out = [0.0]
    for i in range(1, len(points)):
        out.append(out[-1] + haversine_m(points[i - 1], points[i]))
    return out


def spread(total: float, weights: Sequence[float]) -> list[float]:
    """Split ``total`` across items in proportion to ``weights``."""
    s = sum(weights)
    if s <= 0:
        n = len(weights)
        return [total / n] * n if n else []
    return [total * w / s for w in weights]


def point_at_distance(
    points: Sequence[Coord], cum: Sequence[float], d: float
) -> tuple[Coord, int, float]:
    """Interpolate the point ``d`` metres along a polyline.

    Returns the coordinate, the index ``i`` of the vertex at or before it and
    the fraction ``f`` along segment i -> i+1.
    """
    import bisect

    if len(points) == 1:
        return points[0], 0, 0.0
    i = bisect.bisect_right(cum, d) - 1
    i = max(0, min(i, len(points) - 2))
    seg = cum[i + 1] - cum[i]
    f = (d - cum[i]) / seg if seg > 0 else 0.0
    f = max(0.0, min(1.0, f))
    return lerp_coord(points[i], points[i + 1], f), i, f


def resample(points: Sequence[Coord], cum: Sequence[float], step_m: float) -> list[Coord]:
    """Points every ``step_m`` metres along a polyline, ends included."""
    total = cum[-1]
    if total <= 0:
        return [points[0]]
    n = max(1, int(total // step_m))
    out = [point_at_distance(points, cum, k * step_m)[0] for k in range(n + 1)]
    if total - n * step_m > 1e-6:
        out.append(points[-1])
    return out


def offset_point(origin: Coord, bearing_deg: float, distance_m: float) -> Coord:
    """Destination point given a start, bearing and distance on the sphere."""
    lat1, lng1 = math.radians(origin[0]), math.radians(origin[1])
    brg = math.radians(bearing_deg)
    dr = distance_m / EARTH_RADIUS_M
    lat2 = math.asin(math.sin(lat1) * math.cos(dr) + math.cos(lat1) * math.sin(dr) * math.cos(brg))
    lng2 = lng1 + math.atan2(
        math.sin(brg) * math.sin(dr) * math.cos(lat1),
        math.cos(dr) - math.sin(lat1) * math.sin(lat2),
    )
    return (math.degrees(lat2), (math.degrees(lng2) + 540) % 360 - 180)


def initial_bearing(a: Coord, b: Coord) -> float:
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    dlng = math.radians(b[1] - a[1])
    x = math.sin(dlng) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlng)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def bbox(points: Sequence[Coord]) -> list[float]:
    """[min_lng, min_lat, max_lng, max_lat], GeoJSON order."""
    lats = [p[0] for p in points]
    lngs = [p[1] for p in points]
    return [min(lngs), min(lats), max(lngs), max(lats)]
