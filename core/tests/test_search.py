from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import (
    GanjoorPoem,
    GanjoorVerse,
)

from .fixtures import CoreFixtureMixin


class ApiSearchTests(CoreFixtureMixin, APITestCase):
    def setUp(self):
        self.create_poetry_fixture()

    def test_invalid_poet_filter_returns_validation_error(self):
        response = self.client.get("/api/poems/search/", {"q": "verse", "poet": "bad"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_search_counts_all_verses_and_breaks_title_ties_by_id(self):
        GanjoorVerse.objects.create(poem=self.poem, order=2, position=1, text="Other")
        second = GanjoorPoem.objects.create(
            category=self.category, title=self.poem.title, url="second"
        )
        GanjoorVerse.objects.create(poem=second, order=1, position=0, text="verse")
        query = {"q": "verse", "poet": self.poet.pk}
        web = self.client.get(reverse("core:search"), query).context["page_obj"]
        api = self.client.get("/api/poems/search/", query).data["results"]
        expected = [(self.poem.pk, 2), (second.pk, 1)]
        self.assertEqual([(p.pk, p.verses_count) for p in web], expected)
        self.assertEqual([(p["id"], p["verses_count"]) for p in api], expected)

    def test_search_uses_lightweight_results(self):
        response = self.client.get("/api/poems/search/", {"q": "verse"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        result = response.data["results"][0]
        self.assertIn("verses_count", result)
        self.assertNotIn("verses", result)

    def test_api_query_count_does_not_grow_per_poem(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        url = "/api/poems/search/"
        with CaptureQueriesContext(connection) as initial:
            self.client.get(url, {"q": "verse"})
        for index in range(5):
            GanjoorPoem.objects.create(
                category=self.category, title="verse", url=str(index)
            )
        with self.assertNumQueries(len(initial)):
            response = self.client.get(url, {"q": "verse"})
        self.assertEqual(response.data["count"], 6)

    def test_persian_keys_preserve_display_text(self):
        self.verse.text = "مِي‌رَوَم به كوي دوست"
        self.verse.save()
        self.poem.title = "حَافِظ شیرازی"
        self.poem.save()
        for query in ("می روم", "میروم", "کوی  دوست", "حافظ", "شيرازي"):
            with self.subTest(query=query):
                self.assertEqual(GanjoorPoem.objects.search(query).get(), self.poem)
        self.assertFalse(GanjoorPoem.objects.search("ـَ‌").exists())
        self.verse.refresh_from_db()
        self.assertEqual(self.verse.text, "مِي‌رَوَم به كوي دوست")
