from django.db import migrations

INDEXES = ("ganjoor_poem", "ganjoor_verse")


def install(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    for table in INDEXES:
        # Concurrent builds can leave an invalid index after interruption.
        schema_editor.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {table}_search_trgm")
        schema_editor.execute(
            f"CREATE INDEX CONCURRENTLY {table}_search_trgm ON {table} USING gin (search_text gin_trgm_ops)"
        )
        schema_editor.execute(f"ANALYZE {table}")


def uninstall(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    for table in INDEXES:
        schema_editor.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {table}_search_trgm")


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("core", "0009_search_keys")]
    operations = [migrations.RunPython(install, uninstall)]
