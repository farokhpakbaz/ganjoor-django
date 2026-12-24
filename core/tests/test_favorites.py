from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TransactionTestCase
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import (
    GanjoorFavorite,
    GanjoorPoem,
)
from core.services import toggle_favorite

from .fixtures import CoreFixtureMixin

User = get_user_model()


class FavoriteTests(CoreFixtureMixin, APITestCase):
    def setUp(self):
        self.create_poetry_fixture()
        self.user = User.objects.create_user(username="reader")
        self.client.force_authenticate(self.user)

    def test_favorite_follows_verse_and_preserves_api_filter(self):
        url = "/api/favorites/"
        payload = {"poem": self.poem.pk, "verse": self.verse.pk}
        response = self.client.post(url, payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["poem"], self.poem.pk)
        self.assertEqual(self.client.post(url, payload).status_code, 400)
        other = GanjoorPoem.objects.create(
            category=self.category, title="Other", url="other"
        )
        self.verse.poem = other
        self.verse.save()
        self.assertEqual(self.client.post(url + "toggle/", payload).status_code, 400)
        self.assertEqual(self.client.get(url, {"poem": self.poem.pk}).data["count"], 0)
        result = self.client.get(url, {"poem": other.pk}).data["results"][0]
        self.assertEqual(result["poem"], other.pk)

    def test_toggle_adds_then_removes_favorite(self):
        payload = {"poem": self.poem.pk, "verse": self.verse.pk}
        added = self.client.post("/api/favorites/toggle/", payload)
        removed = self.client.post("/api/favorites/toggle/", payload)

        self.assertEqual(added.status_code, status.HTTP_201_CREATED)
        self.assertEqual(removed.status_code, status.HTTP_200_OK)
        self.assertFalse(GanjoorFavorite.objects.filter(user=self.user).exists())

    def test_partial_update_does_not_require_relationship_fields(self):
        favorite = GanjoorFavorite.objects.create(user=self.user, verse=self.verse)
        response = self.client.patch(f"/api/favorites/{favorite.pk}/", {})
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class ConcurrentFavoriteTests(CoreFixtureMixin, TransactionTestCase):
    @skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
    def test_simultaneous_toggles_preserve_parity(self):
        self.create_poetry_fixture()
        user = User.objects.create_user(username="concurrent-reader")
        barrier = Barrier(4, timeout=10)

        def toggle():
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                barrier.wait()
                return toggle_favorite(user, self.verse) is not None
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=4) as workers:
            futures = [workers.submit(toggle) for _ in range(4)]
            self.assertEqual(sum(f.result(timeout=15) for f in futures), 2)
        self.assertFalse(GanjoorFavorite.objects.filter(user=user).exists())
