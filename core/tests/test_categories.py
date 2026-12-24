from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import (
    GanjoorCategory,
    GanjoorPoet,
)

from .fixtures import CoreFixtureMixin

User = get_user_model()


class CategoryValidationTests(CoreFixtureMixin, APITestCase):
    def setUp(self):
        self.create_poetry_fixture()
        self.staff = User.objects.create_user(username="editor", is_staff=True)
        self.client.force_authenticate(self.staff)

    def test_parent_poet_change_is_rejected(self):
        GanjoorCategory.objects.create(
            poet=self.poet, title="Child", parent=self.category
        )
        other = GanjoorPoet.objects.create(name="Other")
        response = self.client.patch(
            f"/api/categories/{self.category.pk}/", {"poet": other.pk}
        )
        self.assertEqual(response.status_code, 400)
        self.category.refresh_from_db()
        self.assertEqual(self.category.poet, self.poet)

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

    def test_deep_tree_uses_bounded_queries(self):
        from core.serializers import GanjoorCategoryListSerializer
        from core.services import get_breadcrumbs

        nodes = [
            GanjoorCategory(
                id=100 + i,
                parent_id=99 + i if i else self.category.pk,
                poet=self.poet,
                title=str(i),
            )
            for i in range(1100)
        ]
        GanjoorCategory.objects.bulk_create(nodes)
        self.poem.category = nodes[-1]
        self.poem.save()
        with self.assertNumQueries(2):
            nodes[-1].clean()
        with self.assertNumQueries(1):
            trail = get_breadcrumbs(nodes[-1])
        self.assertEqual(trail, [self.category, *nodes])
        roots = GanjoorCategory.objects.filter(
            pk__in=[self.category.pk, nodes[0].pk]
        ).select_related("poet", "parent")
        with self.assertNumQueries(2):
            rows = GanjoorCategoryListSerializer(roots, many=True).data
        self.assertEqual([row["poems_count"] for row in rows], [1, 1])
