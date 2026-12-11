"""Build provider chains from settings.

A chain is tried in order. A provider without a key is skipped; a provider
that errors or is rate-limited hands over to the next one. The mock provider
is appended last only when ALLOW_MOCK_FALLBACK is on (or chosen explicitly).
"""

from __future__ import annotations

from django.conf import settings

from .here import HereGeocoder, HereRouter
from .mock import MockGeocoder, MockRouter, MockWeather
from .open_meteo import OpenMeteoWeather
from .tomtom import TomTomGeocoder, TomTomRouter


def _live_names(choice: str) -> list[str]:
    if choice == "mock":
        return []
    if choice == "here":
        return ["here", "tomtom"] if settings.TOMTOM_API_KEY else ["here"]
    if choice == "tomtom":
        return ["tomtom"]
    names = []  # auto
    if settings.HERE_API_KEY:
        names.append("here")
    if settings.TOMTOM_API_KEY:
        names.append("tomtom")
    return names


def router_chain() -> list:
    makers = {"here": HereRouter, "tomtom": TomTomRouter}
    chain = [makers[n]() for n in _live_names(settings.ROUTING_PROVIDER)]
    if settings.ROUTING_PROVIDER == "mock" or settings.ALLOW_MOCK_FALLBACK:
        chain.append(MockRouter())
    return chain


def geocoder_chain() -> list:
    makers = {"here": HereGeocoder, "tomtom": TomTomGeocoder}
    chain = [makers[n]() for n in _live_names(settings.GEOCODING_PROVIDER)]
    if settings.GEOCODING_PROVIDER == "mock" or settings.ALLOW_MOCK_FALLBACK:
        chain.append(MockGeocoder())
    return chain


def weather_chain() -> list:
    scenario = getattr(settings, "MOCK_WEATHER_SCENARIO", "storm")
    if settings.WEATHER_PROVIDER == "mock":
        return [MockWeather(scenario)]
    chain: list = [OpenMeteoWeather()]
    if settings.ALLOW_MOCK_FALLBACK:
        chain.append(MockWeather(scenario))
    return chain


def describe() -> dict:
    """What the API will use, for the health endpoint (no secrets)."""
    return {
        "routing": [p.name for p in router_chain()],
        "geocoding": [p.name for p in geocoder_chain()],
        "weather": [p.name for p in weather_chain()],
        "mock_fallback": settings.ALLOW_MOCK_FALLBACK,
        "keys": {
            "here": bool(settings.HERE_API_KEY),
            "tomtom": bool(settings.TOMTOM_API_KEY),
        },
    }

