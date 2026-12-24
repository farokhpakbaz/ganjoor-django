from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Ganjoor Poetry"

    def ready(self):
        from django.db.backends.signals import connection_created

        connection_created.connect(register_search_key)


def register_search_key(sender, connection, **kwargs):
    if connection.vendor == "sqlite":
        from .search import search_key

        connection.connection.create_function(
            "ganjoor_search_key", 1, search_key, deterministic=True
        )
