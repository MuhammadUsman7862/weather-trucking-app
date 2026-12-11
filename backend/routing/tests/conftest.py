from datetime import datetime, timezone

import pytest
from django.core.cache import cache

FROZEN_NOW = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def offline(settings, monkeypatch):
    """Every test runs offline with mock providers and a frozen clock."""
    settings.ALLOWED_HOSTS = ["testserver"]
    settings.HERE_API_KEY = ""
    settings.TOMTOM_API_KEY = ""
    settings.ROUTING_PROVIDER = "auto"
    settings.GEOCODING_PROVIDER = "auto"
    settings.WEATHER_PROVIDER = "mock"
    settings.MOCK_WEATHER_SCENARIO = "calm"
    settings.ALLOW_MOCK_FALLBACK = True
    settings.HTTP_RETRIES = 0
    settings.HTTP_BACKOFF_S = 0
    monkeypatch.setattr(
        "rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES",
        {"plan": "1000/hour", "places": "1000/hour", "heatmap": "1000/hour"},
    )
    monkeypatch.setattr("routing.services.clock.now", lambda: FROZEN_NOW)

    def no_network(*args, **kwargs):
        raise AssertionError("tests must not touch the network")

    monkeypatch.setattr("routing.providers.http._session.get", no_network)
    cache.clear()
    yield
    cache.clear()
