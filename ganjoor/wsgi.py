"""
WSGI config for ganjoor project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ganjoor.settings")

if os.environ.get("OTEL_ENABLED", "False").lower() in {"1", "true", "yes"}:
    from ganjoor.tracing import init_telemetry

    init_telemetry()

application = get_wsgi_application()
