"""Deterministic offline providers for local development and tests.

They need no API key and no network. Responses that use them say so in
``data_sources`` and ``warnings``, so simulated data is never mistaken for a
real forecast or a real truck route.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from ..domain.geometry import haversine_m, initial_bearing, lerp_coord, offset_point
from ..domain.models import METERS_PER_MILE, GeocodeCandidate, LatLng, RawRoute
from ..domain.route_builder import Section, build_route
from ..domain.weather_match import HourlySeries, ceil_hour, floor_hour
from .base import NoRouteFound

# A small gazetteer so free-text queries work offline.
CITIES: dict[str, tuple[str, float, float]] = {
    "new york": ("New York, NY, United States", 40.7128, -74.0060),
    "los angeles": ("Los Angeles, CA, United States", 34.0522, -118.2437),
    "chicago": ("Chicago, IL, United States", 41.8781, -87.6298),
    "houston": ("Houston, TX, United States", 29.7604, -95.3698),
    "phoenix": ("Phoenix, AZ, United States", 33.4484, -112.0740),
    "philadelphia": ("Philadelphia, PA, United States", 39.9526, -75.1652),
    "san antonio": ("San Antonio, TX, United States", 29.4241, -98.4936),
    "dallas": ("Dallas, TX, United States", 32.7767, -96.7970),
    "denver": ("Denver, CO, United States", 39.7392, -104.9903),
    "seattle": ("Seattle, WA, United States", 47.6062, -122.3321),
    "atlanta": ("Atlanta, GA, United States", 33.7490, -84.3880),
    "miami": ("Miami, FL, United States", 25.7617, -80.1918),
    "kansas city": ("Kansas City, MO, United States", 39.0997, -94.5786),
    "salt lake city": ("Salt Lake City, UT, United States", 40.7608, -111.8910),
    "omaha": ("Omaha, NE, United States", 41.2565, -95.9345),
    "st. louis": ("St. Louis, MO, United States", 38.6270, -90.1994),
    "minneapolis": ("Minneapolis, MN, United States", 44.9778, -93.2650),
    "nashville": ("Nashville, TN, United States", 36.1627, -86.7816),
    "memphis": ("Memphis, TN, United States", 35.1495, -90.0490),
    "oklahoma city": ("Oklahoma City, OK, United States", 35.4676, -97.5164),
    "albuquerque": ("Albuquerque, NM, United States", 35.0844, -106.6504),
    "las vegas": ("Las Vegas, NV, United States", 36.1699, -115.1398),
    "boston": ("Boston, MA, United States", 42.3601, -71.0589),
    "detroit": ("Detroit, MI, United States", 42.3314, -83.0458),
    "indianapolis": ("Indianapolis, IN, United States", 39.7684, -86.1581),
    "columbus": ("Columbus, OH, United States", 39.9612, -82.9988),
    "charlotte": ("Charlotte, NC, United States", 35.2271, -80.8431),
    "jacksonville": ("Jacksonville, FL, United States", 30.3322, -81.6557),
    "portland": ("Portland, OR, United States", 45.5152, -122.6784),
    "san francisco": ("San Francisco, CA, United States", 37.7749, -122.4194),
    "el paso": ("El Paso, TX, United States", 31.7619, -106.4850),
    "cheyenne": ("Cheyenne, WY, United States", 41.1400, -104.8202),
    "laredo": ("Laredo, TX, United States", 27.5306, -99.4803),
    "toronto": ("Toronto, ON, Canada", 43.6532, -79.3832),
    "honolulu": ("Honolulu, HI, United States", 21.3069, -157.8583),
}
_LATLNG = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


class MockGeocoder:
    name = "mock"

    def geocode(self, query: str, limit: int = 5) -> list[GeocodeCandidate]:
        m = _LATLNG.match(query)
        if m:
            lat, lng = float(m.group(1)), float(m.group(2))
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                return [GeocodeCandidate(f"{lat:.5f}, {lng:.5f}", lat, lng, 1.0)]
            return []
        q = _normalize(query)
        exact = [c for key, c in CITIES.items() if q == key or q == _normalize(c[0])]
        if exact:
            return [GeocodeCandidate(*exact[0], 1.0)]
        prefix = [c for key, c in CITIES.items() if key.startswith(q) or q.startswith(key)]
        score = 0.9 if len(prefix) == 1 else 0.6
        return [GeocodeCandidate(*c, score) for c in prefix[:limit]]

    def suggest(self, query: str, near: LatLng | None, limit: int = 5) -> list[GeocodeCandidate]:
        q = _normalize(query)
        hits = [c for key, c in CITIES.items() if key.startswith(q) or q in _normalize(c[0])]
        return [GeocodeCandidate(*c, 1.0) for c in hits[:limit]]


def _normalize(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r",?\s*(usa|us|united states)$", "", s)
    return re.sub(r"\s+", " ", s)


class MockRouter:
    """Three bowed great-circle paths with realistic truck speeds."""

    name = "mock"
    MAX_TRIP_MI = 3_000
    VERTEX_SPACING_M = 2_000
    DETOUR = 1.22  # road distance / straight distance

    def routes(
        self,
        origin: LatLng,
        destination: LatLng,
        departure: datetime,
        gross_weight_kg: int,
        alternatives: int = 2,
        via: Sequence[LatLng] = (),
    ) -> list[RawRoute]:
        a, b = (origin.lat, origin.lng), (destination.lat, destination.lng)
        straight = haversine_m(a, b)
        if straight > self.MAX_TRIP_MI * METERS_PER_MILE or _crosses_ocean(a, b):
            raise NoRouteFound("mock", "No drivable truck route between these points")

        if via:
            v = (via[0].lat, via[0].lng)
            pts = _bowed(a, v, 0.0) + _bowed(v, b, 0.0)[1:]
            return [self._route(pts, "mock-via", ["Simulated via route"], speed_mph=54, via=via[0])]

        variants = [
            (0.0, 55.0, "mock-0", "Simulated interstate"),
            (0.12, 52.0, "mock-1", "Simulated northern alternative"),
            (-0.12, 50.0, "mock-2", "Simulated southern alternative"),
        ]
        out = []
        for bow, speed, rid, label in variants[: alternatives + 1]:
            out.append(self._route(_bowed(a, b, bow), rid, [label], speed_mph=speed))
        return out

    def _route(self, pts, rid, labels, speed_mph, via=None) -> RawRoute:
        straight_len = sum(haversine_m(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        length = straight_len * self.DETOUR
        duration = length / (speed_mph * METERS_PER_MILE / 3600)
        return build_route("mock", rid, [Section(pts, length, duration)], labels, via=via)


def _bowed(a, b, bow: float) -> list[tuple[float, float]]:
    """Points from a to b, pushed sideways by ``bow`` x distance at the middle."""
    dist = haversine_m(a, b)
    n = max(2, int(dist // MockRouter.VERTEX_SPACING_M))
    bearing = initial_bearing(a, b)
    out = []
    for i in range(n + 1):
        f = i / n
        p = lerp_coord(a, b, f)
        if bow:
            shift = bow * dist * math.sin(math.pi * f)
            p = offset_point(p, bearing - 90, shift) if shift else p
        out.append(p)
    return out


def _crosses_ocean(a, b) -> bool:
    """Crude: Hawaii and other mid-Pacific points are unreachable by road."""
    def pacific(p):
        return p[1] < -140 or p[1] > 150
    return pacific(a) != pacific(b) or (pacific(a) and pacific(b) and haversine_m(a, b) > 200_000)


class MockWeather:
    """A smooth storm that drifts east across the central US.

    ``scenario="calm"`` returns light breezes everywhere (all Low).
    """

    name = "mock"

    def __init__(self, scenario: str = "storm"):
        self.scenario = scenario

    def hourly(self, points: Sequence[LatLng], start: datetime, end: datetime) -> list[HourlySeries | None]:
        s, e = floor_hour(start), ceil_hour(end)
        hours = int((e - s) / timedelta(hours=1)) + 1
        return [self._series(p, s, hours) for p in points]

    def _series(self, p: LatLng, start: datetime, hours: int) -> HourlySeries:
        wind, gust, rain, snow = [], [], [], []
        for h in range(hours):
            t = start + timedelta(hours=h)
            storm = 0.0 if self.scenario == "calm" else _storm(p, t)
            w = 8 + 6 * _wobble(p, t) + 50 * storm
            wind.append(round(w, 1))
            gust.append(round(w * 1.4, 1))
            cold = p.lat > 40.5
            rain.append(0.0 if cold else round(1.1 * storm**1.5, 2))
            snow.append(round(3.2 * storm**1.5, 2) if cold else 0.0)
        return HourlySeries(start, tuple(wind), tuple(gust), tuple(rain), tuple(snow))


def _storm(p: LatLng, t: datetime) -> float:
    hours = (t - datetime(2026, 1, 1, tzinfo=timezone.utc)) / timedelta(hours=1)
    cycle = hours % 96  # a new storm every 4 days
    c_lat = 39.0 + 3.0 * math.sin(hours / 30)
    c_lng = -108.0 + 0.45 * cycle  # moves east ~22 mph
    d2 = (p.lat - c_lat) ** 2 + ((p.lng - c_lng) * math.cos(math.radians(p.lat))) ** 2
    return math.exp(-d2 / (2 * 2.2**2))


def _wobble(p: LatLng, t: datetime) -> float:
    return 0.5 + 0.5 * math.sin(p.lat * 1.7 + p.lng * 1.3 + t.hour / 3)
