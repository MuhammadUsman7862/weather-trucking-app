from routing.domain.corridor import corridor_cells
from routing.domain.geometry import cumulative_distances, haversine_m, resample
from routing.domain.models import METERS_PER_MILE

BUFFER = 25 * METERS_PER_MILE
# Denver -> Chicago-ish straight line, and a coast-to-coast line.
SHORT = [(39.74, -104.99), (41.88, -87.63)]
LONG = [(34.05, -118.24), (40.71, -74.01)]


def dense(line):
    return resample(line, cumulative_distances(line), 2_000)


def test_every_cell_centre_is_inside_the_buffer():
    line = dense(SHORT)
    cells, size = corridor_cells([line], BUFFER, 0.25, 10_000)
    assert size == 0.25 and len(cells) > 100
    for c in cells:
        assert min(haversine_m(c, p) for p in line) <= BUFFER + 10_000  # sample spacing slack


def test_no_gaps_along_the_route():
    line = dense(SHORT)
    cells, size = corridor_cells([line], BUFFER, 0.25, 10_000)
    half_diag = haversine_m((0, 0), (size / 2, size / 2))
    for p in line[::10]:
        assert min(haversine_m(p, c) for c in cells) <= half_diag + 1_000


def test_grid_coarsens_to_respect_the_point_cap():
    cells, size = corridor_cells([dense(LONG)], BUFFER, 0.25, 400)
    assert len(cells) <= 400
    assert size > 0.25


def test_overlapping_routes_do_not_duplicate_cells():
    one, _ = corridor_cells([dense(SHORT)], BUFFER, 0.25, 10_000)
    two, _ = corridor_cells([dense(SHORT), dense(SHORT)], BUFFER, 0.25, 10_000)
    assert len(one) == len(two) == len(set(two))


def test_tiny_trip_still_has_cells():
    cells, _ = corridor_cells([[(39.74, -104.99), (39.75, -104.98)]], BUFFER, 0.25, 400)
    assert 1 <= len(cells) <= 20
