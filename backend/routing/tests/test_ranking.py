"""The recommendation hierarchy: No Travel gate, then
1. fewest Severe miles, 2. fewest High miles, 3. lowest average risk,
4. shortest travel time."""

from itertools import permutations

import pytest

from routing.domain.models import Level
from routing.domain.ranking import has_safe_route, rank_key, rank_routes, recommend

from .helpers import route

L, M, H, S, N = Level.LOW, Level.MODERATE, Level.HIGH, Level.SEVERE, Level.NO_TRAVEL


def order(routes, **kw):
    return [r.route_id for r in rank_routes(routes, **kw)]


# --- Each criterion decides when everything above it ties -------------------


def test_1_fewest_severe_miles():
    a = route("a", 600, [S, L, L, L])
    b = route("b", 700, [L, L, L, L])
    assert order([a, b]) == ["b", "a"]
    assert rank_routes([a, b])[0].decided_by == "fewest Severe miles"


def test_2_fewest_high_miles_when_severe_ties():
    a = route("a", 600, [S, H, H, L])
    b = route("b", 700, [S, H, L, L])
    assert order([a, b]) == ["b", "a"]
    assert rank_routes([a, b])[0].decided_by == "fewest High miles"


def test_3_lowest_average_risk_when_severe_and_high_tie():
    a = route("a", 600, [H, M, M, L])
    b = route("b", 700, [H, M, L, L])
    assert order([a, b]) == ["b", "a"]
    assert rank_routes([a, b])[0].decided_by == "lowest average risk"


def test_4_shortest_travel_time_when_all_risk_ties():
    a = route("a", 700, [H, M, L, L])
    b = route("b", 600, [L, M, L, H])
    assert order([a, b]) == ["b", "a"]
    assert rank_routes([a, b])[0].decided_by == "shortest travel time"


# --- A higher criterion is never outweighed by lower ones -------------------


def test_severe_beats_much_worse_high_average_and_time():
    one_severe = route("one_severe", 600, [S, L, L, L])
    no_severe = route("no_severe", 1200, [H, H, H, H])
    assert order([one_severe, no_severe]) == ["no_severe", "one_severe"]


def test_high_beats_much_worse_average_and_time():
    more_high = route("more_high", 600, [H, H, L, L])
    fewer_high = route("fewer_high", 900, [H, M, M, M])
    assert fewer_high.summary.avg_risk > more_high.summary.avg_risk
    assert order([more_high, fewer_high]) == ["fewer_high", "more_high"]


def test_average_beats_much_longer_time():
    calm = route("calm", 900, [L, L, L, L])
    breezy = route("breezy", 600, [M, L, L, L])
    assert order([calm, breezy]) == ["calm", "breezy"]


def test_severe_miles_compare_miles_not_checkpoint_counts():
    # Two short Severe stubs (2 x 5 mi) beat one long Severe stretch (25 mi).
    stubs = route("stubs", 600, [S, L, S], [5, 40, 5])
    stretch = route("stretch", 600, [L, S, L], [12.5, 25, 12.5])
    assert order([stretch, stubs]) == ["stubs", "stretch"]


# --- Ties and rounding ------------------------------------------------------


def test_sub_tenth_mile_difference_is_a_tie():
    a = route("a", 600, [S, L], [25.04, 25])
    b = route("b", 599, [S, L], [25.00, 25.04])
    # Severe 25.0 vs 25.0 after rounding; High 0; average differs only in the
    # 4th decimal; so travel time decides.
    assert order([a, b]) == ["b", "a"]
    assert rank_routes([a, b])[0].decided_by == "shortest travel time"


def test_seconds_do_not_decide_travel_time():
    a = route("a", 600.2, [L, L])
    b = route("b", 599.9, [L, L])  # both 600 min after rounding
    assert order([b, a]) == ["a", "b"]  # provider id tiebreak
    assert rank_routes([a, b])[0].decided_by == "identical scores (provider order)"


def test_identical_routes_keep_a_stable_order():
    routes = [route(rid, 600, [L, M]) for rid in ("r2", "r3", "r1")]
    assert order(routes) == ["r1", "r2", "r3"]


@pytest.mark.parametrize("perm", list(permutations(range(4))))
def test_input_order_never_changes_the_ranking(perm):
    pool = [
        route("severe", 500, [S, L, L]),
        route("high", 700, [H, H, L]),
        route("mod", 800, [M, M, L]),
        route("calm", 900, [L, L, L]),
    ]
    assert order([pool[i] for i in perm]) == ["calm", "mod", "high", "severe"]


# --- No Travel gate ---------------------------------------------------------


def test_no_travel_sorts_last_even_with_fewer_severe_miles():
    blocked = route("blocked", 500, [N, L, L])
    severe = route("severe", 900, [S, S, S])
    assert order([blocked, severe]) == ["severe", "blocked"]
    ranked = rank_routes([blocked, severe])
    assert ranked[1].decided_by == "No Travel miles"


def test_blocked_routes_rank_by_fewest_no_travel_miles_then_the_hierarchy():
    worst = route("worst", 500, [N, N, L])
    least = route("least", 900, [N, S, S])
    tied = route("tied", 900, [N, H, L])
    assert order([worst, least, tied]) == ["tied", "least", "worst"]


def test_gate_can_be_turned_off_to_count_no_travel_as_severe():
    blocked = route("blocked", 500, [N, L, L])  # 25 "Severe" miles
    severe = route("severe", 900, [S, S, L])  # 50 Severe miles
    assert order([blocked, severe], no_travel_ranks_last=False) == ["blocked", "severe"]
    key = rank_key(blocked, no_travel_ranks_last=False)
    assert (key.no_travel_gate, key.severe_miles) == (0, 25.0)


# --- Unknown weather ---------------------------------------------------------


def test_unknown_miles_are_not_hazard_miles():
    known = route("known", 600, [H, L])
    unknown = route("unknown", 600, [None, L])
    assert order([known, unknown]) == ["unknown", "known"]


# --- Recommendation ----------------------------------------------------------


def test_recommend_picks_the_top_safe_route():
    rec = recommend([route("a", 600, [S, L]), route("b", 700, [L, L]), route("c", 500, [N, L])])
    assert rec.recommended.route_id == "b"
    assert rec.safe_route_available
    assert [r.rank for r in rec.ranked] == [1, 2, 3]
    assert [r.route_id for r in rec.ranked] == ["b", "a", "c"]


def test_no_recommendation_when_every_route_has_no_travel():
    rec = recommend([route("a", 600, [N, N]), route("b", 700, [N, L])])
    assert rec.recommended is None
    assert not rec.safe_route_available
    assert rec.ranked[0].route_id == "b"  # least blocked shown first
    assert not has_safe_route(rec.ranked)


def test_gate_off_always_recommends_the_top_route():
    rec = recommend([route("a", 600, [N, N]), route("b", 700, [N, L])], no_travel_ranks_last=False)
    assert rec.recommended.route_id == "b"
    assert not rec.safe_route_available


def test_single_and_empty():
    rec = recommend([route("only", 600, [L])])
    assert rec.recommended.route_id == "only"
    assert rec.ranked[0].decided_by == "only route"
    empty = recommend([])
    assert empty.recommended is None and empty.ranked == []


def test_design_doc_worked_example():
    r1 = route("r1", 890, [H, H, H] + [L] * 33)
    r2 = route("r2", 930, [H] + [L] * 35)
    r3 = route("r3", 970, [N, S, S] + [L] * 33)
    rec = recommend([r1, r2, r3])
    assert [r.route_id for r in rec.ranked] == ["r2", "r1", "r3"]
    assert [r.decided_by for r in rec.ranked] == ["fewest High miles", "fewest High miles", "No Travel miles"]
