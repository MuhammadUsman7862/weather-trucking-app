"""One error envelope for every API failure.

    {"error": {"code": "...", "message": "...", "field": "...", "details": {...}}}

``field`` and ``details`` appear only when they apply.
"""

from __future__ import annotations

import logging
from typing import Any

from django.core.exceptions import RequestDataTooBig, TooManyFieldsSent
from django.http import JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response

log = logging.getLogger(__name__)


class ApiError(Exception):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "bad_request"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        field: str | None = None,
        details: dict[str, Any] | None = None,
        status_code: int | None = None,
    ):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.field = field
        self.details = details

    def payload(self) -> dict:
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.field:
            body["field"] = self.field
        if self.details:
            body["details"] = self.details
        return {"error": body}


class ValidationFailed(ApiError):
    status_code = 400
    code = "validation_error"


class Unprocessable(ApiError):
    """Valid input that cannot be served (no geocode match, no route...)."""

    status_code = 422


class UpstreamFailed(ApiError):
    status_code = 502
    code = "provider_error"


class ServiceNotConfigured(ApiError):
    status_code = 503
    code = "provider_not_configured"


def error_response(err: ApiError) -> Response:
    return Response(err.payload(), status=err.status_code)


def api_exception_handler(exc: Exception, context: dict) -> Response | None:
    if isinstance(exc, ApiError):
        return error_response(exc)
    if isinstance(exc, exceptions.ValidationError):
        field, message = _first_validation_message(exc.detail)
        return error_response(
            ValidationFailed(message, field=field, details={"fields": exc.detail})
        )
    if isinstance(exc, exceptions.Throttled):
        wait = int(exc.wait) if exc.wait is not None else None
        resp = error_response(
            ApiError(
                "Too many requests. Try again later.",
                code="rate_limited",
                status_code=429,
                details={"retry_after_s": wait} if wait is not None else None,
            )
        )
        if wait is not None:
            resp["Retry-After"] = str(wait)
        return resp
    if isinstance(exc, (RequestDataTooBig, TooManyFieldsSent)):
        return error_response(
            ApiError("Request body is too large.", code="payload_too_large", status_code=413)
        )
    if isinstance(exc, exceptions.ParseError):
        return error_response(ValidationFailed("Request body is not valid JSON.", code="invalid_json"))
    if isinstance(exc, exceptions.UnsupportedMediaType):
        return error_response(
            ApiError("Send the request body as application/json.", code="unsupported_media_type", status_code=415)
        )
    if isinstance(exc, exceptions.MethodNotAllowed):
        return error_response(ApiError(str(exc.detail), code="method_not_allowed", status_code=405))
    if isinstance(exc, exceptions.NotFound):
        return error_response(ApiError(str(exc.detail), code="not_found", status_code=404))
    if isinstance(exc, exceptions.APIException):
        return error_response(
            ApiError(str(exc.detail), code=exc.default_code, status_code=exc.status_code)
        )
    log.exception("Unhandled error in %s", context.get("view"))
    return error_response(
        ApiError("Something went wrong on our side.", code="internal_error", status_code=500)
    )


def _first_validation_message(detail: Any, prefix: str = "") -> tuple[str | None, str]:
    if isinstance(detail, dict):
        for key, value in detail.items():
            name = key if key != "non_field_errors" else ""
            path = f"{prefix}.{name}" if prefix and name else (name or prefix)
            return _first_validation_message(value, path)
    if isinstance(detail, list) and detail:
        return _first_validation_message(detail[0], prefix)
    return (prefix or None), str(detail)


def json_404(request, exception=None):
    return JsonResponse(
        {"error": {"code": "not_found", "message": f"No endpoint at {request.path}"}}, status=404
    )


def json_500(request):
    return JsonResponse(
        {"error": {"code": "internal_error", "message": "Something went wrong on our side."}},
        status=500,
    )
