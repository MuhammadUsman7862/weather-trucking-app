from datetime import datetime, timedelta, timezone

from routing.domain.weather_match import HourlySeries, sample_at

START = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
SERIES = HourlySeries(
    start=START,
    wind_mph=(10.0, 20.0, 30.0, 40.0),
    gust_mph=(15.0, 25.0, 35.0, 45.0),
    rain_in=(0.0, 0.1, 0.2, 0.3),
    snow_in=(0.0, 0.0, 0.5, 1.0),
)


def test_wind_interpolates_and_precip_uses_hour_ending_after_eta():
    s = sample_at(SERIES, START + timedelta(hours=1, minutes=30))
    assert s.wind_mph == 25.0
    assert s.gust_mph == 30.0
    assert s.rain_in_hr == 0.2  # 14:00 value covers 13:00-14:00
    assert s.snow_in_hr == 0.5
    assert s.valid_time == START + timedelta(hours=2)


def test_exact_hour():
    s = sample_at(SERIES, START + timedelta(hours=2))
    assert s.wind_mph == 30.0 and s.rain_in_hr == 0.2


def test_outside_forecast_window_is_unknown():
    assert sample_at(SERIES, START + timedelta(hours=3, minutes=1)) is None
    assert sample_at(SERIES, START - timedelta(minutes=1)) is None


def test_missing_value_is_unknown():
    gappy = HourlySeries(START, (10.0, None), (None, None), (0.0, 0.0), (0.0, 0.0))
    assert sample_at(gappy, START + timedelta(minutes=30)) is None
    assert sample_at(gappy, START).gust_mph is None
