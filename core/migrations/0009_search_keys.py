from django.db import migrations, models
from core.search import SearchKey


# Freeze normalization here: changing it requires regenerating stored keys.
IGNORED = " \t\n\r\u00a0\u200c\u200d\u202fـٰ" + "".join(
    chr(i) for i in range(0x64B, 0x660)
)


def install(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return

    schema_editor.execute(f"""
        CREATE OR REPLACE FUNCTION ganjoor_search_key(text) RETURNS text
        LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
        'SELECT lower(translate($1, ''يىك{IGNORED}'', ''ییک''))'
    """)


def uninstall(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("DROP FUNCTION IF EXISTS ganjoor_search_key(text)")


class Migration(migrations.Migration):
    dependencies = [("core", "0008_normalize_favorites")]
    operations = [
        migrations.RunPython(install, uninstall),
        migrations.AddField(
            "ganjoorpoem",
            "search_text",
            models.GeneratedField(
                expression=SearchKey("title"),
                output_field=models.TextField(),
                db_persist=True,
            ),
        ),
        migrations.AddField(
            "ganjoorverse",
            "search_text",
            models.GeneratedField(
                expression=SearchKey("text"),
                output_field=models.TextField(),
                db_persist=True,
            ),
        ),
    ]
