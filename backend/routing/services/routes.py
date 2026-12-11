"""Three distinct truck routes: provider alternatives, then via-point fill."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime

from django.conf import settings
from django.core.cache import cache

from ..domain.distinctness import select_distinct
from ..domain.geometry import haversine_m, initial_bearing, offset_point, point_at_distance
from ..domain.models import METERS_PER_MILE, LatLng, Place, RawRoute
from ..errors import ServiceNotConfigured, Unprocessable, UpstreamFailed
from ..providers.base import NoRouteFound, ProviderError, ProviderNotConfigured
from ..providers.registry import router_chain

log = logging.getLogger(__name__)

TARGET_ROUTES = 3
VIA_MIN_M = 15 * METERS_PER_MILE
VIA_MAX_M = 150 * METERS_PER_MILE
VIA_FRACTION = 0.15


@dataclass
class RouteSet:
    routes: list[RawRoute]
    source: str
    warnings: list[str] = field(default_factory=list)


def find_routes(origin: Place, destination: Place, departure: datetime, gross_kg: int) -> RouteSet:
    key = "route:{:.4f},{:.4f}:{:.4f},{:.4f}:{}:{}".format(
        origin.lat, origin.lng, destination.lat, destination.lng,
        departure.strftime("%Y%m%d%H"), gross_kg,
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    chain = router_chain()
    if not chain:
        raise ServiceNotConfigured(
            "No routing provider is configured. Set HERE_API_KEY or TOMTOM_API_KEY, "
            "or enable ALLOW_MOCK_FALLBACK for local development."
        )

    failures: list[str] = []
    unconfigured = 0
    no_route: NoRouteFound | None = None
    for provider in chain:
        if no_route is not None and provider.name == "mock":
            break  # a real router said there is no route: never invent one
        try:
            result = _routes_from(provider, origin.point, destination.point, departure, gross_kg)
        except NoRouteFound as exc:
            no_route = exc
            continue
        except ProviderNotConfigured as exc:
            failures.append(str(exc))
            unconfigured += 1
            continue
        except ProviderError as exc:
            log.warning("router %s failed: %s", provider.name, exc)
            failures.append(str(exc))
            continue

        if provider.name == "mock":
            reason = f" because live routing is unavailable ({'; '.join(failures)})" if failures else ""
            result.warnings.insert(0, f"Routes are simulated{reason}; they do not follow real roads.")
        elif failures:
            result.warnings.insert(0, f"Routing fell back to {provider.name}.")
        if provider.name != "mock":
            cache.set(key, result, settings.CACHE_TTLS["route"])
        return result

    if no_route is not None:
        raise Unprocessable(
            "No legal truck route connects these places. " + str(no_route),
            code="no_truck_route",
        )
    if unconfigured == len(chain):
        raise ServiceNotConfigured("Routing provider has no API key: " + "; ".join(failures))
    raise UpstreamFailed(
        "Routing is unavailable right now. Try again shortly.",
        details={"providers": failures},
    )


def _routes_from(provider, origin: LatLng, destination: LatLng, departure, gross_kg) -> RouteSet:
    rules = settings.TRIP_RULES
    candidates = provider.routes(origin, destination, departure, gross_kg, alternatives=TARGET_ROUTES - 1)
    if not candidates:
        raise NoRouteFound(provider.name)

    def pick(routes):
        return select_distinct(
            routes,
            max_overlap=rules["ROUTE_MAX_OVERLAP"],
            max_length_ratio=rules["DETOUR_MAX_LENGTH_RATIO"],
            max_duration_ratio=rules["DETOUR_MAX_DURATION_RATIO"],
            limit=TARGET_ROUTES,
        )[0]

    kept = pick(candidates)
    warnings: list[str] = []
    provider_count = len(kept)

    if len(kept) < TARGET_ROUTES:
        for via in _via_points(kept[0], origin, destination):
            if len(kept) >= TARGET_ROUTES:
                break
            try:
                extra = provider.routes(origin, destination, departure, gross_kg, alternatives=0, via=[via])
            except (NoRouteFound, ProviderError) as exc:
                log.info("via-point route through %s failed: %s", via, exc)
                continue
            kept = pick(kept + extra)
        if len(kept) > provider_count:
            warnings.append(
                f"Only {provider_count} distinct provider route(s); "
                f"{len(kept) - provider_count} more built with a via point."
            )

    if len(kept) < TARGET_ROUTES:
        straight_mi = haversine_m((origin.lat, origin.lng), (destination.lat, destination.lng)) / METERS_PER_MILE
        hint = " for a short trip" if straight_mi < 30 else ""
        warnings.append(f"Only {len(kept)} distinct route(s) found{hint}.")

    for r in kept:
        warnings.extend(r.notices)
    return RouteSet(kept, provider.name, warnings)


def _via_points(fastest: RawRoute, origin: LatLng, destination: LatLng) -> list[LatLng]:
    """Midpoint of the fastest route pushed left, then right, of the O-D line."""
    a, b = (origin.lat, origin.lng), (destination.lat, destination.lng)
    straight = haversine_m(a, b)
    d = min(VIA_MAX_M, max(VIA_MIN_M, VIA_FRACTION * straight))
    mid, _, _ = point_at_distance(fastest.polyline, fastest.cum_dist_m, fastest.length_m / 2)
    bearing = initial_bearing(a, b)
    return [LatLng(*offset_point(mid, bearing - 90, d)), LatLng(*offset_point(mid, bearing + 90, d))]
