"""Input validation for the API. Output is built in services/plan_trip.py."""

from __future__ import annotations

import re
from datetime import datetime

from django.conf import settings
from rest_framework import serializers

from .domain.sampling import ALLOWED_INTERVALS_MI

_DEPARTURE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$")


class PlaceInputSerializer(serializers.Serializer):
    """Either a picked suggestion {label, lat, lng} or free text {query}."""

    label = serializers.CharField(required=False, allow_blank=True, max_length=200)
    lat = serializers.FloatField(required=False, min_value=-90, max_value=90)
    lng = serializers.FloatField(required=False, min_value=-180, max_value=180)
    query = serializers.CharField(required=False, min_length=3, max_length=200, trim_whitespace=True)

    def to_internal_value(self, data):
        if isinstance(data, str):  # allow "Denver, CO" as shorthand for {query}
            data = {"query": data}
        return super().to_internal_value(data)

    def validate(self, attrs):
        has_coords = "lat" in attrs or "lng" in attrs
        if has_coords:
            if "lat" not in attrs or "lng" not in attrs:
                raise serializers.ValidationError("Send both lat and lng.")
            return {k: attrs[k] for k in ("label", "lat", "lng") if k in attrs}
        if not attrs.get("query"):
            raise serializers.ValidationError("Send either {lat, lng} or a query of 3-200 characters.")
        return {"query": attrs["query"]}


class TripPlanSerializer(serializers.Serializer):
    origin = PlaceInputSerializer()
    destination = PlaceInputSerializer()
    departure_local = serializers.CharField(
        help_text="YYYY-MM-DDTHH:MM in the origin's local time. An ISO time with an offset is also accepted."
    )
    load_weight_lb = serializers.IntegerField(min_value=0)
    interval_mi = serializers.ChoiceField(choices=ALLOWED_INTERVALS_MI, default=25)

    def validate_load_weight_lb(self, value: int) -> int:
        limit = settings.TRIP_RULES["MAX_LOAD_WEIGHT_LB"]
        if value > limit:
            raise serializers.ValidationError(f"Ensure this value is less than or equal to {limit}.")
        return value

    def validate_departure_local(self, value: str) -> datetime:
        # A date alone would parse as midnight; require the time explicitly.
        if not _DEPARTURE_RE.match(value.strip()):
            raise serializers.ValidationError("Use the format YYYY-MM-DDTHH:MM.")
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            raise serializers.ValidationError("Use the format YYYY-MM-DDTHH:MM.") from None
        return parsed.replace(second=0, microsecond=0)


class SuggestQuerySerializer(serializers.Serializer):
    q = serializers.CharField(min_length=3, max_length=200)
    at = serializers.RegexField(
        r"^\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*$", required=False,
        error_messages={"invalid": "Use at=lat,lng."},
    )
    limit = serializers.IntegerField(required=False, min_value=1, max_value=10, default=5)

    def validate_at(self, value: str):
        lat, lng = (float(v) for v in value.split(","))
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise serializers.ValidationError("lat must be in [-90, 90] and lng in [-180, 180].")
        return (lat, lng)


class HeatmapQuerySerializer(serializers.Serializer):
    hours = serializers.RegexField(
        r"^\s*\d{1,2}\s*-\s*\d{1,2}\s*$", required=False, default="0-48",
        error_messages={"invalid": "Use hours=FROM-TO, for example 0-48."},
    )
    variables = serializers.CharField(required=False, default="risk,wind_mph,rain_in_hr_x100,snow_in_hr_x100")

    def validate_hours(self, value: str) -> tuple[int, int]:
        lo, hi = (int(v) for v in value.split("-"))
        top = settings.HEATMAP["HOURS"]
        if not 0 <= lo <= hi <= top:
            raise serializers.ValidationError(f"Hours must satisfy 0 <= FROM <= TO <= {top}.")
        return lo, hi

    def validate_variables(self, value: str) -> tuple[str, ...]:
        from .services.heatmap import VARIABLES

        names = tuple(dict.fromkeys(v.strip() for v in value.split(",") if v.strip()))
        unknown = [n for n in names if n not in VARIABLES]
        if not names or unknown:
            raise serializers.ValidationError(f"Choose from: {', '.join(VARIABLES)}.")
        return names
