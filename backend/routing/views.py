from __future__ import annotations

import uuid

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .domain.models import LatLng
from .errors import ApiError
from .providers.registry import describe
from .serializers import HeatmapQuerySerializer, SuggestQuerySerializer, TripPlanSerializer
from .services import geocoding
from .services.heatmap import heatmap
from .services.plan_trip import TripRequest, get_plan, plan_trip


class HealthView(APIView):
    def get(self, request: Request) -> Response:
        return Response({"status": "ok", "providers": describe()})


class PlaceSuggestView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "places"

    def get(self, request: Request) -> Response:
        ser = SuggestQuerySerializer(data=request.query_params)
        ser.is_valid(raise_exception=True)
        near = LatLng(*ser.validated_data["at"]) if "at" in ser.validated_data else None
        items, source, warnings = geocoding.suggest(ser.validated_data["q"], near, ser.validated_data["limit"])
        return Response({"items": items, "source": source, "warnings": warnings})


class TripPlanView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "plan"

    def post(self, request: Request) -> Response:
        ser = TripPlanSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        dep = data["departure_local"]
        req = TripRequest(
            origin=data["origin"],
            destination=data["destination"],
            departure_local=dep if dep.tzinfo is None else None,
            departure=dep if dep.tzinfo is not None else None,
            load_weight_lb=data["load_weight_lb"],
            interval_mi=int(data["interval_mi"]),
        )
        return Response(plan_trip(req))


def _check_trip_id(trip_id: str) -> None:
    try:
        uuid.UUID(trip_id)
    except ValueError:
        raise ApiError("Trip id must be a UUID.", code="validation_error", field="trip_id") from None


class TripDetailView(APIView):
    def get(self, request: Request, trip_id: str) -> Response:
        _check_trip_id(trip_id)
        plan = get_plan(trip_id)
        if plan is None:
            raise ApiError("Trip not found or expired.", code="not_found", status_code=404)
        return Response(plan)


class TripHeatmapView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "heatmap"

    def get(self, request: Request, trip_id: str) -> Response:
        _check_trip_id(trip_id)
        ser = HeatmapQuerySerializer(data=request.query_params)
        ser.is_valid(raise_exception=True)
        lo, hi = ser.validated_data["hours"]
        resp = Response(heatmap(trip_id, lo, hi, ser.validated_data["variables"]))
        resp["Cache-Control"] = "private, max-age=600"
        return resp
