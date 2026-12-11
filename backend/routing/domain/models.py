"""Immutable domain types. No Django or HTTP imports here.

Internal units: distances in meters, durations in seconds, times as aware
UTC datetimes. Conversion to miles and local time happens at the API edge.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum

METERS_PER_MILE = 1609.344
KG_PER_LB = 0.45359237


class Level(IntEnum):
    """Risk levels, ordered so that ``max()`` gives the worst one."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def api_name(self) -> str:
        return self.name.lower()


@dataclass(frozen=True)
class LatLng:
    lat: float
    lng: float


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lng: float

    @property
    def point(self) -> LatLng:
        return LatLng(self.lat, self.lng)


@dataclass(frozen=True)
class GeocodeCandidate:
    label: str
    lat: float
    lng: float
    score: float  # 0..1, provider confidence


@dataclass(frozen=True)
class RawRoute:
    """A provider route, normalised so every vertex has distance and time.

    ``cum_dist_m[i]`` and ``cum_time_s[i]`` are measured from the origin to
    ``polyline[i]``; the last entries equal ``length_m`` and ``duration_s``.
    """

    provider: str
    provider_id: str
    polyline: tuple[tuple[float, float], ...]
    cum_dist_m: tuple[float, ...]
    cum_time_s: tuple[float, ...]
    labels: tuple[str, ...] = ()
    notices: tuple[str, ...] = ()
    via: LatLng | None = None

    @property
    def length_m(self) -> float:
        return self.cum_dist_m[-1]

    @property
    def duration_s(self) -> float:
        return self.cum_time_s[-1]


@dataclass(frozen=True)
class Checkpoint:
    index: int
    kind: str  # "origin" | "interval" | "destination"
    distance_m: float
    lat: float
    lng: float
    eta: datetime  # aware, UTC
    segment_m: float  # route length this checkpoint represents


@dataclass(frozen=True)
class WeatherSample:
    wind_mph: float
    gust_mph: float | None
    rain_in_hr: float
    snow_in_hr: float
    valid_time: datetime  # forecast hour used for precipitation


@dataclass(frozen=True)
class RiskResult:
    level: Level
    wind: Level
    rain: Level
    snow: Level
    load_rule: str | None
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ScoredCheckpoint:
    checkpoint: Checkpoint
    weather: WeatherSample | None
    risk: RiskResult | None  # None when weather is unknown


@dataclass(frozen=True)
class RouteSummary:
    """Mile-weighted risk totals for one route (see domain/aggregation.py)."""

    miles_by_level: dict[Level, float]
    unknown_miles: float
    avg_risk: float | None  # distance-weighted score, known miles only
    weather_coverage: float  # share of route miles with a forecast
    worst_level: Level | None
    no_travel_checkpoints: tuple[int, ...] = ()  # checkpoint indices

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level[Level.SEVERE]

    @property
    def high_miles(self) -> float:
        return self.miles_by_level[Level.HIGH]

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level[Level.NO_TRAVEL]

    @property
    def has_no_travel(self) -> bool:
        return bool(self.no_travel_checkpoints)

    @property
    def total_miles(self) -> float:
        return sum(self.miles_by_level.values()) + self.unknown_miles


@dataclass
class ScoredRoute:
    route: RawRoute
    checkpoints: list[ScoredCheckpoint]
    summary: RouteSummary
    route_id: str = ""
    label: str = ""
    rank: int = 0
    decided_by: str = ""
    warnings: list[str] = field(default_factory=list)
