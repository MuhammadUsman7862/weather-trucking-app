"""HERE Geocoding & Search v7 and Routing v8 (truck)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone

import flexpolyline
from django.conf import settings

from ..domain.models import GeocodeCandidate, LatLng, RawRoute
from ..domain.route_builder import Section, Span, build_route
from .base import NoRouteFound, ProviderError, ProviderNotConfigured
from .http import get_json

GEOCODE_URL = "https://geocode.search.hereapi.com/v1/geocode"
AUTOSUGGEST_URL = "https://autosuggest.search.hereapi.com/v1/autosuggest"
ROUTES_URL = "https://router.hereapi.com/v8/routes"
DEFAULT_SUGGEST_AT = "39.83,-98.58"  # geographic centre of the contiguous US

# Notice codes HERE uses when it answers but cannot build a route.
_NO_ROUTE_CODES = {
    "noRouteFound",
    "couldNotMatchOrigin",
    "couldNotMatchDestination",
    "violatedVehicleRestriction",
    "violatedBlockedRoad",
}


def _key() -> str:
    key = settings.HERE_API_KEY
    if not key:
        raise ProviderNotConfigured("here", "HERE_API_KEY is not set")
    return key


class HereGeocoder:
    name = "here"

    def geocode(self, query: str, limit: int = 5) -> list[GeocodeCandidate]:
        data = get_json("here", GEOCODE_URL, {"q": query, "limit": limit, "apiKey": _key()})
        out = []
        for item in data.get("items", []):
            pos = item.get("position") or {}
            if "lat" not in pos or "lng" not in pos:
                continue
            score = (item.get("scoring") or {}).get("queryScore", 0.0)
            out.append(GeocodeCandidate(item.get("title", query), pos["lat"], pos["lng"], float(score)))
        return out

    def suggest(self, query: str, near: LatLng | None, limit: int = 5) -> list[GeocodeCandidate]:
        at = f"{near.lat},{near.lng}" if near else DEFAULT_SUGGEST_AT
        data = get_json(
            "here",
            AUTOSUGGEST_URL,
            {"q": query, "at": at, "limit": limit, "apiKey": _key()},
        )
        out = []
        for item in data.get("items", []):
            pos = item.get("position")
            if not pos:  # category / query suggestions carry no position
                continue
            out.append(GeocodeCandidate(item.get("title", query), pos["lat"], pos["lng"], 1.0))
        return out


class HereRouter:
    name = "here"

    def routes(
        self,
        origin: LatLng,
        destination: LatLng,
        departure: datetime,
        gross_weight_kg: int,
        alternatives: int = 2,
        via: Sequence[LatLng] = (),
    ) -> list[RawRoute]:
        params: dict = {
            "transportMode": "truck",
            "origin": f"{origin.lat},{origin.lng}",
            "destination": f"{destination.lat},{destination.lng}",
            "departureTime": departure.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "vehicle[grossWeight]": gross_weight_kg,
            "return": "polyline,summary,routeLabels",
            "spans": "length,duration",
            "apiKey": _key(),
        }
        if alternatives:
            params["alternatives"] = alternatives
        if via:
            # requests encodes a list as repeated keys: via=..&via=..
            params["via"] = [f"{p.lat},{p.lng}!passThrough=true" for p in via]

        data = get_json("here", ROUTES_URL, params)
        return parse_routes(data, via=via[0] if via else None)


def parse_routes(data: dict, via: LatLng | None = None) -> list[RawRoute]:
    routes_json = data.get("routes") or []
    if not routes_json:
        notices = data.get("notices") or []
        codes = {n.get("code") for n in notices}
        title = next((n.get("title") for n in notices if n.get("title")), "No truck route found")
        if codes & _NO_ROUTE_CODES or not notices:
            raise NoRouteFound("here", title)
        raise ProviderError("here", title)

    out = []
    for i, r in enumerate(routes_json):
        sections = []
        notices: list[str] = []
        for s in r.get("sections", []):
            try:
                pts = flexpolyline.decode(s["polyline"])
            except (KeyError, ValueError) as exc:
                raise ProviderError("here", "route section without a valid polyline") from exc
            summary = s.get("summary") or {}
            spans = [
                Span(sp.get("offset", 0), sp.get("length"), sp.get("duration"))
                for sp in s.get("spans", [])
            ]
            sections.append(
                Section(
                    points=[(p[0], p[1]) for p in pts],
                    length_m=float(summary.get("length", 0)),
                    duration_s=float(summary.get("duration", 0)),
                    spans=spans,
                )
            )
            notices += [n["title"] for n in s.get("notices", []) if n.get("title")]
        labels = [
            (lbl.get("name") or {}).get("value")
            for lbl in r.get("routeLabels", [])
            if (lbl.get("name") or {}).get("value")
        ]
        out.append(
            build_route("here", r.get("id") or f"here-{i}", sections, labels, notices, via=via)
        )
    return out
