"""Keep only routes that are genuinely different and not absurd detours."""

from __future__ import annotations

import math
from collections.abc import Sequence

from .geometry import Coord, haversine_m, resample
from .models import RawRoute

SAMPLE_STEP_M = 400.0  # about 0.25 mi
INDEX_STEP_M = 50.0
NEAR_M = 250.0
_CELL_DEG = 0.005  # about 550 m of latitude


def overlap(a: RawRoute, b: RawRoute) -> float:
    """Share of the shorter route lying within 250 m of the other route."""
    short, long_ = (a, b) if a.length_m <= b.length_m else (b, a)
    if short.length_m <= 0:
        return 1.0
    probes = resample(short.polyline, short.cum_dist_m, SAMPLE_STEP_M)
    index = _GridIndex(resample(long_.polyline, long_.cum_dist_m, INDEX_STEP_M))
    near = sum(1 for p in probes if index.within(p, NEAR_M))
    return near / len(probes)


def select_distinct(
    routes: Sequence[RawRoute],
    max_overlap: float,
    max_length_ratio: float,
    max_duration_ratio: float,
    limit: int = 3,
) -> tuple[list[RawRoute], list[RawRoute]]:
    """Fastest first; drop detours and near-copies. Returns (kept, dropped)."""
    if not routes:
        return [], []
    ordered = sorted(routes, key=lambda r: (r.duration_s, r.length_m))
    shortest = min(r.length_m for r in ordered)
    fastest = ordered[0].duration_s
    kept: list[RawRoute] = []
    dropped: list[RawRoute] = []
    for r in ordered:
        too_long = r.length_m > max_length_ratio * shortest
        too_slow = r.duration_s > max_duration_ratio * fastest
        if kept and (too_long or too_slow):
            dropped.append(r)
            continue
        if any(overlap(r, k) >= max_overlap for k in kept):
            dropped.append(r)
            continue
        kept.append(r)
        if len(kept) == limit:
            break
    return kept, dropped


class _GridIndex:
    def __init__(self, points: Sequence[Coord]):
        self.cells: dict[tuple[int, int], list[Coord]] = {}
        for p in points:
            self.cells.setdefault(self._key(p), []).append(p)

    @staticmethod
    def _key(p: Coord) -> tuple[int, int]:
        return (math.floor(p[0] / _CELL_DEG), math.floor(p[1] / _CELL_DEG))

    def within(self, p: Coord, radius_m: float) -> bool:
        ky, kx = self._key(p)
        # Longitude cells shrink with latitude; widen the search to match.
        lng_cells = max(1, math.ceil(1 / max(math.cos(math.radians(p[0])), 0.1)))
        for dy in (-1, 0, 1):
            for dx in range(-lng_cells, lng_cells + 1):
                for q in self.cells.get((ky + dy, kx + dx), ()):
                    if haversine_m(p, q) <= radius_m:
                        return True
        return False
