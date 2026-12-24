from django.db.models import Count
from django.utils.translation import gettext_lazy as _
from django_filters import FilterSet, ModelChoiceFilter
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import (
    GanjoorAudioSync,
    GanjoorCategory,
    GanjoorFavorite,
    GanjoorPoem,
    GanjoorPoemAudio,
    GanjoorPoet,
    GanjoorVerse,
    UserSetting,
)
from .permissions import IsStaffOrReadOnly
from .serializers import (
    GanjoorAudioSyncSerializer,
    GanjoorCategoryListSerializer,
    GanjoorCategorySerializer,
    GanjoorFavoriteSerializer,
    GanjoorPoemAudioSerializer,
    GanjoorPoemListSerializer,
    GanjoorPoemSerializer,
    GanjoorPoetListSerializer,
    GanjoorPoetSerializer,
    GanjoorVerseSerializer,
    UserSettingSerializer,
)
from .services import toggle_favorite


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
        categories = (
            poet.categories.filter(parent=None)
            .select_related("poet", "parent")
            .order_by("title")
        )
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
        subcategories = category.children.select_related("poet", "parent").order_by(
            "title"
        )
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
        poet_id = request.query_params.get("poet") or None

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
        queryset = queryset.search(query, poet_id)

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


class FavoriteFilter(FilterSet):
    poem = ModelChoiceFilter(
        field_name="verse__poem", queryset=GanjoorPoem.objects.all()
    )

    class Meta:
        model = GanjoorFavorite
        fields = ["verse"]


class GanjoorFavoriteViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing user favorites.

    Users can only view and manage their own favorites.
    """

    serializer_class = GanjoorFavoriteSerializer
    queryset = GanjoorFavorite.objects.none()
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_class = FavoriteFilter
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
            "verse__poem__category__poet", "user"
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
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        favorite = toggle_favorite(request.user, serializer.validated_data["verse"])
        if favorite is None:
            return Response(
                {"status": "removed", "message": str(_("Removed from favorites."))}
            )
        return Response(
            {
                "status": "added",
                "message": str(_("Added to favorites.")),
                "data": self.get_serializer(favorite).data,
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
