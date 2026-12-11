"""Shared HTTP client: timeouts, bounded retries with jittered backoff.

Retries only on connection errors, timeouts, 429 and 5xx. Honours a short
Retry-After. API keys are never logged.
"""

from __future__ import annotations

import logging
import random
import time
from typing import Any

import requests
from django.conf import settings

from .base import ProviderError, ProviderRateLimited

log = logging.getLogger(__name__)

_session = requests.Session()
_session.headers.update({"User-Agent": "weather-truck-routing/1.0", "Accept": "application/json"})

MAX_RETRY_AFTER_S = 5.0
_SECRET_PARAMS = {"apikey", "apiKey", "key"}


def get_json(provider: str, url: str, params: dict[str, Any]) -> Any:
    retries = max(0, int(settings.HTTP_RETRIES))
    timeout = float(settings.HTTP_TIMEOUT_S)
    backoff = float(settings.HTTP_BACKOFF_S)
    last_error: ProviderError | None = None

    for attempt in range(retries + 1):
        try:
            resp = _session.get(url, params=params, timeout=timeout)
        except requests.RequestException as exc:
            last_error = ProviderError(provider, f"network error: {type(exc).__name__}")
            log.warning("%s request failed (attempt %d): %s", provider, attempt + 1, type(exc).__name__)
        else:
            if resp.status_code == 429:
                last_error = ProviderRateLimited(provider, "rate limited", status=429)
                wait = _retry_after(resp)
            elif resp.status_code >= 500:
                last_error = ProviderError(provider, f"HTTP {resp.status_code}", status=resp.status_code)
                wait = None
            elif resp.status_code >= 400:
                # Client errors are not retried: the request itself is wrong
                # (bad key, bad parameter). Surface a short reason.
                raise ProviderError(
                    provider, f"HTTP {resp.status_code}: {_reason(resp)}", status=resp.status_code
                )
            else:
                try:
                    return resp.json()
                except ValueError as exc:
                    raise ProviderError(provider, "invalid JSON response") from exc
            log.warning(
                "%s returned HTTP %s (attempt %d) for %s",
                provider, resp.status_code, attempt + 1, _safe_params(params),
            )
            if attempt < retries:
                time.sleep(wait if wait is not None else _jitter(backoff, attempt))
            continue
        if attempt < retries:
            time.sleep(_jitter(backoff, attempt))

    assert last_error is not None
    raise last_error


def _jitter(base: float, attempt: int) -> float:
    return base * (2**attempt) * (0.5 + random.random() / 2)


def _retry_after(resp: requests.Response) -> float | None:
    raw = resp.headers.get("Retry-After")
    try:
        return min(MAX_RETRY_AFTER_S, max(0.0, float(raw))) if raw else None
    except ValueError:
        return None


def _reason(resp: requests.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return resp.reason or "error"
    if isinstance(body, dict):
        for key in ("title", "message", "reason", "error_description", "error"):
            val = body.get(key)
            if isinstance(val, str):
                return val[:200]
            if isinstance(val, dict) and isinstance(val.get("description"), str):
                return val["description"][:200]
    return resp.reason or "error"


def _safe_params(params: dict[str, Any]) -> dict[str, Any]:
    return {k: ("***" if k in _SECRET_PARAMS else v) for k, v in params.items()}
