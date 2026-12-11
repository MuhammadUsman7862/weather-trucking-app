"""Edge cases and security hygiene for the HTTP API."""

import json

import pytest
from rest_framework.test import APIClient

PLAN = "/api/v1/trips/plan"
SUGGEST = "/api/v1/places/suggest"


@pytest.fixture
def client():
    return APIClient()


def body(**over):
    data = {
        "origin": {"query": "Denver"},
        "destination": {"query": "Chicago"},
        "departure_local": "2026-12-10T10:00",
        "load_weight_lb": 42_000,
        "interval_mi": 25,
    }
    data.update(over)
    return data


def code(resp):
    return resp.json()["error"]["code"]


# --- rate limiting cannot be dodged with a forged header ------------------


def test_forged_x_forwarded_for_does_not_reset_the_rate_limit(client, monkeypatch):
    from rest_framework.throttling import ScopedRateThrottle

    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"places": "2/hour"})
    for i in range(2):
        assert client.get(SUGGEST, {"q": "den"}, HTTP_X_FORWARDED_FOR=f"10.0.0.{i}").status_code == 200
    resp = client.get(SUGGEST, {"q": "den"}, HTTP_X_FORWARDED_FOR="10.0.0.99")
    assert resp.status_code == 429
    assert code(resp) == "rate_limited"


def test_trusted_proxy_count_uses_the_proxy_supplied_address(client, monkeypatch, settings):
    from rest_framework.settings import api_settings
    from rest_framework.throttling import ScopedRateThrottle

    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"places": "1/hour"})
    monkeypatch.setattr(api_settings, "NUM_PROXIES", 1)
    assert client.get(SUGGEST, {"q": "den"}, HTTP_X_FORWARDED_FOR="203.0.113.1").status_code == 200
    # A different real client behind the same proxy has its own budget.
    assert client.get(SUGGEST, {"q": "den"}, HTTP_X_FORWARDED_FOR="203.0.113.2").status_code == 200
    assert client.get(SUGGEST, {"q": "den"}, HTTP_X_FORWARDED_FOR="203.0.113.2").status_code == 429


# --- request bodies ---------------------------------------------------------


def test_oversized_body_is_refused_with_the_error_envelope(client):
    huge = json.dumps(body(origin={"query": "x" * 100_000}))
    resp = client.post(PLAN, huge, content_type="application/json")
    assert resp.status_code in (400, 413)
    assert code(resp) in ("payload_too_large", "validation_error")


@pytest.mark.parametrize("raw", ['{"origin": NaN}', "[1, 2, 3]", "null", '"Denver"', ""])
def test_non_object_or_non_standard_json_is_rejected(client, raw):
    resp = client.post(PLAN, raw, content_type="application/json")
    assert resp.status_code == 400
    assert code(resp) in ("invalid_json", "validation_error")


def test_form_encoded_body_is_refused(client):
    resp = client.post(PLAN, "origin=Denver", content_type="application/x-www-form-urlencoded")
    assert resp.status_code == 415
    assert code(resp) == "unsupported_media_type"


# --- field edges ------------------------------------------------------------


@pytest.mark.parametrize("load", [0, 80_000])
def test_load_weight_limits_are_inclusive(client, load):
    assert client.post(PLAN, body(load_weight_lb=load), format="json").status_code == 200


@pytest.mark.parametrize("load", [-1, 80_001, 42_000.5, True, "lots", None])
def test_bad_load_weight(client, load):
    resp = client.post(PLAN, body(load_weight_lb=load), format="json")
    assert resp.status_code == 400
    assert resp.json()["error"]["field"] == "load_weight_lb"


@pytest.mark.parametrize("interval", [10, 25, 50, "50"])
def test_interval_choices(client, interval):
    resp = client.post(PLAN, body(interval_mi=interval), format="json")
    assert resp.status_code == 200
    assert resp.json()["request"]["interval_mi"] == int(interval)


@pytest.mark.parametrize("interval", [0, 5, 30, 100, "ten"])
def test_bad_interval(client, interval):
    resp = client.post(PLAN, body(interval_mi=interval), format="json")
    assert resp.status_code == 400
    assert resp.json()["error"]["field"] == "interval_mi"


@pytest.mark.parametrize(
    "place, field",
    [
        ({"lat": 39.7}, "origin"),
        ({"lat": 91, "lng": 0}, "origin.lat"),
        ({"lat": 0, "lng": -181}, "origin.lng"),
        ({"query": "ab"}, "origin.query"),
        ({"query": "x" * 201}, "origin.query"),
        ({}, "origin"),
        (42, "origin"),
    ],
)
def test_bad_places(client, place, field):
    resp = client.post(PLAN, body(origin=place), format="json")
    assert resp.status_code == 400
    assert resp.json()["error"]["field"] == field


@pytest.mark.parametrize("dep", ["2026-13-01T08:00", "tomorrow", "2026-12-10", "", "2026-12-10T25:00"])
def test_bad_departure_formats(client, dep):
    resp = client.post(PLAN, body(departure_local=dep), format="json")
    assert resp.status_code == 400
    assert resp.json()["error"]["field"] == "departure_local"


def test_unicode_and_whitespace_in_queries(client):
    resp = client.get(SUGGEST, {"q": "  Dénver  "})
    assert resp.status_code == 200


# --- trip ids and heatmap parameters ---------------------------------------


@pytest.mark.parametrize("path", ["/api/v1/trips/not-a-uuid", "/api/v1/trips/../../etc/heatmap"])
def test_bad_trip_ids(client, path):
    resp = client.get(path)
    assert resp.status_code in (400, 404)
    assert code(resp) in ("validation_error", "not_found")


def test_unknown_trip_heatmap_is_404(client):
    resp = client.get("/api/v1/trips/00000000-0000-4000-8000-000000000000/heatmap")
    assert resp.status_code == 404
    assert code(resp) == "not_found"


@pytest.mark.parametrize("q", [{"hours": "10-5"}, {"hours": "0-49"}, {"hours": "abc"}, {"variables": "risk,bogus"}, {"variables": ","}])
def test_bad_heatmap_parameters(client, q):
    trip = client.post(PLAN, body(), format="json").json()["trip_id"]
    resp = client.get(f"/api/v1/trips/{trip}/heatmap", q)
    assert resp.status_code == 400
    assert code(resp) == "validation_error"


def test_heatmap_slices_match_the_full_payload(client):
    trip = client.post(PLAN, body(), format="json").json()["trip_id"]
    full = client.get(f"/api/v1/trips/{trip}/heatmap").json()
    part = client.get(f"/api/v1/trips/{trip}/heatmap", {"hours": "6-8", "variables": "wind_mph"}).json()
    assert list(part["frames"]) == ["wind_mph"]
    assert part["frames"]["wind_mph"] == full["frames"]["wind_mph"][6:9]
    assert part["times_utc"] == full["times_utc"][6:9]
    # Every frame has one value per point.
    n = len(full["points"]["lat"])
    assert all(len(row) == n for rows in full["frames"].values() for row in rows)


# --- headers ----------------------------------------------------------------


def test_security_headers(client):
    resp = client.get("/api/v1/health")
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert resp["Referrer-Policy"] == "same-origin"


def test_errors_never_leak_keys(client, settings):
    settings.HERE_API_KEY = "secret-here-key"
    settings.TOMTOM_API_KEY = "secret-tomtom-key"
    resp = client.get("/api/v1/health")
    assert "secret" not in resp.content.decode()


def test_weather_provider_returning_too_few_series_is_treated_as_a_failure(settings, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from routing.providers.mock import MockWeather
    from routing.services.weather import fetch_series

    settings.ALLOW_MOCK_FALLBACK = False
    real = MockWeather.hourly
    monkeypatch.setattr(MockWeather, "hourly", lambda self, pts, s, e: real(self, pts, s, e)[:-1])
    start = datetime(2026, 12, 10, 15, tzinfo=timezone.utc)
    series, source, warnings = fetch_series([(40.0, -100.0), (41.0, -95.0)], start, start + timedelta(hours=3))
    assert source is None
    assert all(v is None for v in series.values())
    assert warnings
