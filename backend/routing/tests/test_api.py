"""Contract tests for the HTTP API, fully offline."""


import pytest
from rest_framework.test import APIClient

from routing.providers import http

from .fakes import FakeResponse, FakeSession, here_route

PLAN = "/api/v1/trips/plan"


@pytest.fixture
def client():
    return APIClient()


def body(**over):
    data = {
        "origin": {"query": "Denver"},
        "destination": {"query": "Chicago"},
        "departure_local": "2026-12-10T10:00",  # Denver local = 17:00Z
        "load_weight_lb": 42_000,
        "interval_mi": 25,
    }
    data.update(over)
    return data


def post(client, **over):
    return client.post(PLAN, body(**over), format="json")


def assert_error(resp, status, code, field=None):
    assert resp.status_code == status, resp.json()
    err = resp.json()["error"]
    assert err["code"] == code
    assert err["message"]
    if field:
        assert err["field"] == field
    return err


# --- happy path ----------------------------------------------------------


def test_plan_returns_three_ranked_routes(client):
    resp = post(client)
    assert resp.status_code == 200, resp.json()
    data = resp.json()
    assert data["request"]["departure_utc"] == "2026-12-10T17:00:00Z"
    assert data["request"]["timezone"] == "America/Denver"
    assert data["request"]["gross_weight_lb"] == 77_000
    assert data["data_sources"] == {"geocoding": "mock", "routing": "mock", "weather": "mock"}
    assert len(data["routes"]) == 3
    assert [r["rank"] for r in data["routes"]] == [1, 2, 3]
    assert data["recommended_route_id"] == data["routes"][0]["id"]
    assert any("simulated" in w.lower() for w in data["warnings"])

    route = data["routes"][0]
    assert route["polyline_format"] == "here_flexible_polyline"
    cps = route["checkpoints"]
    assert cps[0]["kind"] == "origin" and cps[-1]["kind"] == "destination"
    assert cps[1]["distance_mi"] == 25.0
    assert sum(c["segment_mi"] for c in cps) == pytest.approx(route["distance_mi"], abs=0.1)
    assert cps[0]["eta_utc"] == "2026-12-10T17:00:00Z"
    assert cps[-1]["eta_utc"] == route["arrival_utc"]
    assert cps[1]["risk"]["level"] == "low"  # calm mock weather
    assert set(cps[1]["weather"]) == {"wind_mph", "gust_mph", "rain_in_hr", "snow_in_hr", "forecast_hour_utc"}


@pytest.mark.parametrize("interval,count_at_least", [(10, 100), (50, 20)])
def test_interval_changes_checkpoint_count(client, interval, count_at_least):
    data = post(client, interval_mi=interval).json()
    assert len(data["routes"][0]["checkpoints"]) >= count_at_least


def test_coordinates_skip_geocoding(client):
    data = post(
        client,
        origin={"label": "Yard", "lat": 39.74, "lng": -104.99},
        destination={"lat": 41.88, "lng": -87.63},
    ).json()
    assert data["request"]["origin"]["label"] == "Yard"
    assert data["data_sources"]["geocoding"] == "input"


def test_stormy_weather_is_classified_and_ranked(client, settings):
    settings.MOCK_WEATHER_SCENARIO = "storm"
    data = post(client, departure_local="2026-12-11T08:00").json()  # storm crosses the route
    levels = {c["risk"]["level"] for r in data["routes"] for c in r["checkpoints"]}
    assert {"severe", "no_travel"} & levels, "the mock storm should produce serious hazards"
    loads = {c["risk"]["load_rule"] for r in data["routes"] for c in r["checkpoints"]}
    assert "35-44mph_gt_40000lb" in loads  # 42,000 lb load in 35-44 mph wind
    for r in data["routes"]:
        assert sum(r["summary"]["miles_by_level"].values()) == pytest.approx(r["distance_mi"], abs=0.5)


def test_saved_plan_can_be_replayed(client):
    data = post(client).json()
    again = client.get(f"/api/v1/trips/{data['trip_id']}")
    assert again.status_code == 200
    assert again.json()["trip_id"] == data["trip_id"]


def test_explicit_utc_offset_is_accepted(client):
    data = post(client, departure_local="2026-12-10T18:00:00Z").json()
    assert data["request"]["departure_utc"] == "2026-12-10T18:00:00Z"


def test_departure_a_few_minutes_ago_is_clamped_to_now(client):
    # Frozen now is 15:00Z = 08:00 in Denver; 07:50 is within the grace window.
    data = post(client, departure_local="2026-12-10T07:50").json()
    assert data["request"]["departure_utc"] == "2026-12-10T15:00:00Z"


def test_suggest(client):
    resp = client.get("/api/v1/places/suggest", {"q": "den"})
    assert resp.status_code == 200
    assert resp.json()["items"][0]["label"].startswith("Denver")


def test_health_reports_providers_without_secrets(client, settings):
    settings.HERE_API_KEY = "super-secret"
    data = client.get("/api/v1/health").json()
    assert data["providers"]["keys"]["here"] is True
    assert "super-secret" not in str(data)


# --- validation errors (400) ----------------------------------------------


@pytest.mark.parametrize(
    "override,field",
    [
        ({"load_weight_lb": -1}, "load_weight_lb"),
        ({"load_weight_lb": 80_001}, "load_weight_lb"),
        ({"load_weight_lb": "heavy"}, "load_weight_lb"),
        ({"interval_mi": 15}, "interval_mi"),
        ({"departure_local": "tomorrow"}, "departure_local"),
        ({"origin": {"query": "ab"}}, "origin.query"),
        ({"origin": {"lat": 91, "lng": 0}}, "origin.lat"),
        ({"origin": {"lat": 40}}, "origin"),
        ({"origin": {}}, "origin"),
    ],
)
def test_invalid_fields(client, override, field):
    assert_error(post(client, **override), 400, "validation_error", field)


def test_missing_field(client):
    data = body()
    del data["destination"]
    assert_error(client.post(PLAN, data, format="json"), 400, "validation_error", "destination")


def test_same_origin_and_destination(client):
    resp = post(client, destination={"query": "Denver"})
    assert_error(resp, 400, "validation_error", "destination")


def test_malformed_json(client):
    resp = client.post(PLAN, "{not json", content_type="application/json")
    assert_error(resp, 400, "invalid_json")


def test_wrong_method_and_unknown_path(client):
    assert_error(client.get(PLAN), 405, "method_not_allowed")
    assert_error(client.get("/api/v1/nope"), 404, "not_found")
    assert_error(client.get("/api/v1/trips/not-a-uuid"), 400, "validation_error", "trip_id")
    assert_error(client.get("/api/v1/trips/00000000-0000-0000-0000-000000000000"), 404, "not_found")


# --- unprocessable (422) --------------------------------------------------


def test_geocode_not_found(client):
    assert_error(post(client, origin={"query": "Atlantis"}), 422, "geocode_not_found", "origin")


def test_geocode_ambiguous_lists_candidates(client):
    err = assert_error(post(client, destination={"query": "San"}), 422, "geocode_ambiguous", "destination")
    labels = [c["label"] for c in err["details"]["candidates"]]
    assert any("San Antonio" in l for l in labels) and any("San Francisco" in l for l in labels)


def test_unreachable_destination(client):
    assert_error(post(client, destination={"query": "Honolulu"}), 422, "no_truck_route")


@pytest.mark.parametrize("dep", ["2026-12-10T07:00", "2026-12-18T09:00"])
def test_departure_out_of_range(client, dep):
    assert_error(post(client, departure_local=dep), 422, "departure_out_of_range", "departure_local")


# --- provider failures and fallbacks --------------------------------------


def test_missing_keys_without_mock_fallback_is_503(client, settings):
    settings.ALLOW_MOCK_FALLBACK = False
    resp = post(client, origin={"lat": 39.74, "lng": -104.99}, destination={"lat": 41.88, "lng": -87.63})
    assert_error(resp, 503, "provider_not_configured")


def test_here_outage_falls_back_to_mock_with_warning(client, settings, monkeypatch):
    settings.HERE_API_KEY = "k"
    monkeypatch.setattr(http, "_session", FakeSession(FakeResponse(503, {})))
    data = post(client, origin={"lat": 39.74, "lng": -104.99}, destination={"lat": 41.88, "lng": -87.63}).json()
    assert data["data_sources"]["routing"] == "mock"
    assert any("live routing is unavailable" in w for w in data["warnings"])


def test_here_outage_without_fallback_is_502(client, settings, monkeypatch):
    settings.HERE_API_KEY = "k"
    settings.ALLOW_MOCK_FALLBACK = False
    monkeypatch.setattr(http, "_session", FakeSession(FakeResponse(503, {})))
    resp = post(client, origin={"lat": 39.74, "lng": -104.99}, destination={"lat": 41.88, "lng": -87.63})
    assert_error(resp, 502, "provider_error")


def test_real_no_route_is_never_replaced_by_a_simulated_one(client, settings, monkeypatch):
    settings.HERE_API_KEY = "k"
    no_route = {"routes": [], "notices": [{"title": "Couldn't find a route.", "code": "noRouteFound"}]}
    monkeypatch.setattr(http, "_session", FakeSession(FakeResponse(200, no_route)))
    resp = post(client, origin={"lat": 39.74, "lng": -104.99}, destination={"lat": 41.88, "lng": -87.63})
    assert_error(resp, 422, "no_truck_route")


def test_here_routes_with_live_weather_failure(client, settings, monkeypatch):
    """HERE gives one route; via points fill the rest; weather fails -> unknown."""
    settings.HERE_API_KEY = "k"
    settings.WEATHER_PROVIDER = "open_meteo"
    settings.ALLOW_MOCK_FALLBACK = False
    main = [(39.74 + i * 0.0955, -104.99 + i * 0.788) for i in range(23)]
    north = [(39.74, -104.99), (43.0, -96.0), (41.88, -87.63)]
    south = [(39.74, -104.99), (38.0, -96.0), (41.88, -87.63)]
    session = FakeSession(
        FakeResponse(200, {"routes": [here_route("main", main, 1_610_000, 54_000, ["I-76", "I-80"])]}),
        FakeResponse(200, {"routes": [here_route("north", north, 1_800_000, 62_000, ["I-90"])]}),
        FakeResponse(200, {"routes": [here_route("south", south, 1_850_000, 64_000, ["I-70"])]}),
        FakeResponse(500, {}),  # Open-Meteo
    )
    monkeypatch.setattr(http, "_session", session)
    data = post(client, origin={"lat": 39.74, "lng": -104.99}, destination={"lat": 41.88, "lng": -87.63}).json()

    assert data["data_sources"]["routing"] == "here"
    assert data["data_sources"]["weather"] is None
    assert len(data["routes"]) == 3
    assert {r["label"] for r in data["routes"]} == {"via I-76, I-80", "via I-90", "via I-70"}
    assert any("via point" in w for w in data["warnings"])
    assert any("Weather is unavailable" in w for w in data["warnings"])
    for r in data["routes"]:
        assert r["summary"]["forecast_incomplete"] is True
        assert all(c["risk"]["level"] == "unknown" for c in r["checkpoints"])
    # Gross weight in kg reached HERE.
    assert session.calls[0][1]["vehicle[grossWeight]"] == round(77_000 * 0.45359237)


# --- rate limiting and CORS -----------------------------------------------


def test_rate_limit_envelope(client, monkeypatch):
    from rest_framework.throttling import ScopedRateThrottle

    # DRF reads rates once at import, so patch the class attribute.
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"plan": "1/hour", "places": "1/hour"})
    client.get("/api/v1/places/suggest", {"q": "den"})
    resp = client.get("/api/v1/places/suggest", {"q": "den"})
    err = assert_error(resp, 429, "rate_limited")
    assert "retry_after_s" in err["details"]
    assert resp["Retry-After"]


def test_cors_allows_configured_origin(client, settings):
    settings.CORS_ALLOWED_ORIGINS = ["http://localhost:5173"]
    resp = client.options(
        PLAN, HTTP_ORIGIN="http://localhost:5173", HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST"
    )
    assert resp["Access-Control-Allow-Origin"] == "http://localhost:5173"
    other = client.options(PLAN, HTTP_ORIGIN="https://evil.example", HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST")
    assert "Access-Control-Allow-Origin" not in other


def test_dst_gap_moves_forward_with_warning(client, settings):
    # 2027-03-14 02:30 does not exist in Denver (spring forward).
    settings.TRIP_RULES = {**settings.TRIP_RULES, "DEPARTURE_MAX_DAYS_AHEAD": 120}
    data = post(client, departure_local="2027-03-14T02:30").json()
    assert data["request"]["departure_utc"] == "2027-03-14T09:00:00Z"  # 03:00 MDT
    assert any("spring forward" in w for w in data["warnings"])
