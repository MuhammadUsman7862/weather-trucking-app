"""Grid of forecast points covering the trip corridor.

The corridor is every grid cell whose centre lies within ``buffer_m`` of any
route. Cells start at ``cell_deg`` and coarsen until the count fits
``max_points``, so a cross-country trip and a 50-mile hop both produce a
payload of bounded size.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from .geometry import Coord, cumulative_distances, haversine_m, resample

METERS_PER_DEG_LAT = 111_320.0
CELL_LADDER = (0.25, 0.375, 0.5, 0.75, 1.0, 1.5, 2.0)


def corridor_cells(
    polylines: Sequence[Sequence[Coord]],
    buffer_m: float,
    cell_deg: float = 0.25,
    max_points: int = 400,
) -> tuple[list[Coord], float]:
    """Cell centres (lat, lng) inside the corridor, and the cell size used."""
    samples = _samples(polylines, step_m=max(1_000.0, min(buffer_m / 3, 8_000.0)))
    ladder = [c for c in CELL_LADDER if c >= cell_deg] or [cell_deg]
    if ladder[0] != cell_deg:
        ladder.insert(0, cell_deg)
    cells: list[Coord] = []
    for size in ladder:
        cells = _cells_within(samples, buffer_m, size)
        if len(cells) <= max_points:
            return cells, size
    # Even the coarsest grid is too big: keep an even subset.
    stride = math.ceil(len(cells) / max_points)
    return cells[::stride], ladder[-1]


def _samples(polylines: Sequence[Sequence[Coord]], step_m: float) -> list[Coord]:
    out: list[Coord] = []
    for line in polylines:
        if not line:
            continue
        if len(line) == 1:
            out.append(tuple(line[0]))
            continue
        out.extend(resample(line, cumulative_distances(line), step_m))
    return out


def _cells_within(samples: Sequence[Coord], buffer_m: float, size: float) -> list[Coord]:
    found: set[tuple[int, int]] = set()
    dlat = buffer_m / METERS_PER_DEG_LAT
    for lat, lng in samples:
        dlng = buffer_m / (METERS_PER_DEG_LAT * max(math.cos(math.radians(lat)), 0.05))
        for i in range(math.floor((lat - dlat) / size), math.floor((lat + dlat) / size) + 1):
            c_lat = (i + 0.5) * size
            if not -90 < c_lat < 90:
                continue
            for j in range(math.floor((lng - dlng) / size), math.floor((lng + dlng) / size) + 1):
                if (i, j) in found:
                    continue
                if haversine_m((lat, lng), (c_lat, (j + 0.5) * size)) <= buffer_m:
                    found.add((i, j))
    centres = [
        (round((i + 0.5) * size, 4), round(((j + 0.5) * size + 540) % 360 - 180, 4))
        for i, j in sorted(found)
    ]
    return centres
