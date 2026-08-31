from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import (
    GanjoorAudioSync,
    GanjoorCategory,
    GanjoorFavorite,
    GanjoorPoem,
    GanjoorPoemAudio,
    GanjoorPoet,
    GanjoorVerse,
)
from .views import get_breadcrumbs

User = get_user_model()


class CoreFixtureMixin:
    def create_poetry_fixture(self):
        self.poet = GanjoorPoet.objects.create(name="Hafez")
        self.category = GanjoorCategory.objects.create(poet=self.poet, title="Ghazals")
        self.poem = GanjoorPoem.objects.create(
            category=self.category, title="First Poem", url="poem-1"
        )
        self.verse = GanjoorVerse.objects.create(
            poem=self.poem, order=1, position=0, text="A verse"
        )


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


class PublicViewTests(CoreFixtureMixin, TestCase):
    def setUp(self):
        self.create_poetry_fixture()

    def test_health_endpoint(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_invalid_poet_search_filter_does_not_crash(self):
        response = self.client.get(
            reverse("core:search"), {"q": "verse", "poet": "bad"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.context["selected_poet_id"])

    def test_public_pages_use_the_new_local_design_system(self):
        response = self.client.get(reverse("core:home"))

        self.assertContains(response, 'class="home-hero site-shell"')
        self.assertContains(response, "core/css/custom.css")
        self.assertNotContains(response, "bootstrap")
        self.assertNotContains(response, "font-awesome")

    def test_poem_view_pairs_adjacent_hemistiches(self):
        second = GanjoorVerse.objects.create(
            poem=self.poem, order=2, position=1, text="Second hemistich"
        )

        response = self.client.get(reverse("core:poem_detail", args=[self.poem.pk]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        row = response.context["verse_rows"][0]
        self.assertEqual(row["kind"], "couplet")
        self.assertEqual(row["first"], self.verse)
        self.assertEqual(row["second"], second)

    def test_breadcrumbs_tolerate_a_missing_legacy_parent(self):
        category = GanjoorCategory(
            pk=self.category.pk,
            poet=self.poet,
            title=self.category.title,
            parent_id=999_999,
        )

        self.assertEqual(get_breadcrumbs(category), [category])


class AdminExperienceTests(CoreFixtureMixin, TestCase):
    def setUp(self):
        self.create_poetry_fixture()
        self.admin_user = User.objects.create_superuser(
            username="administrator", email="admin@example.com", password="password"
        )
        self.client.force_login(self.admin_user)

    def test_admin_dashboard_uses_ganjoor_branding(self):
        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertContains(response, "core/css/admin.css")
        self.assertContains(response, "ganjoor-admin-brand")

    def test_primary_admin_changelists_render(self):
        for name in (
            "core_ganjoorpoet_changelist",
            "core_ganjoorcategory_changelist",
            "core_ganjoorpoem_changelist",
            "core_ganjoorverse_changelist",
        ):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"admin:{name}"))
                self.assertEqual(response.status_code, status.HTTP_200_OK)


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


class CategoryValidationTests(CoreFixtureMixin, APITestCase):
    def setUp(self):
        self.create_poetry_fixture()
        self.staff = User.objects.create_user(username="editor", is_staff=True)
        self.client.force_authenticate(self.staff)

    def test_category_cycle_is_rejected(self):
        child = GanjoorCategory.objects.create(
            poet=self.poet, title="Child", parent=self.category
        )
        response = self.client.patch(
            f"/api/categories/{self.category.pk}/", {"parent": child.pk}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cross_poet_parent_is_rejected(self):
        other_poet = GanjoorPoet.objects.create(name="Saadi")
        other_category = GanjoorCategory.objects.create(poet=other_poet, title="Other")
        response = self.client.patch(
            f"/api/categories/{self.category.pk}/", {"parent": other_category.pk}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_existing_cycle_does_not_recurse_forever_during_serialization(self):
        child = GanjoorCategory.objects.create(
            poet=self.poet, title="Child", parent=self.category
        )
        GanjoorCategory.objects.filter(pk=self.category.pk).update(parent=child)

        response = self.client.get("/api/categories/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class FavoriteTests(CoreFixtureMixin, APITestCase):
    def setUp(self):
        self.create_poetry_fixture()
        self.user = User.objects.create_user(username="reader")
        self.client.force_authenticate(self.user)

    def test_toggle_adds_then_removes_favorite(self):
        payload = {"poem": self.poem.pk, "verse": self.verse.pk}
        added = self.client.post("/api/favorites/toggle/", payload)
        removed = self.client.post("/api/favorites/toggle/", payload)

        self.assertEqual(added.status_code, status.HTTP_201_CREATED)
        self.assertEqual(removed.status_code, status.HTTP_200_OK)
        self.assertFalse(GanjoorFavorite.objects.filter(user=self.user).exists())

    def test_partial_update_does_not_require_relationship_fields(self):
        favorite = GanjoorFavorite.objects.create(
            user=self.user, poem=self.poem, verse=self.verse
        )
        response = self.client.patch(f"/api/favorites/{favorite.pk}/", {})
        self.assertEqual(response.status_code, status.HTTP_200_OK)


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


class ApiSearchTests(CoreFixtureMixin, APITestCase):
    def setUp(self):
        self.create_poetry_fixture()

    def test_invalid_poet_filter_returns_validation_error(self):
        response = self.client.get("/api/poems/search/", {"q": "verse", "poet": "bad"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_search_uses_lightweight_results(self):
        response = self.client.get("/api/poems/search/", {"q": "verse"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        result = response.data["results"][0]
        self.assertIn("verses_count", result)
        self.assertNotIn("verses", result)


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
