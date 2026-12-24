from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import (
    GanjoorAudioSync,
    GanjoorPoem,
    GanjoorPoemAudio,
)

from .fixtures import CoreFixtureMixin

User = get_user_model()


class CanonicalContentPermissionTests(APITestCase):
    endpoint = "/api/poets/"

    def setUp(self):
        self.user = User.objects.create_user(username="reader", password="password")
        self.staff = User.objects.create_user(
            username="editor", password="password", is_staff=True
        )

    def test_public_can_read(self):
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_regular_user_cannot_write(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(self.endpoint, {"name": "Saadi"})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_user_can_write(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post(self.endpoint, {"name": "Saadi"})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class AuthenticationTests(APITestCase):
    def test_jwt_token_endpoint(self):
        User.objects.create_user(username="reader", password="correct-password")
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "reader", "password": "correct-password"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)


class AudioSyncTests(CoreFixtureMixin, APITestCase):
    def setUp(self):
        self.create_poetry_fixture()
        self.staff = User.objects.create_user(username="editor", is_staff=True)
        self.client.force_authenticate(self.staff)
        self.audio = GanjoorPoemAudio.objects.create(
            poem=self.poem,
            file="poem_audios/test.mp3",
            download_url="https://example.com/test.mp3",
            sync_guid="test-guid",
            file_checksum="checksum",
        )
        self.sync = GanjoorAudioSync.objects.create(
            poem=self.poem,
            audio=self.audio,
            verse_order=self.verse.order,
            millisec=100,
        )

    def test_partial_update_uses_existing_relationship_fields(self):
        response = self.client.patch(
            f"/api/audio-syncs/{self.sync.pk}/", {"millisec": 200}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.sync.refresh_from_db()
        self.assertEqual(self.sync.millisec, 200)


class PoemNavigationApiTests(CoreFixtureMixin, APITestCase):
    def setUp(self):
        self.create_poetry_fixture()
        self.middle_poem = GanjoorPoem.objects.create(
            category=self.category, title="Second Poem", url="poem-2"
        )
        self.last_poem = GanjoorPoem.objects.create(
            category=self.category, title="Third Poem", url="poem-3"
        )

    def test_detail_includes_adjacent_poems_from_the_same_collection(self):
        response = self.client.get(f"/api/poems/{self.middle_poem.pk}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["previous_poem"]["id"], self.poem.pk)
        self.assertEqual(response.data["next_poem"]["id"], self.last_poem.pk)
