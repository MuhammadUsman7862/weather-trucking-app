"""Rank scored routes and pick the recommendation.

The brief's order, after a No Travel gate it implies but does not spell out:

  0. No Travel gate: a route with any No Travel checkpoint sorts below every
     route without one; among blocked routes, fewer No Travel miles first.
     (Configurable: with ``no_travel_ranks_last=False`` there is no gate and
     No Travel miles count as Severe miles.)
  1. fewest Severe miles
  2. fewest High miles
  3. lowest average risk score
  4. shortest travel time
  5. provider route id, so equal routes keep a stable order

Values are rounded before comparing (0.1 mi, 0.01 score, whole minutes) so
float noise a driver could not notice never decides a tie.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .aggregation import summarize
from .models import ScoredRoute

__all__ = ["RankKey", "Recommendation", "rank_key", "rank_routes", "recommend", "has_safe_route", "summarize"]

CRITERIA_TEXT = {
    "no_travel_gate": "No Travel miles",
    "no_travel_miles": "fewer No Travel miles",
    "severe_miles": "fewest Severe miles",
    "high_miles": "fewest High miles",
    "avg_risk": "lowest average risk",
    "travel_time": "shortest travel time",
    "tiebreak": "identical scores (provider order)",
}


@dataclass(frozen=True, order=True)
class RankKey:
    """Field order is the comparison order."""

    no_travel_gate: int
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    avg_risk: float
    travel_time: int  # minutes
    tiebreak: str

    def first_difference(self, other: RankKey) -> str:
        for name in self.__dataclass_fields__:
            if getattr(self, name) != getattr(other, name):
                return name
        return "tiebreak"


@dataclass(frozen=True)
class Recommendation:
    ranked: list[ScoredRoute]
    recommended: ScoredRoute | None  # None when every route has No Travel miles
    safe_route_available: bool


def rank_key(route: ScoredRoute, no_travel_ranks_last: bool = True) -> RankKey:
    s = route.summary
    no_travel = round(s.no_travel_miles, 1)
    severe = round(s.severe_miles, 1)
    if no_travel_ranks_last:
        gate, blocked_miles = (1 if s.has_no_travel else 0), no_travel
    else:
        gate, blocked_miles, severe = 0, 0.0, round(s.severe_miles + s.no_travel_miles, 1)
    return RankKey(
        no_travel_gate=gate,
        no_travel_miles=blocked_miles,
        severe_miles=severe,
        high_miles=round(s.high_miles, 1),
        avg_risk=round(s.avg_risk if s.avg_risk is not None else 0.0, 2),
        travel_time=round(route.route.duration_s / 60),
        tiebreak=route.route.provider_id,
    )


def rank_routes(routes: Sequence[ScoredRoute], no_travel_ranks_last: bool = True) -> list[ScoredRoute]:
    """Sort best-first; fill ``rank`` and ``decided_by`` on each route.

    ``decided_by`` compares the best route with the runner-up, and every
    other route with the route just above it.
    """
    keyed = sorted(((rank_key(r, no_travel_ranks_last), r) for r in routes), key=lambda kr: kr[0])
    for i, (key, route) in enumerate(keyed):
        route.rank = i + 1
        if len(keyed) == 1:
            route.decided_by = "only route"
            continue
        other = keyed[1][0] if i == 0 else keyed[i - 1][0]
        route.decided_by = CRITERIA_TEXT[key.first_difference(other)]
    return [r for _, r in keyed]


def has_safe_route(routes: Sequence[ScoredRoute]) -> bool:
    return any(not r.summary.has_no_travel for r in routes)


def recommend(routes: Sequence[ScoredRoute], no_travel_ranks_last: bool = True) -> Recommendation:
    """Rank routes and pick the best one that has no No Travel checkpoint.

    With the gate off, the top-ranked route is always recommended.
    """
    ranked = rank_routes(routes, no_travel_ranks_last)
    if not ranked:
        return Recommendation([], None, False)
    safe = has_safe_route(ranked)
    if no_travel_ranks_last:
        best = ranked[0] if safe else None
    else:
        best = ranked[0]
    return Recommendation(ranked, best, safe)
