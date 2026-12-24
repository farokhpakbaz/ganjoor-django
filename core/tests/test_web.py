from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status

from core.models import (
    GanjoorCategory,
    GanjoorVerse,
)
from core.services import get_breadcrumbs

from .fixtures import CoreFixtureMixin

User = get_user_model()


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
