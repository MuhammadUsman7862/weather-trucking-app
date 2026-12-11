"""Turn provider sections into a RawRoute with per-vertex distance and time.

Providers report authoritative totals (section length and duration) plus a
polyline. We measure the polyline with haversine, then scale each section so
its vertices add up to the provider's own length and duration. That keeps
checkpoint mileage consistent with the distance shown on the route card.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .geometry import Coord, haversine_m, spread
from .models import LatLng, RawRoute


@dataclass(frozen=True)
class Span:
    """A stretch of a section starting at vertex ``offset`` (HERE spans)."""

    offset: int
    length_m: float | None
    duration_s: float | None


@dataclass(frozen=True)
class Section:
    points: Sequence[Coord]
    length_m: float
    duration_s: float
    spans: Sequence[Span] = ()


def build_route(
    provider: str,
    provider_id: str,
    sections: Sequence[Section],
    labels: Sequence[str] = (),
    notices: Sequence[str] = (),
    via: LatLng | None = None,
) -> RawRoute:
    poly: list[Coord] = []
    cum_d: list[float] = []
    cum_t: list[float] = []
    d0 = t0 = 0.0

    for section in sections:
        pts = list(section.points)
        if not pts:
            continue
        seg_len = [haversine_m(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
        seg_time = _segment_times(section, seg_len)
        seg_len = spread(section.length_m, seg_len) if seg_len else []

        # Consecutive sections usually share a vertex; otherwise start the new
        # section at its first point (a zero-cost hop across any gap).
        if not poly or pts[0] != poly[-1]:
            poly.append(pts[0])
            cum_d.append(d0)
            cum_t.append(t0)

        d, t = d0, t0
        for i in range(1, len(pts)):
            d += seg_len[i - 1]
            t += seg_time[i - 1]
            poly.append(pts[i])
            cum_d.append(d)
            cum_t.append(t)
        d0 = d0 + section.length_m
        t0 = t0 + section.duration_s
        # Snap away float drift so totals equal the provider's sums.
        cum_d[-1], cum_t[-1] = d0, t0

    if len(poly) < 2:
        raise ValueError("route has fewer than 2 vertices")

    return RawRoute(
        provider=provider,
        provider_id=provider_id,
        polyline=tuple(poly),
        cum_dist_m=tuple(cum_d),
        cum_time_s=tuple(cum_t),
        labels=tuple(labels),
        notices=tuple(notices),
        via=via,
    )


def _segment_times(section: Section, seg_len: list[float]) -> list[float]:
    """Seconds for each polyline segment.

    With spans carrying durations, each span's time is spread over its own
    segments by length; otherwise the section's time is spread by length.
    """
    n = len(seg_len)
    if n == 0:
        return []
    spans = [s for s in section.spans if s.duration_s is not None]
    if not spans:
        return spread(section.duration_s, seg_len)

    times = [0.0] * n
    spans = sorted(spans, key=lambda s: s.offset)
    for k, span in enumerate(spans):
        a = max(0, min(span.offset, n))
        b = spans[k + 1].offset if k + 1 < len(spans) else n
        b = max(a, min(b, n))
        if b == a:
            continue
        for j, v in enumerate(spread(span.duration_s, seg_len[a:b])):
            times[a + j] = v
    total = sum(times)
    if total > 0:
        times = [t * section.duration_s / total for t in times]
    else:
        times = spread(section.duration_s, seg_len)
    return times
