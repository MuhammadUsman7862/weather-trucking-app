"""TomTom Search (geocoding) and Routing (truck), the fallback provider."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from urllib.parse import quote

from django.conf import settings

from ..domain.models import GeocodeCandidate, LatLng, RawRoute
from ..domain.route_builder import Section, build_route
from .base import NoRouteFound, ProviderError, ProviderNotConfigured
from .http import get_json

GEOCODE_URL = "https://api.tomtom.com/search/2/geocode/{q}.json"
TYPEAHEAD_URL = "https://api.tomtom.com/search/2/search/{q}.json"
ROUTE_URL = "https://api.tomtom.com/routing/1/calculateRoute/{locations}/json"


def _key() -> str:
    key = settings.TOMTOM_API_KEY
    if not key:
        raise ProviderNotConfigured("tomtom", "TOMTOM_API_KEY is not set")
    return key


def _candidates(data: dict) -> list[GeocodeCandidate]:
    out = []
    for r in data.get("results", []):
        pos = r.get("position") or {}
        if "lat" not in pos or "lon" not in pos:
            continue
        label = (r.get("address") or {}).get("freeformAddress") or r.get("poi", {}).get("name", "")
        score = (r.get("matchConfidence") or {}).get("score", 0.0)
        out.append(GeocodeCandidate(label, pos["lat"], pos["lon"], float(score)))
    return out


class TomTomGeocoder:
    name = "tomtom"

    def geocode(self, query: str, limit: int = 5) -> list[GeocodeCandidate]:
        url = GEOCODE_URL.format(q=quote(query, safe=""))
        return _candidates(get_json("tomtom", url, {"key": _key(), "limit": limit}))

    def suggest(self, query: str, near: LatLng | None, limit: int = 5) -> list[GeocodeCandidate]:
        url = TYPEAHEAD_URL.format(q=quote(query, safe=""))
        params = {"key": _key(), "limit": limit, "typeahead": "true"}
        if near:
            params.update(lat=near.lat, lon=near.lng)
        return [
            GeocodeCandidate(c.label, c.lat, c.lng, 1.0)
            for c in _candidates(get_json("tomtom", url, params))
        ]


class TomTomRouter:
    name = "tomtom"

    def routes(
        self,
        origin: LatLng,
        destination: LatLng,
        departure: datetime,
        gross_weight_kg: int,
        alternatives: int = 2,
        via: Sequence[LatLng] = (),
    ) -> list[RawRoute]:
        stops = [origin, *via, destination]
        locations = ":".join(f"{p.lat},{p.lng}" for p in stops)
        params = {
            "key": _key(),
            "travelMode": "truck",
            "vehicleCommercial": "true",
            "vehicleWeight": gross_weight_kg,
            "departAt": departure.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "routeRepresentation": "polyline",
            "traffic": "true",
        }
        if alternatives and not via:
            params["maxAlternatives"] = alternatives
        try:
            data = get_json("tomtom", ROUTE_URL.format(locations=locations), params)
        except ProviderError as exc:
            # TomTom answers 400 with NO_ROUTE_FOUND when no route exists.
            if exc.status == 400 and "route" in str(exc).lower():
                raise NoRouteFound("tomtom", "No truck route found") from exc
            raise
        return parse_routes(data, via=via[0] if via else None)


def parse_routes(data: dict, via: LatLng | None = None) -> list[RawRoute]:
    routes_json = data.get("routes") or []
    if not routes_json:
        raise NoRouteFound("tomtom")
    out = []
    for i, r in enumerate(routes_json):
        sections = []
        for leg in r.get("legs", []):
            summary = leg.get("summary") or {}
            pts = [(p["latitude"], p["longitude"]) for p in leg.get("points", [])]
            sections.append(
                Section(
                    points=pts,
                    length_m=float(summary.get("lengthInMeters", 0)),
                    duration_s=float(summary.get("travelTimeInSeconds", 0)),
                )
            )
        out.append(build_route("tomtom", f"tomtom-{i}", sections, via=via))
    return out
