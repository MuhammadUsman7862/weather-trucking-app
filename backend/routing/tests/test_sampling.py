from datetime import datetime, timedelta, timezone

import pytest

from routing.domain.models import METERS_PER_MILE
from routing.domain.route_builder import Section, Span, build_route
from routing.domain.sampling import expected_checkpoint_count, sample_checkpoints

DEP = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)


def straight_route(miles: float, hours: float, n: int = 50):
    # A due-east line along the equator, scaled to exact provider totals.
    pts = [(0.0, i * 0.02) for i in range(n + 1)]
    return build_route("test", "t", [Section(pts, miles * METERS_PER_MILE, hours * 3600)])


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_counts_and_segments_sum_to_length(interval):
    route = straight_route(60, 1)
    cps = sample_checkpoints(route, interval, DEP)
    assert len(cps) == expected_checkpoint_count(route.length_m, interval)
    assert sum(c.segment_m for c in cps) == pytest.approx(route.length_m)
    assert cps[0].kind == "origin" and cps[-1].kind == "destination"
    assert all(c.kind == "interval" for c in cps[1:-1])


def test_design_doc_example_60_miles_every_25():
    cps = sample_checkpoints(straight_route(60, 1), 25, DEP)
    assert [round(c.distance_m / METERS_PER_MILE, 1) for c in cps] == [0, 25, 50, 60]
    assert [round(c.segment_m / METERS_PER_MILE, 1) for c in cps] == [12.5, 25, 17.5, 5]


def test_eta_is_interpolated_and_monotonic():
    cps = sample_checkpoints(straight_route(100, 2), 25, DEP)
    etas = [c.eta for c in cps]
    assert etas == sorted(etas)
    assert cps[0].eta == DEP
    assert cps[-1].eta == DEP + timedelta(hours=2)
    # Uniform speed: 25 mi of 100 mi in 2 h is 30 min.
    assert abs((cps[1].eta - DEP).total_seconds() - 1800) < 1


def test_route_shorter_than_interval_has_origin_and_destination():
    cps = sample_checkpoints(straight_route(8, 0.2), 10, DEP)
    assert [c.kind for c in cps] == ["origin", "destination"]
    assert sum(c.segment_m for c in cps) == pytest.approx(8 * METERS_PER_MILE)


def test_exact_multiple_does_not_duplicate_destination():
    cps = sample_checkpoints(straight_route(50, 1), 25, DEP)
    assert [round(c.distance_m / METERS_PER_MILE) for c in cps] == [0, 25, 50]


def test_spans_drive_per_vertex_time():
    # First half slow (3 h), second half fast (1 h).
    pts = [(0.0, i * 0.02) for i in range(11)]
    sec = Section(pts, 100 * METERS_PER_MILE, 4 * 3600, spans=[Span(0, None, 3 * 3600), Span(5, None, 3600)])
    route = build_route("test", "t", [sec])
    cps = sample_checkpoints(route, 50, DEP)
    assert abs((cps[1].eta - DEP).total_seconds() - 3 * 3600) < 60


def test_multiple_sections_are_joined():
    a = Section([(0, 0), (0, 0.5)], 30 * METERS_PER_MILE, 1800)
    b = Section([(0, 0.5), (0, 1.0)], 30 * METERS_PER_MILE, 1800)
    route = build_route("test", "t", [a, b])
    assert len(route.polyline) == 3
    assert route.length_m == pytest.approx(60 * METERS_PER_MILE)
    assert route.duration_s == pytest.approx(3600)


def test_naive_departure_is_rejected():
    with pytest.raises(ValueError):
        sample_checkpoints(straight_route(60, 1), 25, datetime(2026, 12, 10))
