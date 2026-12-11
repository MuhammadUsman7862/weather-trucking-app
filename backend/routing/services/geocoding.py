"""Resolve user input into coordinates, with provider fallback and caching."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field

from django.conf import settings
from django.core.cache import cache

from ..domain.models import GeocodeCandidate, LatLng, Place
from ..errors import ServiceNotConfigured, Unprocessable, UpstreamFailed
from ..providers.base import ProviderError, ProviderNotConfigured
from ..providers.registry import geocoder_chain

log = logging.getLogger(__name__)

MIN_TOP_SCORE = 0.8
MIN_SCORE_GAP = 0.1


@dataclass
class Resolved:
    place: Place
    source: str  # "input" when the client sent coordinates
    warnings: list[str] = field(default_factory=list)


def resolve_place(value: dict, field_name: str) -> Resolved:
    """``value`` is {label, lat, lng} (a picked suggestion) or {query}."""
    if "lat" in value and "lng" in value:
        label = value.get("label") or f"{value['lat']:.5f}, {value['lng']:.5f}"
        return Resolved(Place(label, value["lat"], value["lng"]), "input")

    query = value["query"]
    candidates, source, warnings = _geocode(query)
    if not candidates:
        raise Unprocessable(
            f"No place found for {query!r}.", code="geocode_not_found", field=field_name
        )
    top = candidates[0]
    runner_up = candidates[1].score if len(candidates) > 1 else 0.0
    if top.score < MIN_TOP_SCORE or top.score - runner_up < MIN_SCORE_GAP:
        raise Unprocessable(
            f"{query!r} matches several places. Pick one.",
            code="geocode_ambiguous",
            field=field_name,
            details={"candidates": [_candidate_json(c) for c in candidates[:5]]},
        )
    return Resolved(Place(top.label, top.lat, top.lng), source, warnings)


def suggest(query: str, near: LatLng | None, limit: int = 5) -> tuple[list[dict], str, list[str]]:
    def call(provider):
        return provider.suggest(query, near, limit)

    results, source, warnings = _with_fallback("suggest", call)
    return [_candidate_json(c) for c in results[:limit]], source, warnings


def _geocode(query: str) -> tuple[list[GeocodeCandidate], str, list[str]]:
    key = "geo:" + hashlib.sha1(" ".join(query.lower().split()).encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached
    result = _with_fallback("geocode", lambda p: sorted(p.geocode(query), key=lambda c: -c.score))
    # Simulated results are not cached, so adding a key takes effect at once.
    if result[1] != "mock":
        cache.set(key, result, settings.CACHE_TTLS["geocode"])
    return result


def _with_fallback(action: str, call):
    chain = geocoder_chain()
    if not chain:
        raise ServiceNotConfigured(
            "No geocoding provider is configured. Set HERE_API_KEY or TOMTOM_API_KEY, "
            "or enable ALLOW_MOCK_FALLBACK for local development."
        )
    warnings: list[str] = []
    failures: list[str] = []
    unconfigured = 0
    for provider in chain:
        try:
            results = call(provider)
        except ProviderNotConfigured as exc:
            failures.append(str(exc))
            unconfigured += 1
            continue
        except ProviderError as exc:
            log.warning("geocoder %s failed during %s: %s", provider.name, action, exc)
            failures.append(str(exc))
            continue
        if provider.name == "mock" and failures:
            warnings.append(
                "Geocoding uses the offline city list because live providers are unavailable ("
                + "; ".join(failures) + ")."
            )
        elif provider.name == "mock":
            warnings.append("Geocoding uses the offline city list (simulated data).")
        elif failures:
            warnings.append(f"Geocoding fell back to {provider.name}.")
        return results, provider.name, warnings
    if unconfigured == len(chain):
        raise ServiceNotConfigured(
            "Geocoding provider has no API key: " + "; ".join(failures)
        )
    raise UpstreamFailed(
        "Geocoding is unavailable right now. Try again shortly.",
        details={"providers": failures},
    )


def _candidate_json(c: GeocodeCandidate) -> dict:
    return {"label": c.label, "lat": round(c.lat, 6), "lng": round(c.lng, 6)}
