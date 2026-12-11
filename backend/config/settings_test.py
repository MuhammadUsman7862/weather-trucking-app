"""Settings for the test suite: offline, deterministic, no .env needed."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret")
os.environ.setdefault("DJANGO_DEBUG", "false")

from .settings import *  # noqa: E402,F401,F403

ALLOWED_HOSTS = ["testserver"]
