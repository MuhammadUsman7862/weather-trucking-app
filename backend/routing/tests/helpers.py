"""Builders for scored routes in aggregation and ranking tests."""

from __future__ import annotations

from datetime import datetime, timezone

from routing.domain.aggregation import summarize
from routing.domain.models import (
    METERS_PER_MILE,
    Checkpoint,
    Level,
    RawRoute,
    RiskResult,
    ScoredCheckpoint,
    ScoredRoute,
)

T = datetime(2026, 12, 10, tzinfo=timezone.utc)


def checkpoints(levels: list[Level | None], segments_mi: list[float] | None = None) -> list[ScoredCheckpoint]:
    segments_mi = segments_mi or [25.0] * len(levels)
    out, d = [], 0.0
    for i, (lvl, seg) in enumerate(zip(levels, segments_mi)):
        cp = Checkpoint(i, "interval", d * METERS_PER_MILE, 0.0, 0.0, T, seg * METERS_PER_MILE)
        risk = None if lvl is None else RiskResult(lvl, lvl, Level.LOW, Level.LOW, None, ())
        out.append(ScoredCheckpoint(cp, None, risk))
        d += seg
    return out


def route(rid: str, minutes: float, levels: list[Level | None], segments_mi: list[float] | None = None) -> ScoredRoute:
    cps = checkpoints(levels, segments_mi)
    length = sum(c.checkpoint.segment_m for c in cps)
    raw = RawRoute("test", rid, ((0.0, 0.0), (0.0, 1.0)), (0.0, length), (0.0, minutes * 60))
    return ScoredRoute(raw, cps, summarize(cps), route_id=rid)
