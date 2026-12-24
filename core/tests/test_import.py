from io import StringIO
from tempfile import NamedTemporaryFile

from django.test import TestCase

from core.management.commands.import_ganjoor import Command
from core.models import GanjoorCategory, GanjoorPoet


class CategoryImportTests(TestCase):
    def test_invalid_edges_are_logged_without_losing_valid_categories(self):
        first = GanjoorPoet.objects.create(name="First")
        second = GanjoorPoet.objects.create(name="Second")
        with NamedTemporaryFile(mode="w", encoding="utf-8") as archive:
            archive.write(
                "Id,PoetId,ParentId,Title\n"
                f"10,{first.pk},11,Child\n"
                f"11,{first.pk},10,Cycle\n"
                f"12,{second.pk},11,Wrong poet\n"
                f"13,{first.pk},13,Self\n"
                f"14,{first.pk},99,Missing\n"
            )
            archive.flush()
            with self.assertLogs(
                "core.management.commands.import_ganjoor", level="WARNING"
            ) as logs:
                Command(stdout=StringIO()).import_categories(archive.name, batch_size=2)
        self.assertEqual(len(logs.records), 4)
        self.assertEqual(
            dict(GanjoorCategory.objects.values_list("pk", "parent_id")),
            {10: 11, 11: None, 12: None, 13: None, 14: None},
        )
