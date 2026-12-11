"""Open-Meteo hourly forecast, many coordinates per request."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from django.conf import settings

from ..domain.models import LatLng
from ..domain.weather_match import HourlySeries, ceil_hour, floor_hour
from .base import ProviderError
from .http import get_json

BATCH_SIZE = 100
MAX_CONCURRENCY = 4
FORECAST_DAYS = 16
CM_PER_INCH = 2.54
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"


class OpenMeteoWeather:
    name = "open_meteo"

    def hourly(
        self, points: Sequence[LatLng], start: datetime, end: datetime
    ) -> list[HourlySeries | None]:
        start_h = floor_hour(start)
        end_h = ceil_hour(end)
        horizon = floor_hour(datetime.now(timezone.utc)) + timedelta(days=FORECAST_DAYS) - timedelta(hours=1)
        end_h = min(end_h, horizon)
        if start_h > end_h:
            return [None] * len(points)

        batches = [points[i : i + BATCH_SIZE] for i in range(0, len(points), BATCH_SIZE)]
        if len(batches) == 1:
            return self._batch(batches[0], start_h, end_h)
        # Batches are independent: fetch them concurrently (map keeps order and
        # re-raises the first ProviderError).
        with ThreadPoolExecutor(max_workers=min(MAX_CONCURRENCY, len(batches))) as pool:
            results = pool.map(lambda b: self._batch(b, start_h, end_h), batches)
            return [series for batch in results for series in batch]

    def _batch(
        self, points: Sequence[LatLng], start: datetime, end: datetime
    ) -> list[HourlySeries | None]:
        params = {
            "latitude": ",".join(f"{p.lat:.4f}" for p in points),
            "longitude": ",".join(f"{p.lng:.4f}" for p in points),
            "hourly": HOURLY_VARS,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "timeformat": "unixtime",
            "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
        }
        if settings.OPEN_METEO_API_KEY:
            params["apikey"] = settings.OPEN_METEO_API_KEY
        data = get_json("open_meteo", settings.OPEN_METEO_URL, params)
        items = data if isinstance(data, list) else [data]
        if len(items) != len(points):
            raise ProviderError("open_meteo", f"expected {len(points)} locations, got {len(items)}")
        return [parse_location(item) for item in items]


def parse_location(item: dict) -> HourlySeries | None:
    hourly = item.get("hourly") or {}
    times = hourly.get("time") or []
    if not times:
        return None
    units = item.get("hourly_units") or {}
    snow_factor = 1 / CM_PER_INCH if units.get("snowfall", "cm") == "cm" else 1.0
    rain_factor = 1 / 25.4 if units.get("rain") == "mm" else 1.0

    def col(name: str) -> list[float | None]:
        values = hourly.get(name) or [None] * len(times)
        return list(values) + [None] * (len(times) - len(values))

    rain = [
        None if r is None and s is None else ((r or 0.0) + (s or 0.0)) * rain_factor
        for r, s in zip(col("rain"), col("showers"), strict=False)
    ]
    snow = [None if v is None else v * snow_factor for v in col("snowfall")]
    first = times[0]
    start = (
        datetime.fromtimestamp(first, tz=timezone.utc)
        if isinstance(first, (int, float))
        else datetime.fromisoformat(first).replace(tzinfo=timezone.utc)
    )
    return HourlySeries(
        start=start,
        wind_mph=tuple(col("wind_speed_10m")),
        gust_mph=tuple(col("wind_gusts_10m")),
        rain_in=tuple(rain),
        snow_in=tuple(snow),
    )
