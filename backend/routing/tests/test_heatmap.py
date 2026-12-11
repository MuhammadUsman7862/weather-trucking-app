"""GET /api/v1/trips/{id}/heatmap: 0-48 h corridor frames."""

import pytest
from rest_framework.test import APIClient

from routing.providers import http, mock

from .fakes import FakeResponse, FakeSession
from .test_api import assert_error


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def storm(settings):
    settings.MOCK_WEATHER_SCENARIO = "storm"


def plan(client, **over):
    body = {
        "origin": {"query": "Denver"},
        "destination": {"query": "Chicago"},
        "departure_local": "2026-12-11T08:00",  # 15:00Z, the mock storm crosses the route
        "load_weight_lb": 42_000,
        "interval_mi": 25,
    }
    body.update(over)
    resp = client.post("/api/v1/trips/plan", body, format="json")
    assert resp.status_code == 200, resp.json()
    return resp.json()


def url(trip_id):
    return f"/api/v1/trips/{trip_id}/heatmap"


def test_full_heatmap_shape(client, storm):
    trip = plan(client)
    resp = client.get(url(trip["trip_id"]))
    assert resp.status_code == 200, resp.json()
    data = resp.json()

    assert data["start_utc"] == "2026-12-11T15:00:00Z"
    assert (data["hour_from"], data["hour_to"]) == (0, 48)
    assert len(data["times_utc"]) == 49
    assert data["times_utc"][-1] == "2026-12-13T15:00:00Z"

    n = data["grid"]["total_points"]
    assert len(data["points"]["lat"]) == len(data["points"]["lng"]) == n
    assert 0 < data["grid"]["corridor_points"] <= 400
    assert set(data["frames"]) == {"risk", "wind_mph", "rain_in_hr_x100", "snow_in_hr_x100"}
    for frames in data["frames"].values():
        assert len(frames) == 49 and all(len(f) == n for f in frames)
    risk_values = {v for f in data["frames"]["risk"] for v in f}
    assert risk_values <= {0, 1, 2, 3, 4} and len(risk_values) > 1  # the storm shows

    assert [r["id"] for r in data["routes"]] == [r["id"] for r in trip["routes"]]
    for hr, tr in zip(data["routes"], trip["routes"]):
        assert len(hr["checkpoint_points"]) == len(tr["checkpoints"])
        assert all(data["grid"]["corridor_points"] <= i < n for i in hr["checkpoint_points"])
        assert hr["checkpoint_eta_hours"][0] == 0
        assert hr["checkpoint_eta_hours"] == sorted(hr["checkpoint_eta_hours"])


def test_frames_agree_with_the_plan_at_the_origin(client, storm):
    trip = plan(client)
    data = client.get(url(trip["trip_id"])).json()
    route, hroute = trip["routes"][0], data["routes"][0]
    origin_cp, origin_idx = route["checkpoints"][0], hroute["checkpoint_points"][0]
    levels = ["low", "moderate", "high", "severe", "no_travel"]
    assert levels[data["frames"]["risk"][0][origin_idx]] == origin_cp["risk"]["level"]
    assert data["frames"]["wind_mph"][0][origin_idx] == round(origin_cp["weather"]["wind_mph"])


def test_risk_shifts_over_time(client, storm):
    data = client.get(url(plan(client)["trip_id"])).json()
    frames = data["frames"]["risk"]
    assert frames[0] != frames[24] or frames[0] != frames[48]


def test_hour_window_and_variable_subset(client):
    trip_id = plan(client)["trip_id"]
    data = client.get(url(trip_id), {"hours": "6-12", "variables": "risk,wind_mph"}).json()
    assert (data["hour_from"], data["hour_to"]) == (6, 12)
    assert len(data["times_utc"]) == 7 and data["times_utc"][0] == "2026-12-11T21:00:00Z"
    assert set(data["frames"]) == {"risk", "wind_mph"}
    assert len(data["frames"]["risk"]) == 7


def test_payload_is_gzipped_and_cacheable(client):
    trip_id = plan(client)["trip_id"]
    plain = client.get(url(trip_id))
    zipped = client.get(url(trip_id), HTTP_ACCEPT_ENCODING="gzip")
    assert zipped["Content-Encoding"] == "gzip"
    assert len(zipped.content) < len(plain.content) / 4
    assert "max-age" in plain["Cache-Control"]


def test_long_trip_payload_stays_bounded(client):
    trip_id = plan(client, origin={"query": "Los Angeles"}, destination={"query": "New York"})["trip_id"]
    resp = client.get(url(trip_id), HTTP_ACCEPT_ENCODING="gzip")
    data = client.get(url(trip_id)).json()
    assert data["grid"]["corridor_points"] <= 400
    assert data["grid"]["cell_deg"] > 0.25  # coarsened to fit
    assert len(resp.content) < 100_000


def test_checkpoint_forecasts_come_from_the_plan_cache(client, monkeypatch):
    trip_id = plan(client)["trip_id"]
    requested = []
    real = mock.MockWeather.hourly

    def counting(self, points, start, end):
        requested.extend(points)
        return real(self, points, start, end)

    monkeypatch.setattr(mock.MockWeather, "hourly", counting)
    data = client.get(url(trip_id)).json()
    assert len(requested) == data["grid"]["corridor_points"]  # checkpoints not refetched
    client.get(url(trip_id), {"hours": "0-5"})
    assert len(requested) == data["grid"]["corridor_points"]  # second call fully cached


def test_weather_outage_gives_missing_values_not_an_error(client, settings, monkeypatch):
    trip_id = plan(client)["trip_id"]
    settings.WEATHER_PROVIDER = "open_meteo"
    settings.ALLOW_MOCK_FALLBACK = False
    monkeypatch.setattr(http, "_session", FakeSession(*[FakeResponse(503, {})] * 10))
    resp = client.get(url(trip_id))
    assert resp.status_code == 200
    data = resp.json()
    corridor = data["grid"]["corridor_points"]
    assert all(v == -1 for f in data["frames"]["risk"] for v in f[:corridor])
    assert any("unavailable" in w for w in data["warnings"])


@pytest.mark.parametrize(
    "params,field",
    [({"hours": "0-49"}, "hours"), ({"hours": "12-6"}, "hours"), ({"hours": "abc"}, "hours"),
     ({"variables": "risk,temperature"}, "variables"), ({"variables": ","}, "variables")],
)
def test_invalid_query(client, params, field):
    trip_id = plan(client)["trip_id"]
    assert_error(client.get(url(trip_id), params), 400, "validation_error", field)


def test_unknown_or_malformed_trip(client):
    assert_error(client.get(url("00000000-0000-0000-0000-000000000000")), 404, "not_found")
    assert_error(client.get(url("nope")), 400, "validation_error", "trip_id")
