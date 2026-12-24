from django.test import TestCase

from .fixtures import CoreFixtureMixin


class ModelStringTests(CoreFixtureMixin, TestCase):
    def setUp(self):
        self.create_poetry_fixture()

    def test_poet_string(self):
        self.assertEqual(str(self.poet), "Hafez")

    def test_category_string(self):
        self.assertEqual(str(self.category), "Ghazals")

    def test_poem_string(self):
        self.assertEqual(str(self.poem), "First Poem")

    def test_verse_string(self):
        self.assertIn("First Poem", str(self.verse))
