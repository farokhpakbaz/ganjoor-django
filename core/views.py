from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import cache_page

from .models import (
    GanjoorCategory,
    GanjoorPoem,
    GanjoorPoet,
    VersePosition,
)
from .services import get_breadcrumbs


def health(request):
    """Return a lightweight liveness response without querying the database."""
    return JsonResponse({"status": "ok"})


# -------------------
# Regular Django Views
# -------------------
@cache_page(60 * 15)  # Cache for 15 minutes
def home(request):
    """Display a searchable, paginated poet catalogue."""
    query = request.GET.get("q", "").strip()
    selected_century = request.GET.get("century", "")
    valid_centuries = dict(GanjoorPoet.CENTURY_CHOICES)

    poets = GanjoorPoet.objects.annotate(
        poems_count=Count("categories__poems", distinct=True)
    ).order_by("name")
    if query:
        poets = poets.filter(name__icontains=query)
    if selected_century in valid_centuries:
        poets = poets.filter(century=selected_century)
    else:
        selected_century = ""

    context = {
        "page_obj": Paginator(poets, 24).get_page(request.GET.get("page")),
        "query": query,
        "selected_century": selected_century,
        "century_choices": GanjoorPoet.CENTURY_CHOICES,
        "poets_total": GanjoorPoet.objects.count(),
        "poems_total": GanjoorPoem.objects.count(),
    }
    return render(request, "core/home.html", context)


def poet_detail(request, pk):
    """Display a poet with top-level collections and a paginated poem list."""
    poet = get_object_or_404(
        GanjoorPoet.objects.annotate(
            categories_count=Count("categories", distinct=True),
            poems_count=Count("categories__poems", distinct=True),
        ),
        pk=pk,
    )

    # Get top-level categories with poem counts
    categories = (
        poet.categories.filter(parent=None)
        .prefetch_related("children")
        .annotate(poems_count=Count("poems"))
        .order_by("title")
    )

    poems = (
        GanjoorPoem.objects.select_related("category__poet")
        .filter(category__poet=poet)
        .annotate(verses_count=Count("verses"))
        .order_by("title")
    )

    context = {
        "poet": poet,
        "categories": categories,
        "page_obj": Paginator(poems, 30).get_page(request.GET.get("page")),
    }

    return render(request, "core/poet_detail.html", context)


def category_detail(request, pk):
    """Display one collection, its child collections, and direct poems."""
    category = get_object_or_404(
        GanjoorCategory.objects.select_related("poet", "parent"), pk=pk
    )

    poems = category.poems.annotate(verses_count=Count("verses")).order_by("title")

    # Get subcategories with poem counts
    subcategories = category.children.annotate(poems_count=Count("poems")).order_by(
        "title"
    )

    breadcrumbs = get_breadcrumbs(category)

    context = {
        "category": category,
        "page_obj": Paginator(poems, 30).get_page(request.GET.get("page")),
        "subcategories": subcategories,
        "breadcrumbs": breadcrumbs,
    }

    return render(request, "core/category_detail.html", context)


def poem_detail(request, pk):
    """Display a poem in a reading-focused layout."""
    poem = get_object_or_404(
        GanjoorPoem.objects.select_related("category__poet"), pk=pk
    )

    verses = list(poem.verses.all().order_by("order", "position"))
    verse_rows = []
    index = 0
    while index < len(verses):
        verse = verses[index]
        next_verse = verses[index + 1] if index + 1 < len(verses) else None
        if (
            verse.position == VersePosition.RIGHT
            and next_verse
            and next_verse.position == VersePosition.LEFT
        ):
            verse_rows.append({"kind": "couplet", "first": verse, "second": next_verse})
            index += 2
            continue
        kind = {
            VersePosition.COMMENT: "comment",
            VersePosition.PARAGRAPH: "paragraph",
        }.get(verse.position, "single")
        verse_rows.append({"kind": kind, "first": verse})
        index += 1

    breadcrumbs = get_breadcrumbs(poem.category)

    audios = poem.audios.filter(is_uploaded=True)

    context = {
        "poem": poem,
        "verse_rows": verse_rows,
        "verse_count": len(verses),
        "breadcrumbs": breadcrumbs,
        "audios": audios,
    }

    return render(request, "core/poem_detail.html", context)


@login_required
def favorites(request):
    """Display the signed-in user's saved verses."""
    favs = request.user.ganjoor_favorites.select_related(
        "verse__poem__category__poet"
    ).order_by("-created_at")

    return render(request, "core/favorites.html", {"favorites": favs})


def search(request):
    """Search poem titles and verse text, optionally within one poet."""
    query = request.GET.get("q", "").strip()
    poet_id = request.GET.get("poet")

    poems = GanjoorPoem.objects.none()

    selected_poet_id = None
    if poet_id:
        try:
            selected_poet_id = int(poet_id)
        except (ValueError, TypeError):
            poet_id = None

    if query:
        poems = (
            GanjoorPoem.objects.search(query, selected_poet_id)
            .select_related("category__poet")
            .annotate(verses_count=Count("verses"))
        )

    poets = GanjoorPoet.objects.all().order_by("name")
    page_obj = Paginator(poems, 30).get_page(request.GET.get("page"))

    context = {
        "poems": poems,
        "page_obj": page_obj,
        "query": query,
        "poets": poets,
        "selected_poet_id": selected_poet_id,
    }

    return render(request, "core/search_results.html", context)
