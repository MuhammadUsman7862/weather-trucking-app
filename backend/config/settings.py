"""Django settings for the Weather-Aware Truck Routing API.

Every deploy-specific value comes from the environment (or a local ``.env``).
See ``.env.example`` for the full list with defaults.
"""

from __future__ import annotations

from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .env import (
    env_bool,
    env_choice,
    env_float,
    env_int,
    env_list,
    env_str,
    load_dotenv,
)

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# --- Core -----------------------------------------------------------------

DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = env_str("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"
    else:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY is required when DJANGO_DEBUG is false."
        )

ALLOWED_HOSTS = env_list(
    "DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"] if DEBUG else []
)
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [])

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "routing",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    }
]

# The API is stateless: no models, no sessions, no auth tables. SQLite only
# exists so Django's management commands have somewhere to point.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

CACHE_URL = env_str("REDIS_URL")
if CACHE_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": CACHE_URL,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "truck-routing",
            # Plans (~90 KB) and heatmaps (~200 KB) live here: bound the memory.
            "OPTIONS": {"MAX_ENTRIES": env_int("LOCMEM_CACHE_MAX_ENTRIES", 1000)},
        }
    }

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# The API only takes small JSON bodies; refuse anything larger early.
DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 200

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)
    SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 0)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", False)

# --- CORS -----------------------------------------------------------------
# Comma-separated list of frontend origins, e.g. "https://app.example.com".
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    ["http://localhost:5173", "http://127.0.0.1:5173"] if DEBUG else [],
)
CORS_ALLOW_ALL_ORIGINS = env_bool("CORS_ALLOW_ALL_ORIGINS", False)
CORS_URLS_REGEX = r"^/api/.*$"

# --- Django REST framework -----------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "routing.errors.api_exception_handler",
    # Rate limits key on the client IP. DRF's default (None) trusts the whole
    # X-Forwarded-For header, so any client could dodge the limit by sending a
    # fake one. Set this to the number of proxies in front of the app (e.g. 1
    # behind a single load balancer); 0 uses the socket address only.
    "NUM_PROXIES": env_int("TRUSTED_PROXY_COUNT", 0),
    "DEFAULT_THROTTLE_RATES": {
        "plan": env_str("PLAN_RATE_LIMIT", "30/hour"),
        "places": env_str("PLACES_RATE_LIMIT", "600/hour"),
        "heatmap": env_str("HEATMAP_RATE_LIMIT", "120/hour"),
    },
}

# --- Providers ------------------------------------------------------------

HERE_API_KEY = env_str("HERE_API_KEY")
TOMTOM_API_KEY = env_str("TOMTOM_API_KEY")

# auto: HERE if its key is set, then TomTom if its key is set.
ROUTING_PROVIDER = env_choice(
    "ROUTING_PROVIDER", "auto", {"auto", "here", "tomtom", "mock"}
)
GEOCODING_PROVIDER = env_choice(
    "GEOCODING_PROVIDER", "auto", {"auto", "here", "tomtom", "mock"}
)
WEATHER_PROVIDER = env_choice("WEATHER_PROVIDER", "open_meteo", {"open_meteo", "mock"})

# When a live provider is missing a key, rate-limited or down, fall back to
# deterministic simulated data (flagged in the response) instead of failing.
# On by default for local development, off by default in production.
ALLOW_MOCK_FALLBACK = env_bool("ALLOW_MOCK_FALLBACK", DEBUG)
# Simulated weather: "storm" (a drifting storm over the central US) or "calm".
MOCK_WEATHER_SCENARIO = env_choice("MOCK_WEATHER_SCENARIO", "storm", {"storm", "calm"})

OPEN_METEO_URL = env_str("OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast")
OPEN_METEO_API_KEY = env_str("OPEN_METEO_API_KEY")  # only for the paid tier

HTTP_TIMEOUT_S = env_float("HTTP_TIMEOUT_S", 10.0)
HTTP_RETRIES = env_int("HTTP_RETRIES", 2)
HTTP_BACKOFF_S = env_float("HTTP_BACKOFF_S", 0.5)

# --- Business-rule knobs (assumptions from the design doc) -----------------

TRIP_RULES = {
    # Gross weight sent to the truck router = load + tare.
    "TARE_WEIGHT_LB": env_int("TARE_WEIGHT_LB", 35_000),
    "MAX_LOAD_WEIGHT_LB": env_int("MAX_LOAD_WEIGHT_LB", 80_000),
    # True: any No Travel mile ranks a route below every route without one.
    # False: No Travel miles are counted as Severe miles for ranking.
    "NO_TRAVEL_RANKS_LAST": env_bool("NO_TRAVEL_RANKS_LAST", True),
    "DETOUR_MAX_LENGTH_RATIO": env_float("DETOUR_MAX_LENGTH_RATIO", 1.4),
    "DETOUR_MAX_DURATION_RATIO": env_float("DETOUR_MAX_DURATION_RATIO", 1.5),
    "ROUTE_MAX_OVERLAP": env_float("ROUTE_MAX_OVERLAP", 0.80),
    "DEPARTURE_PAST_GRACE_MIN": env_int("DEPARTURE_PAST_GRACE_MIN", 15),
    "DEPARTURE_MAX_DAYS_AHEAD": env_int("DEPARTURE_MAX_DAYS_AHEAD", 7),
    "WEATHER_GRID_DEG": env_float("WEATHER_GRID_DEG", 0.05),
    "MIN_WEATHER_COVERAGE": env_float("MIN_WEATHER_COVERAGE", 0.9),
}

HEATMAP = {
    "HOURS": 48,  # frames 0..48 from the departure hour
    "BUFFER_MI": env_float("HEATMAP_BUFFER_MI", 25.0),
    "CELL_DEG": env_float("HEATMAP_CELL_DEG", 0.25),
    "MAX_POINTS": env_int("HEATMAP_MAX_POINTS", 400),
}

CACHE_TTLS = {
    "geocode": env_int("CACHE_TTL_GEOCODE_S", 30 * 24 * 3600),
    "route": env_int("CACHE_TTL_ROUTE_S", 15 * 60),
    "weather": env_int("CACHE_TTL_WEATHER_S", 30 * 60),
    "plan": env_int("CACHE_TTL_PLAN_S", 24 * 3600),
    "heatmap": env_int("CACHE_TTL_HEATMAP_S", 30 * 60),
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env_str("LOG_LEVEL", "INFO")},
}
