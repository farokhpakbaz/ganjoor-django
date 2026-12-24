from django.db import migrations, models


def audit_favorites(apps, schema_editor):
    Favorite = apps.get_model("core", "GanjoorFavorite")
    invalid = Favorite.objects.using(schema_editor.connection.alias).exclude(
        poem_id=models.F("verse__poem_id")
    )
    sample = list(invalid.values_list("pk", flat=True)[:10])
    if sample:
        raise RuntimeError(
            f"Fix favorites whose poem differs from their verse before migrating. Example IDs: {sample}"
        )


def restore_poems(apps, schema_editor):
    Favorite = apps.get_model("core", "GanjoorFavorite")
    Verse = apps.get_model("core", "GanjoorVerse")
    verse = Verse.objects.filter(pk=models.OuterRef("verse_id"))
    Favorite.objects.using(schema_editor.connection.alias).update(
        poem_id=models.Subquery(verse.values("poem_id"))
    )
    # Flush deferred FK checks before the following PostgreSQL ALTER TABLE.
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")


class Migration(migrations.Migration):
    dependencies = [("core", "0007_alter_ganjoorfavorite_options_and_more")]
    operations = [
        migrations.RunPython(audit_favorites, migrations.RunPython.noop),
        migrations.AddConstraint(
            "ganjoorfavorite",
            models.UniqueConstraint(
                fields=["user", "verse"], name="unique_user_verse_fav"
            ),
        ),
        migrations.RemoveConstraint("ganjoorfavorite", "unique_user_poem_verse_fav"),
        migrations.AlterField(
            "ganjoorfavorite",
            "poem",
            models.ForeignKey(
                to="core.ganjoorpoem",
                on_delete=models.CASCADE,
                related_name="favorites",
                null=True,
                verbose_name="Poem",
            ),
        ),
        migrations.RunPython(migrations.RunPython.noop, restore_poems),
        migrations.RemoveField("ganjoorfavorite", "poem"),
    ]
