"""
Views for the Ganjoor application.

This module contains both traditional Django views for web pages
and DRF ViewSets for the REST API.
"""

import logging
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.db import transaction
from django.db.models import Q, Count
from django.http import JsonResponse
from django.core.paginator import Paginator
from django.views.decorators.cache import cache_page
from django.utils.translation import gettext_lazy as _
from rest_framework import permissions, viewsets, filters, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend

from .models import (
    GanjoorAudioSync,
    GanjoorCategory,
    GanjoorFavorite,
    GanjoorPoem,
    GanjoorPoemAudio,
    GanjoorPoet,
    GanjoorVerse,
    UserSetting,
    VersePosition,
)
from .serializers import (
    GanjoorAudioSyncSerializer,
    GanjoorCategorySerializer,
    GanjoorCategoryListSerializer,
    GanjoorFavoriteSerializer,
    GanjoorPoemAudioSerializer,
    GanjoorPoemSerializer,
    GanjoorPoemListSerializer,
    GanjoorPoetSerializer,
    GanjoorPoetListSerializer,
    GanjoorVerseSerializer,
    UserSettingSerializer,
)
from .permissions import IsStaffOrReadOnly

logger = logging.getLogger(__name__)


# -------------------
# Helper Functions
# -------------------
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
        "poem__category__poet", "verse"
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
        poems_qs = GanjoorPoem.objects.select_related("category__poet")

        if selected_poet_id is not None:
            poems_qs = poems_qs.filter(category__poet_id=selected_poet_id)

        poems = (
            poems_qs.filter(
                Q(title__icontains=query) | Q(verses__text__icontains=query)
            )
            .annotate(verses_count=Count("verses", distinct=True))
            .distinct()
            .order_by("title")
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


# -------------------
# DRF ViewSets
# -------------------
class GanjoorPoetViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing poets.

    Provides CRUD operations for poets with filtering and search.
    """

    queryset = GanjoorPoet.objects.annotate(
        categories_count=Count("categories", distinct=True),
        poems_count=Count("categories__poems", distinct=True),
    ).order_by("name")
    permission_classes = [IsStaffOrReadOnly]
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    search_fields = ["name", "description"]
    filterset_fields = ["century"]
    ordering_fields = ["name", "century", "id"]
    ordering = ["name"]

    def get_serializer_class(self):
        """Return appropriate serializer based on action."""
        if self.action == "list":
            return GanjoorPoetListSerializer
        return GanjoorPoetSerializer

    @action(detail=True, methods=["get"])
    def categories(self, request, pk=None):
        """Get all categories for a specific poet."""
        poet = self.get_object()
        categories = poet.categories.filter(parent=None).order_by("title")
        serializer = GanjoorCategoryListSerializer(
            categories, many=True, context={"request": request}
        )
        return Response(serializer.data)

    @action(detail=True, methods=["get"])
    def poems(self, request, pk=None):
        """Get all poems for a specific poet."""
        poet = self.get_object()
        poems = (
            GanjoorPoem.objects.select_related("category__poet")
            .filter(category__poet=poet)
            .order_by("title")
        )

        # Apply pagination
        page = self.paginate_queryset(poems)
        if page is not None:
            serializer = GanjoorPoemListSerializer(
                page, many=True, context={"request": request}
            )
            return self.get_paginated_response(serializer.data)

        serializer = GanjoorPoemListSerializer(
            poems, many=True, context={"request": request}
        )
        return Response(serializer.data)


class GanjoorCategoryViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing categories.

    Provides CRUD operations for categories with filtering and search.
    """

    queryset = GanjoorCategory.objects.all().select_related("poet", "parent")
    permission_classes = [IsStaffOrReadOnly]
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    search_fields = ["title"]
    filterset_fields = ["poet", "parent"]
    ordering_fields = ["title", "id"]
    ordering = ["title"]

    def get_serializer_class(self):
        """Return appropriate serializer based on action."""
        if self.action == "list":
            return GanjoorCategoryListSerializer
        return GanjoorCategorySerializer

    @action(detail=True, methods=["get"])
    def poems(self, request, pk=None):
        """Get all poems in a specific category."""
        category = self.get_object()
        poems = category.poems.select_related("category__poet").order_by("title")

        # Apply pagination
        page = self.paginate_queryset(poems)
        if page is not None:
            serializer = GanjoorPoemListSerializer(
                page, many=True, context={"request": request}
            )
            return self.get_paginated_response(serializer.data)

        serializer = GanjoorPoemListSerializer(
            poems, many=True, context={"request": request}
        )
        return Response(serializer.data)

    @action(detail=True, methods=["get"])
    def subcategories(self, request, pk=None):
        """Get all subcategories of a specific category."""
        category = self.get_object()
        subcategories = category.children.all().order_by("title")
        serializer = GanjoorCategoryListSerializer(
            subcategories, many=True, context={"request": request}
        )
        return Response(serializer.data)


class GanjoorPoemViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing poems.

    Provides CRUD operations for poems with filtering and search.
    """

    queryset = (
        GanjoorPoem.objects.select_related("category__poet")
        .annotate(verses_count=Count("verses", distinct=True))
        .all()
    )
    permission_classes = [IsStaffOrReadOnly]
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    search_fields = ["title", "verses__text"]
    filterset_fields = ["category", "category__poet"]
    ordering_fields = ["title", "id"]
    ordering = ["title"]

    def get_serializer_class(self):
        """Return appropriate serializer based on action."""
        if self.action in {"list", "search"}:
            return GanjoorPoemListSerializer
        return GanjoorPoemSerializer

    def get_queryset(self):
        """Optimize queryset with prefetch_related for verses."""
        queryset = super().get_queryset()
        if self.action == "retrieve":
            queryset = queryset.prefetch_related("verses", "audios")
        return queryset

    @action(detail=True, methods=["get"])
    def verses(self, request, pk=None):
        """Get all verses for a specific poem."""
        poem = self.get_object()
        verses = poem.verses.all().order_by("order", "position")
        serializer = GanjoorVerseSerializer(
            verses, many=True, context={"request": request}
        )
        return Response(serializer.data)

    @action(detail=False, methods=["get"])
    def search(self, request):
        """
        Search poems by title or verse content.

        Query params:
            - q: search query
            - poet: filter by poet ID
        """
        query = request.query_params.get("q", "").strip()
        poet_id = request.query_params.get("poet")

        if not query:
            return Response(
                {
                    "error": "validation_error",
                    "message": str(_("Please provide a search query.")),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        queryset = self.get_queryset()

        # Filter by poet if specified
        if poet_id:
            try:
                poet_id = int(poet_id)
            except (TypeError, ValueError):
                return Response(
                    {
                        "error": "validation_error",
                        "message": str(_("Poet ID must be an integer.")),
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(category__poet_id=poet_id)

        # Search in title and verses
        queryset = (
            queryset.filter(
                Q(title__icontains=query) | Q(verses__text__icontains=query)
            )
            .distinct()
            .order_by("title", "pk")
        )

        # Apply pagination
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class GanjoorVerseViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing verses.

    Provides CRUD operations for verses with filtering.
    """

    queryset = GanjoorVerse.objects.all().select_related("poem")
    serializer_class = GanjoorVerseSerializer
    permission_classes = [IsStaffOrReadOnly]
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    search_fields = ["text"]
    filterset_fields = ["poem", "position"]
    ordering_fields = ["order", "id"]
    ordering = ["order"]


class GanjoorFavoriteViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing user favorites.

    Users can only view and manage their own favorites.
    """

    serializer_class = GanjoorFavoriteSerializer
    queryset = GanjoorFavorite.objects.none()
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["poem", "verse"]
    ordering_fields = ["created_at", "id"]
    ordering = ["-created_at"]

    def get_queryset(self):
        """Return only the current user's favorites."""
        if (
            getattr(self, "swagger_fake_view", False)
            or not self.request.user.is_authenticated
        ):
            return GanjoorFavorite.objects.none()
        return GanjoorFavorite.objects.filter(user=self.request.user).select_related(
            "poem__category__poet", "verse"
        )

    def perform_create(self, serializer):
        """Automatically set the user when creating a favorite."""
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["post"])
    def toggle(self, request):
        """
        Toggle a favorite (add if doesn't exist, remove if exists).

        Request body:
            - poem: poem ID
            - verse: verse ID
        """
        poem_id = request.data.get("poem")
        verse_id = request.data.get("verse")

        if not poem_id or not verse_id:
            return Response(
                {
                    "error": "validation_error",
                    "message": str(_("Poem and verse IDs are required.")),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            request.user.__class__.objects.select_for_update().get(pk=request.user.pk)
            favorite = GanjoorFavorite.objects.filter(
                user=request.user, poem_id=poem_id, verse_id=verse_id
            ).first()
            if favorite:
                favorite.delete()
                return Response(
                    {
                        "status": "removed",
                        "message": str(_("Removed from favorites.")),
                    },
                    status=status.HTTP_200_OK,
                )

            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            self.perform_create(serializer)
            return Response(
                {
                    "status": "added",
                    "message": str(_("Added to favorites.")),
                    "data": serializer.data,
                },
                status=status.HTTP_201_CREATED,
            )


class GanjoorPoemAudioViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing poem audio files.

    Provides CRUD operations for audio files with filtering.
    """

    queryset = GanjoorPoemAudio.objects.all().select_related("poem")
    serializer_class = GanjoorPoemAudioSerializer
    permission_classes = [IsStaffOrReadOnly]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["poem", "is_uploaded", "is_direct"]
    ordering_fields = ["id"]
    ordering = ["id"]


class GanjoorAudioSyncViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing audio synchronization data.

    Provides CRUD operations for audio sync points.
    """

    queryset = GanjoorAudioSync.objects.all().select_related("poem", "audio")
    serializer_class = GanjoorAudioSyncSerializer
    permission_classes = [IsStaffOrReadOnly]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["poem", "audio"]
    ordering_fields = ["verse_order", "millisec"]
    ordering = ["verse_order"]


class UserSettingViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing user settings.

    Users can only view and manage their own settings.
    """

    serializer_class = UserSettingSerializer
    queryset = UserSetting.objects.none()
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Return only the current user's settings."""
        if (
            getattr(self, "swagger_fake_view", False)
            or not self.request.user.is_authenticated
        ):
            return UserSetting.objects.none()
        return UserSetting.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        """Automatically set the user when creating settings."""
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["get", "post"])
    def me(self, request):
        """
        Get or update current user's settings.

        GET: Returns current user's settings
        POST: Updates current user's settings
        """
        try:
            settings = UserSetting.objects.get(user=request.user)
        except UserSetting.DoesNotExist:
            if request.method == "GET":
                return Response(
                    {
                        "error": "not_found",
                        "message": str(_("Settings not found for this user.")),
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )
            # Create new settings
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            self.perform_create(serializer)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        if request.method == "POST":
            serializer = self.get_serializer(settings, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(serializer.data)

        serializer = self.get_serializer(settings)
        return Response(serializer.data)
