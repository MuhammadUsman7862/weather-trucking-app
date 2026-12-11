"""Mile-weighted risk aggregation across checkpoint segments."""

from datetime import timedelta

import pytest

from routing.domain.aggregation import summarize
from routing.domain.models import METERS_PER_MILE, Level, ScoredCheckpoint, WeatherSample
from routing.domain.risk import classify
from routing.domain.route_builder import Section, build_route
from routing.domain.sampling import sample_checkpoints

from .helpers import T, checkpoints

L, M, H, S, N = Level.LOW, Level.MODERATE, Level.HIGH, Level.SEVERE, Level.NO_TRAVEL


def test_miles_per_level_use_segment_miles_not_counts():
    # The design doc's 60-mile route sampled every 25 mi: 12.5, 25, 17.5, 5.
    s = summarize(checkpoints([L, H, S, N], [12.5, 25, 17.5, 5]))
    assert s.miles_by_level == {L: 12.5, M: 0.0, H: 25.0, S: 17.5, N: 5.0}
    assert (s.high_miles, s.severe_miles, s.no_travel_miles) == (25.0, 17.5, 5.0)
    assert s.total_miles == 60.0


def test_average_risk_is_distance_weighted():
    s = summarize(checkpoints([L, H, S, N], [12.5, 25, 17.5, 5]))
    expected = (0 * 12.5 + 2 * 25 + 3 * 17.5 + 4 * 5) / 60
    assert s.avg_risk == pytest.approx(expected)
    # A plain count average would be (0+2+3+4)/4 = 2.25; weighting changes it.
    assert s.avg_risk != pytest.approx(2.25)


@pytest.mark.parametrize(
    "level,score", [(L, 0), (M, 1), (H, 2), (S, 3), (N, 4)]
)
def test_score_scale(level, score):
    assert summarize(checkpoints([level, level])).avg_risk == score


def test_short_end_segments_do_not_skew_the_average():
    # Origin and destination halves are short; a Severe 1-mile stub should
    # move the average far less than a Severe full segment would.
    stub = summarize(checkpoints([S, L, L, L], [1, 25, 25, 24]))
    full = summarize(checkpoints([L, L, S, L], [1, 25, 25, 24]))
    assert stub.avg_risk == pytest.approx(3 / 75)
    assert full.avg_risk == pytest.approx(75 / 75)


def test_unknown_miles_count_toward_no_level_and_skip_the_average():
    s = summarize(checkpoints([H, None, L, None], [25, 25, 25, 25]))
    assert s.unknown_miles == 50.0
    assert s.high_miles == 25.0
    assert s.avg_risk == pytest.approx(1.0)  # (2*25 + 0*25) / 50 known miles
    assert s.weather_coverage == 0.5
    assert s.total_miles == 100.0


def test_all_unknown():
    s = summarize(checkpoints([None, None]))
    assert s.avg_risk is None and s.worst_level is None
    assert s.weather_coverage == 0.0 and not s.has_no_travel


def test_empty_route():
    s = summarize([])
    assert s.avg_risk is None and s.total_miles == 0 and s.weather_coverage == 0.0


def test_no_travel_flags_and_indices():
    s = summarize(checkpoints([L, N, H, N]))
    assert s.has_no_travel
    assert s.no_travel_checkpoints == (1, 3)
    assert s.worst_level == N
    clean = summarize(checkpoints([L, S, H]))
    assert not clean.has_no_travel and clean.no_travel_checkpoints == ()
    assert clean.worst_level == S


def test_end_to_end_route_miles_add_up_to_route_length():
    """Sample a real route, classify varied weather, aggregate."""
    pts = [(0.0, i * 0.05) for i in range(61)]
    route = build_route("test", "t", [Section(pts, 207.3 * METERS_PER_MILE, 4 * 3600)])
    cps = sample_checkpoints(route, 10, T)
    winds = [10, 30, 40, 50, 60]
    scored = [
        ScoredCheckpoint(cp, w := WeatherSample(winds[i % 5], None, 0, 0, T + timedelta(hours=1)), classify(w, 42_000))
        for i, cp in enumerate(cps)
    ]
    s = summarize(scored)
    assert s.total_miles == pytest.approx(207.3)
    assert sum(s.miles_by_level.values()) == pytest.approx(207.3)
    # 40 mph with 42,000 lb is Severe; 50 mph with 42,000 lb is No Travel.
    assert s.miles_by_level[H] == 0
    assert s.has_no_travel
