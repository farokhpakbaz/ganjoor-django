"""
ASGI config for ganjoor project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ganjoor.settings")

if os.environ.get("OTEL_ENABLED", "False").lower() in {"1", "true", "yes"}:
    from ganjoor.tracing import init_telemetry

    init_telemetry()

application = get_asgi_application()
