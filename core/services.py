from django.db import transaction

from .models import GanjoorCategory, GanjoorFavorite


def get_breadcrumbs(category):
    """Return a cycle-safe category breadcrumb trail."""
    crumbs = []
    current = category
    visited = set()

    while current and current.pk not in visited:
        visited.add(current.pk)
        crumbs.insert(0, current)
        try:
            current = current.parent
        except GanjoorCategory.DoesNotExist:
            # Imported archives can contain a dangling legacy parent reference.
            # Keep the valid trail instead of failing the entire reading page.
            break

    return crumbs


@transaction.atomic
def toggle_favorite(user, verse):
    """Serialize toggles even when there is no favorite row to lock yet."""
    user.__class__.objects.select_for_update().get(pk=user.pk)
    favorite, created = GanjoorFavorite.objects.get_or_create(user=user, verse=verse)
    if created:
        return favorite
    favorite.delete()
    return None
