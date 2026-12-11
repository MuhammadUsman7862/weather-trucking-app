"""Provider interfaces and the errors they raise."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from ..domain.models import GeocodeCandidate, LatLng, RawRoute
from ..domain.weather_match import HourlySeries


class ProviderError(Exception):
    """A provider failed (network, 5xx, bad payload). Safe to fall back."""

    def __init__(self, provider: str, message: str, *, status: int | None = None):
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.status = status


class ProviderNotConfigured(ProviderError):
    """The provider has no API key."""


class ProviderRateLimited(ProviderError):
    """The provider answered 429 after our retries."""


class NoRouteFound(Exception):
    """The router answered, but there is no legal truck route."""

    def __init__(self, provider: str, message: str = "No truck route found"):
        super().__init__(message)
        self.provider = provider


class Geocoder(Protocol):
    name: str

    def geocode(self, query: str, limit: int = 5) -> list[GeocodeCandidate]: ...

    def suggest(self, query: str, near: LatLng | None, limit: int = 5) -> list[GeocodeCandidate]: ...


class Router(Protocol):
    name: str

    def routes(
        self,
        origin: LatLng,
        destination: LatLng,
        departure: datetime,
        gross_weight_kg: int,
        alternatives: int = 2,
        via: Sequence[LatLng] = (),
    ) -> list[RawRoute]: ...


class WeatherSource(Protocol):
    name: str

    def hourly(
        self, points: Sequence[LatLng], start: datetime, end: datetime
    ) -> list[HourlySeries | None]:
        """One series per point (None if the provider had nothing for it)."""
        ...
