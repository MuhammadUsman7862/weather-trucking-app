"""Pick the forecast values that match a checkpoint's ETA.

Open-Meteo semantics: rain, showers and snowfall are sums over the hour that
ENDS at the timestamp; wind speed is the instantaneous value at the hour.

* Precipitation: the hour slot ending at or after the ETA (ceil). At 14:58
  that is the 15:00 value, which covers 14:00-15:00.
* Wind and gusts: linear interpolation between floor(ETA) and ceil(ETA).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .models import WeatherSample

HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class HourlySeries:
    """Forecast for one location. Arrays are aligned with ``start + i hours``.

    Precipitation values are already in inches per hour; wind in mph.
    ``None`` marks a missing value from the provider.
    """

    start: datetime  # aware UTC, on the hour
    wind_mph: tuple[float | None, ...]
    gust_mph: tuple[float | None, ...]
    rain_in: tuple[float | None, ...]  # rain + showers
    snow_in: tuple[float | None, ...]

    @property
    def hours(self) -> int:
        return len(self.wind_mph)

    @property
    def end(self) -> datetime:
        return self.start + (self.hours - 1) * HOUR


def floor_hour(t: datetime) -> datetime:
    return t.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def ceil_hour(t: datetime) -> datetime:
    f = floor_hour(t)
    return f if f == t.astimezone(timezone.utc) else f + HOUR


def sample_at(series: HourlySeries, eta: datetime) -> WeatherSample | None:
    """Weather at ``eta``, or None when the ETA is outside the forecast."""
    lo, hi = floor_hour(eta), ceil_hour(eta)
    i_lo = _index(series, lo)
    i_hi = _index(series, hi)
    if i_lo is None or i_hi is None:
        return None

    w_lo, w_hi = series.wind_mph[i_lo], series.wind_mph[i_hi]
    rain, snow = series.rain_in[i_hi], series.snow_in[i_hi]
    if w_lo is None or w_hi is None or rain is None or snow is None:
        return None

    f = 0.0 if hi == lo else (eta - lo) / HOUR
    wind = w_lo + (w_hi - w_lo) * f
    g_lo, g_hi = series.gust_mph[i_lo], series.gust_mph[i_hi]
    gust = None if g_lo is None or g_hi is None else g_lo + (g_hi - g_lo) * f
    return WeatherSample(
        wind_mph=max(0.0, wind),
        gust_mph=gust,
        rain_in_hr=max(0.0, rain),
        snow_in_hr=max(0.0, snow),
        valid_time=hi,
    )


def _index(series: HourlySeries, t: datetime) -> int | None:
    i = round((t - series.start) / HOUR)
    if 0 <= i < series.hours:
        return i
    return None
