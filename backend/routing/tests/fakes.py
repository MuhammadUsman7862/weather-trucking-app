"""Fake HTTP responses shaped like the providers' documented payloads."""

from __future__ import annotations

import json

import flexpolyline


class FakeResponse:
    def __init__(self, status: int, body, headers=None):
        self.status_code = status
        self._body = body
        self.headers = headers or {}
        self.reason = "fake"

    def json(self):
        if isinstance(self._body, (dict, list)):
            return self._body
        return json.loads(self._body)


class FakeSession:
    """Returns queued responses in order and records each request."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls: list[tuple[str, dict]] = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params or {}))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def here_route(rid: str, pts, length_m: float, duration_s: float, labels=()):
    half = len(pts) // 2
    return {
        "id": rid,
        "routeLabels": [{"labelType": "Name", "name": {"value": l, "language": "en"}} for l in labels],
        "sections": [
            {
                "id": f"{rid}-s0",
                "type": "vehicle",
                "polyline": flexpolyline.encode(pts),
                "summary": {"length": length_m, "duration": duration_s, "baseDuration": duration_s},
                "spans": [
                    {"offset": 0, "length": length_m / 2, "duration": duration_s / 2},
                    {"offset": half, "length": length_m / 2, "duration": duration_s / 2},
                ],
                "notices": [],
            }
        ],
    }


def open_meteo_location(start_unix: int, hours: int, wind=10.0, rain=0.0, showers=0.0, snow_cm=0.0, snow_unit="cm"):
    return {
        "latitude": 40.0,
        "longitude": -100.0,
        "hourly_units": {"wind_speed_10m": "mp/h", "rain": "inch", "snowfall": snow_unit},
        "hourly": {
            "time": [start_unix + 3600 * i for i in range(hours)],
            "wind_speed_10m": [wind] * hours,
            "wind_gusts_10m": [wind * 1.5] * hours,
            "rain": [rain] * hours,
            "showers": [showers] * hours,
            "snowfall": [snow_cm] * hours,
        },
    }
