from datetime import datetime, timezone

import pytest
import requests

from routing.domain.models import LatLng
from routing.providers import http
from routing.providers.base import NoRouteFound, ProviderError, ProviderNotConfigured, ProviderRateLimited
from routing.providers.here import HereGeocoder, HereRouter
from routing.providers.mock import MockGeocoder, MockRouter, MockWeather
from routing.providers.open_meteo import OpenMeteoWeather, parse_location
from routing.providers.tomtom import TomTomRouter

from .fakes import FakeResponse, FakeSession, here_route, open_meteo_location

DEP = datetime(2026, 12, 10, 16, tzinfo=timezone.utc)
DEN, CHI = LatLng(39.7392, -104.9903), LatLng(41.8781, -87.6298)
PTS = [(39.7392 + i * 0.1, -104.9903 + i * 0.8) for i in range(23)]


@pytest.fixture
def fake(monkeypatch):
    def install(*responses):
        session = FakeSession(*responses)
        monkeypatch.setattr(http, "_session", session)
        return session

    return install


def test_here_router_builds_request_and_parses_routes(settings, fake):
    settings.HERE_API_KEY = "k"
    body = {"routes": [here_route("a", PTS, 1_600_000, 54_000, ["I-80", "I-76"])]}
    session = fake(FakeResponse(200, body))
    routes = HereRouter().routes(DEN, CHI, DEP, 34_927, alternatives=2)

    url, params = session.calls[0]
    assert url.endswith("/v8/routes")
    assert params["transportMode"] == "truck"
    assert params["vehicle[grossWeight]"] == 34_927
    assert params["departureTime"] == "2026-12-10T16:00:00Z"
    assert params["alternatives"] == 2
    assert routes[0].length_m == pytest.approx(1_600_000)
    assert routes[0].duration_s == pytest.approx(54_000)
    assert routes[0].labels == ("I-80", "I-76")
    assert len(routes[0].polyline) == len(PTS)


def test_here_no_route_notice(settings, fake):
    settings.HERE_API_KEY = "k"
    fake(FakeResponse(200, {"routes": [], "notices": [{"title": "Route calculation failed", "code": "noRouteFound"}]}))
    with pytest.raises(NoRouteFound):
        HereRouter().routes(DEN, CHI, DEP, 30_000)


def test_here_without_key():
    with pytest.raises(ProviderNotConfigured):
        HereRouter().routes(DEN, CHI, DEP, 30_000)


def test_here_geocoder_scores(settings, fake):
    settings.HERE_API_KEY = "k"
    fake(FakeResponse(200, {"items": [
        {"title": "Denver, CO, United States", "position": {"lat": 39.74, "lng": -104.99}, "scoring": {"queryScore": 1.0}},
    ]}))
    [c] = HereGeocoder().geocode("Denver")
    assert (c.label, c.score) == ("Denver, CO, United States", 1.0)


def test_tomtom_router_parses_legs(settings, fake):
    settings.TOMTOM_API_KEY = "k"
    leg = {"summary": {"lengthInMeters": 1_000_000, "travelTimeInSeconds": 36_000},
           "points": [{"latitude": a, "longitude": b} for a, b in PTS]}
    session = fake(FakeResponse(200, {"routes": [{"summary": {}, "legs": [leg]}]}))
    [r] = TomTomRouter().routes(DEN, CHI, DEP, 30_000)
    assert session.calls[0][1]["travelMode"] == "truck"
    assert session.calls[0][1]["vehicleWeight"] == 30_000
    assert r.length_m == pytest.approx(1_000_000)


def test_http_retries_on_5xx_then_succeeds(settings, fake):
    settings.HTTP_RETRIES = 2
    session = fake(FakeResponse(503, {}), requests.ConnectionError(), FakeResponse(200, {"ok": True}))
    assert http.get_json("x", "https://example.test", {}) == {"ok": True}
    assert len(session.calls) == 3


def test_http_rate_limited_after_retries(settings, fake):
    settings.HTTP_RETRIES = 1
    fake(FakeResponse(429, {}, {"Retry-After": "0"}), FakeResponse(429, {}, {"Retry-After": "0"}))
    with pytest.raises(ProviderRateLimited):
        http.get_json("x", "https://example.test", {})


def test_http_does_not_retry_4xx(settings, fake):
    settings.HTTP_RETRIES = 3
    session = fake(FakeResponse(401, {"title": "Unauthorized"}))
    with pytest.raises(ProviderError, match="Unauthorized"):
        http.get_json("x", "https://example.test", {"apiKey": "secret"})
    assert len(session.calls) == 1


def test_open_meteo_batches_and_converts_snow(fake, monkeypatch):
    start = int(DEP.timestamp())
    loc = open_meteo_location(start, 5, wind=30, rain=0.1, showers=0.05, snow_cm=2.54)
    session = fake(FakeResponse(200, [loc, loc]))
    series = OpenMeteoWeather().hourly([DEN, CHI], DEP, DEP.replace(hour=20))
    params = session.calls[0][1]
    assert params["latitude"] == "39.7392,41.8781"
    assert params["wind_speed_unit"] == "mph" and params["precipitation_unit"] == "inch"
    s = series[0]
    assert s.start == DEP
    assert s.wind_mph[0] == 30
    assert s.rain_in[0] == pytest.approx(0.15)
    assert s.snow_in[0] == pytest.approx(1.0)  # 2.54 cm -> 1 in


def test_open_meteo_snow_already_in_inches():
    loc = open_meteo_location(int(DEP.timestamp()), 2, snow_cm=1.5, snow_unit="inch")
    assert parse_location(loc).snow_in[0] == 1.5


def test_mock_providers_are_deterministic():
    assert MockGeocoder().geocode("denver")[0].label.startswith("Denver")
    assert MockGeocoder().geocode("39.7, -105.0")[0].lat == 39.7
    routes = MockRouter().routes(DEN, CHI, DEP, 30_000)
    assert len(routes) == 3
    a = MockWeather().hourly([DEN], DEP, DEP)
    b = MockWeather().hourly([DEN], DEP, DEP)
    assert a == b


def test_mock_router_refuses_ocean_crossing():
    with pytest.raises(NoRouteFound):
        MockRouter().routes(DEN, LatLng(21.3, -157.86), DEP, 30_000)
