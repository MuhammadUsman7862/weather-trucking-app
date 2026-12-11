from routing.domain.distinctness import overlap, select_distinct
from routing.domain.models import METERS_PER_MILE
from routing.domain.route_builder import Section, build_route


def line(rid, pts, minutes):
    from routing.domain.geometry import cumulative_distances

    length = cumulative_distances(pts)[-1]
    return build_route("test", rid, [Section(pts, length, minutes * 60)])


A = [(40.0, -100 + i * 0.01) for i in range(201)]  # ~105 mi due east
NEAR_COPY = [(40.001, lng) for _, lng in A]  # ~110 m north
FAR = [(40.0 + 0.5 * (1 - abs(i - 100) / 100), -100 + i * 0.01) for i in range(201)]


def test_overlap_of_identical_and_disjoint_routes():
    a = line("a", A, 100)
    assert overlap(a, line("b", NEAR_COPY, 100)) == 1.0
    assert overlap(a, line("c", FAR, 110)) < 0.2


def test_select_distinct_drops_copies_and_detours():
    a = line("a", A, 100)
    copy = line("copy", NEAR_COPY, 101)
    alt = line("alt", FAR, 110)
    detour = line("detour", FAR, 200)  # > 1.5x the fastest
    kept, dropped = select_distinct([copy, alt, a, detour], 0.8, 1.4, 1.5)
    assert [r.provider_id for r in kept] == ["a", "alt"]
    assert {r.provider_id for r in dropped} == {"copy", "detour"}
    assert kept[0].length_m > 100 * METERS_PER_MILE
