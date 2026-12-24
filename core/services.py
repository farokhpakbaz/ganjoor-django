from django.db import connection, transaction

from .models import GanjoorFavorite


def get_breadcrumbs(category):
    """Return a cycle-safe category breadcrumb trail."""
    if not category.parent_id:
        return [category]
    parents = category.ancestor_map()
    parents.pop(category.pk, None)
    crumbs = [category]
    while (parent := parents.pop(crumbs[-1].parent_id, None)) is not None:
        crumbs.append(parent)
    return crumbs[::-1]


def subtree_counts(ids):
    """Count each reachable poem once per requested root, including cyclic archives."""
    if not ids:
        return {}
    placeholders = ", ".join(["%s"] * len(ids))
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            WITH RECURSIVE tree(root, id) AS (
                SELECT id, id FROM ganjoor_category WHERE id IN ({placeholders})
                UNION
                SELECT t.root, c.id FROM tree t JOIN ganjoor_category c ON c.parent_id = t.id
            )
            SELECT tree.root, COUNT(p.id) FROM tree
            LEFT JOIN ganjoor_poem p ON p.category_id = tree.id GROUP BY tree.root
        """,
            ids,
        )
        return dict(cursor.fetchall())


@transaction.atomic
def toggle_favorite(user, verse):
    """Serialize toggles even when there is no favorite row to lock yet."""
    user.__class__.objects.select_for_update().get(pk=user.pk)
    favorite, created = GanjoorFavorite.objects.get_or_create(user=user, verse=verse)
    if created:
        return favorite
    favorite.delete()
    return None
