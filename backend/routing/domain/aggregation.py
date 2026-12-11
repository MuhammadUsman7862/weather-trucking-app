"""Mile-weighted risk aggregation over a route's checkpoints.

Each checkpoint stands for ``segment_m`` of road (midpoint to midpoint with
its neighbours), so a route's level miles always add up to its length:

* miles per level = sum of segment miles of checkpoints at that level
* average risk    = sum(score x segment miles) / known segment miles,
                    with Low 0, Moderate 1, High 2, Severe 3, No Travel 4
* unknown miles   = checkpoints without a forecast; they count toward no
                    level and are left out of the average
* No Travel flag  = any checkpoint at No Travel, with its index
"""

from __future__ import annotations

from collections.abc import Sequence

from .models import METERS_PER_MILE, Level, RouteSummary, ScoredCheckpoint
from .thresholds import LEVEL_SCORE


def summarize(checkpoints: Sequence[ScoredCheckpoint]) -> RouteSummary:
    miles = {level: 0.0 for level in Level}
    unknown = 0.0
    weighted = 0.0
    known = 0.0
    worst: Level | None = None
    no_travel: list[int] = []
    for sc in checkpoints:
        seg_mi = sc.checkpoint.segment_m / METERS_PER_MILE
        if sc.risk is None:
            unknown += seg_mi
            continue
        level = sc.risk.level
        miles[level] += seg_mi
        weighted += LEVEL_SCORE[level] * seg_mi
        known += seg_mi
        worst = level if worst is None else max(worst, level)
        if level == Level.NO_TRAVEL:
            no_travel.append(sc.checkpoint.index)
    total = known + unknown
    return RouteSummary(
        miles_by_level=miles,
        unknown_miles=unknown,
        avg_risk=(weighted / known) if known > 0 else None,
        weather_coverage=(known / total) if total > 0 else 0.0,
        worst_level=worst,
        no_travel_checkpoints=tuple(no_travel),
    )
