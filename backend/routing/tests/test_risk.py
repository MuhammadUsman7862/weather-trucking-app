"""Every threshold in the brief, every load rule, and their interactions."""

from datetime import datetime, timezone

import pytest

from routing.domain.models import Level, WeatherSample
from routing.domain.risk import classify
from routing.domain.thresholds import RAIN_IN_HR, SNOW_IN_HR, WIND_MPH, band

T = datetime(2026, 12, 10, tzinfo=timezone.utc)
L, M, H, S, N = Level.LOW, Level.MODERATE, Level.HIGH, Level.SEVERE, Level.NO_TRAVEL
LOADS = [0, 29_999, 30_000, 30_001, 39_999, 40_000, 40_001, 80_000]


def wx(wind=0.0, rain=0.0, snow=0.0, gust=None):
    return WeatherSample(wind, gust, rain, snow, T)


# --- Wind: Low <25 | Moderate 25-34 | High 35-44 | Severe 45-54 | No Travel >=55

WIND_CASES = [
    (0, L), (10, L), (24.9, L), (24.94, L),
    (25, M), (25.0001, M), (30, M), (34.9, M), (34.94, M),
    (35, H), (40, H), (44.9, H),
    (45, S), (50, S), (54.9, S), (54.94, S),
    (55, N), (55.1, N), (75, N), (150, N),
]


@pytest.mark.parametrize("mph,expected", WIND_CASES)
def test_wind_bands_with_empty_truck(mph, expected):
    r = classify(wx(wind=mph), 0)
    assert r.wind == expected
    assert r.level == expected
    assert r.load_rule is None


# --- Rain: Low <0.10 | Moderate 0.10-0.25 | High 0.25-0.50 | Severe 0.50-1.00 | No Travel >1.00

RAIN_CASES = [
    (0, L), (0.05, L), (0.09, L), (0.094, L),
    (0.10, M), (0.15, M), (0.24, M),
    (0.25, H), (0.30, H), (0.49, H),
    (0.50, S), (0.75, S), (0.99, S), (1.00, S), (1.004, S),
    (1.01, N), (2.0, N),
]


@pytest.mark.parametrize("rate,expected", RAIN_CASES)
def test_rain_bands(rate, expected):
    r = classify(wx(rain=rate), 0)
    assert r.rain == expected
    assert r.level == expected


# --- Snow: Low <0.5 | Moderate 0.5-1.0 | High 1.0-2.0 | Severe 2.0-3.0 | No Travel >3.0

SNOW_CASES = [
    (0, L), (0.2, L), (0.49, L),
    (0.5, M), (0.75, M), (0.99, M),
    (1.0, H), (1.5, H), (1.99, H),
    (2.0, S), (2.5, S), (2.99, S), (3.0, S),
    (3.01, N), (5.0, N),
]


@pytest.mark.parametrize("rate,expected", SNOW_CASES)
def test_snow_bands(rate, expected):
    r = classify(wx(snow=rate), 0)
    assert r.snow == expected
    assert r.level == expected


@pytest.mark.parametrize(
    "table,cases",
    [(WIND_MPH, WIND_CASES), (RAIN_IN_HR, RAIN_CASES), (SNOW_IN_HR, SNOW_CASES)],
)
def test_band_function_matches_tables(table, cases):
    for value, expected in cases:
        assert band(round(value, 2), table) == expected


# --- Load rules ------------------------------------------------------------


def expected_with_load(wind_level: Level, load: int) -> Level:
    """The brief's load rules, written independently of the implementation."""
    if wind_level == N:
        return N  # >= 55 mph: No Travel for any load
    if wind_level == S and load > 30_000:
        return N  # 45-54 mph + > 30,000 lb
    if wind_level == H and load > 40_000:
        return S  # 35-44 mph + > 40,000 lb
    return wind_level


@pytest.mark.parametrize("load", LOADS)
@pytest.mark.parametrize("mph,wind_level", WIND_CASES)
def test_every_wind_band_against_every_load(mph, wind_level, load):
    assert classify(wx(wind=mph), load).level == expected_with_load(wind_level, load)


@pytest.mark.parametrize(
    "mph,load,rule",
    [
        (45, 30_001, "45-54mph_gt_30000lb"),
        (54.9, 80_000, "45-54mph_gt_30000lb"),
        (45, 30_000, None),
        (35, 40_001, "35-44mph_gt_40000lb"),
        (44.9, 80_000, "35-44mph_gt_40000lb"),
        (35, 40_000, None),
        (55, 80_000, None),  # the wind band alone already says No Travel
        (34.9, 80_000, None),
    ],
)
def test_load_rule_is_reported(mph, load, rule):
    r = classify(wx(wind=mph), load)
    assert r.load_rule == rule
    if rule:
        assert any("Load" in reason for reason in r.reasons)


def test_load_rules_use_sustained_wind_not_gusts():
    r = classify(wx(wind=20, gust=50), 80_000)
    assert r.level == L and r.load_rule is None


def test_load_rules_ignore_rain_and_snow():
    assert classify(wx(rain=0.6), 80_000).level == S
    assert classify(wx(snow=2.5), 80_000).level == S


# --- Combined conditions ---------------------------------------------------


@pytest.mark.parametrize(
    "wind,rain,snow,load,expected",
    [
        (26, 0.30, 0.6, 0, H),  # worst of Moderate, High, Moderate
        (26, 0.10, 0.5, 0, M),  # several Moderates do not escalate
        (10, 1.5, 0, 0, N),  # rain alone can be No Travel
        (10, 0, 3.5, 0, N),  # snow alone can be No Travel
        (40, 0, 2.5, 42_000, S),  # load rule and snow both Severe
        (40, 1.5, 0, 42_000, N),  # load rule never lowers a worse band
        (46, 0.3, 0, 31_000, N),  # load rule raises above rain's High
        (46, 0.3, 0, 30_000, S),  # load at exactly 30,000 lb does not
        (36, 0.6, 0, 40_000, S),  # rain Severe, load rule not triggered
    ],
)
def test_combined_conditions(wind, rain, snow, load, expected):
    assert classify(wx(wind, rain, snow), load).level == expected


def test_component_levels_are_reported_separately():
    r = classify(wx(wind=26, rain=0.3, snow=0.6), 0)
    assert (r.wind, r.rain, r.snow, r.level) == (M, H, M, H)


# --- Rounding and properties -----------------------------------------------


def test_float_noise_is_rounded_away():
    assert classify(wx(wind=34.999999), 0).level == H  # 35.0 mph
    assert classify(wx(wind=24.96), 0).level == M  # 25.0 mph
    assert classify(wx(rain=0.0999999), 0).level == M  # 0.10 in/hr
    assert classify(wx(snow=3.004), 0).level == S  # 3.00 in/hr stays Severe


@pytest.mark.parametrize("load", LOADS)
def test_level_never_drops_as_wind_rises(load):
    levels = [classify(wx(wind=tenths / 10), load).level for tenths in range(0, 800)]
    assert levels == sorted(levels)


@pytest.mark.parametrize("mph", [0, 25, 35, 40, 45, 50, 55])
def test_level_never_drops_as_load_rises(mph):
    levels = [classify(wx(wind=mph), load).level for load in range(0, 80_001, 500)]
    assert levels == sorted(levels)


@pytest.mark.parametrize("field,step,top", [("rain", 0.01, 2.0), ("snow", 0.01, 4.0)])
def test_level_never_drops_as_precipitation_rises(field, step, top):
    values = [round(i * step, 2) for i in range(int(top / step) + 1)]
    levels = [classify(wx(**{field: v}), 0).level for v in values]
    assert levels == sorted(levels)


def test_reasons():
    assert classify(wx(), 0).reasons == ("Below every hazard threshold",)
    r = classify(wx(wind=40, rain=0.3), 42_000)
    assert "Wind 40 mph is high" in r.reasons
    assert "Rain 0.3 in/hr is high" in r.reasons
    assert any("at least Severe" in x for x in r.reasons)


def test_gusts_warn_but_do_not_classify():
    r = classify(wx(wind=20, gust=60), 0)
    assert r.level == L
    assert any("Gusts" in reason for reason in r.reasons)
    assert not any("Gusts" in reason for reason in classify(wx(wind=20, gust=54), 0).reasons)
