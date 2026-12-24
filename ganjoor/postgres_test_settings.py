"""Opt-in PostgreSQL tests; use a disposable server, not the application DB."""

import os

from .test_settings import *  # noqa: F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": "127.0.0.1",
        "PORT": os.environ["GANJOOR_TEST_PORT"],
        "USER": os.environ.get("GANJOOR_TEST_USER", "postgres"),
        "PASSWORD": os.environ["GANJOOR_TEST_PASSWORD"],
        "NAME": "ganjoor_bench",
    }
}
