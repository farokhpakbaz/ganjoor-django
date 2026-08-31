"""
Serializers for the Ganjoor API.

This module contains all DRF serializers for the core models,
with proper field definitions, validation, and nested representations.
"""

from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from .models import (
    GanjoorPoet,
    GanjoorCategory,
    GanjoorPoem,
    GanjoorVerse,
    GanjoorFavorite,
    GanjoorPoemAudio,
    GanjoorAudioSync,
    UserSetting,
)

User = get_user_model()


# -------------------
# User Serializer
# -------------------
class UserSerializer(serializers.ModelSerializer):
    """Serializer for User model with limited fields for security."""

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "date_joined"]
        read_only_fields = ["id", "date_joined"]


# -------------------
# Poet Serializers
# -------------------
class GanjoorPoetListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for poet list views."""

    poems_count = serializers.SerializerMethodField()

    class Meta:
        model = GanjoorPoet
        fields = ["id", "name", "century", "image", "image_slug", "poems_count"]
        read_only_fields = ["id"]

    def get_poems_count(self, obj) -> int:
        """Get total number of poems for this poet."""
        annotated_count = getattr(obj, "poems_count", None)
        if annotated_count is not None:
            return annotated_count
        return GanjoorPoem.objects.filter(category__poet=obj).count()


class GanjoorPoetSerializer(serializers.ModelSerializer):
    """Detailed serializer for individual poet views."""

    categories_count = serializers.SerializerMethodField()
    poems_count = serializers.SerializerMethodField()
    century_display = serializers.CharField(
        source="get_century_display", read_only=True
    )

    class Meta:
        model = GanjoorPoet
        fields = [
            "id",
            "name",
            "description",
            "century",
            "century_display",
            "image",
            "image_slug",
            "categories_count",
            "poems_count",
        ]
        read_only_fields = ["id"]

    def get_categories_count(self, obj) -> int:
        """Get total number of categories for this poet."""
        annotated_count = getattr(obj, "categories_count", None)
        if annotated_count is not None:
            return annotated_count
        return obj.categories.count()

    def get_poems_count(self, obj) -> int:
        """Get total number of poems for this poet."""
        annotated_count = getattr(obj, "poems_count", None)
        if annotated_count is not None:
            return annotated_count
        return GanjoorPoem.objects.filter(category__poet=obj).count()

    def validate_name(self, value):
        """Validate poet name is not empty."""
        if not value or not value.strip():
            raise serializers.ValidationError(_("Poet name cannot be empty."))
        return value.strip()


# -------------------
# Category Serializers
# -------------------
class GanjoorCategoryListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for category list views."""

    poet_name = serializers.CharField(source="poet.name", read_only=True)
    parent_title = serializers.CharField(
        source="parent.title", read_only=True, allow_null=True
    )
    poems_count = serializers.SerializerMethodField()

    class Meta:
        model = GanjoorCategory
        fields = [
            "id",
            "title",
            "url",
            "poet",
            "poet_name",
            "parent",
            "parent_title",
            "poems_count",
        ]
        read_only_fields = ["id"]

    def get_poems_count(self, obj) -> int:
        """Get total number of poems in this category and all subcategories."""
        visited = set()

        def count_poems(category):
            if category.pk in visited:
                return 0
            visited.add(category.pk)
            count = category.poems.count()
            for child in category.children.all():
                count += count_poems(child)
            return count

        return count_poems(obj)


class GanjoorCategorySerializer(serializers.ModelSerializer):
    """Detailed serializer for individual category views."""

    poet_name = serializers.CharField(source="poet.name", read_only=True)
    parent_title = serializers.CharField(
        source="parent.title", read_only=True, allow_null=True
    )
    children = serializers.SerializerMethodField()
    poems = serializers.SerializerMethodField()
    poems_count = serializers.SerializerMethodField()
    breadcrumbs = serializers.SerializerMethodField()

    class Meta:
        model = GanjoorCategory
        fields = [
            "id",
            "title",
            "url",
            "poet",
            "poet_name",
            "parent",
            "parent_title",
            "children",
            "poems",
            "poems_count",
            "breadcrumbs",
        ]
        read_only_fields = ["id"]

    def get_children(self, obj) -> list[dict]:
        """Get child categories."""
        children = obj.children.all()
        return GanjoorCategoryListSerializer(children, many=True).data

    def get_poems(self, obj) -> list[dict]:
        """Get poems directly in this category."""
        poems = obj.poems.select_related("category__poet").order_by("title")
        return GanjoorPoemListSerializer(poems, many=True, context=self.context).data

    def get_poems_count(self, obj) -> int:
        """Get total number of poems in this category and all subcategories."""
        visited = set()

        def count_poems(category):
            if category.pk in visited:
                return 0
            visited.add(category.pk)
            count = category.poems.count()
            for child in category.children.all():
                count += count_poems(child)
            return count

        return count_poems(obj)

    def get_breadcrumbs(self, obj) -> list[dict]:
        """Get breadcrumb trail for this category."""
        breadcrumbs = []
        current = obj
        visited = set()
        while current and current.pk not in visited:
            visited.add(current.pk)
            breadcrumbs.insert(0, {"id": current.id, "title": current.title})
            current = current.parent
        return breadcrumbs

    def validate_title(self, value):
        """Validate category title is not empty."""
        if not value or not value.strip():
            raise serializers.ValidationError(_("Category title cannot be empty."))
        return value.strip()

    def validate(self, data):
        poet = data.get("poet", getattr(self.instance, "poet", None))
        parent = data.get("parent", getattr(self.instance, "parent", None))
        if not parent:
            return data
        if self.instance and parent.pk == self.instance.pk:
            raise serializers.ValidationError(
                {"parent": _("A category cannot be its own parent.")}
            )
        if poet and parent.poet_id != poet.pk:
            raise serializers.ValidationError(
                {
                    "parent": _(
                        "Parent and child categories must belong to the same poet."
                    )
                }
            )

        current = parent
        visited = set()
        while current and current.pk not in visited:
            if self.instance and current.pk == self.instance.pk:
                raise serializers.ValidationError(
                    {"parent": _("Category relationships cannot form a cycle.")}
                )
            visited.add(current.pk)
            current = current.parent
        if current:
            raise serializers.ValidationError(
                {"parent": _("Category relationships cannot form a cycle.")}
            )
        return data


# -------------------
# Verse Serializers
# -------------------
class GanjoorVerseSerializer(serializers.ModelSerializer):
    """Serializer for verses with position information."""

    position_display = serializers.CharField(
        source="get_position_display", read_only=True
    )

    class Meta:
        model = GanjoorVerse
        fields = ["id", "poem", "order", "position", "position_display", "text"]
        read_only_fields = ["id"]

    def validate_text(self, value):
        """Validate verse text is not empty."""
        if not value or not value.strip():
            raise serializers.ValidationError(_("Verse text cannot be empty."))
        return value.strip()

    def validate_order(self, value):
        """Validate verse order is positive."""
        if value < 0:
            raise serializers.ValidationError(
                _("Verse order must be a positive number.")
            )
        return value

    def validate(self, data):
        """Validate verse doesn't duplicate order in same poem."""
        if self.instance is None:  # Creating new verse
            poem = data.get("poem")
            order = data.get("order")
            if GanjoorVerse.objects.filter(poem=poem, order=order).exists():
                raise serializers.ValidationError(
                    _("A verse with this order already exists in this poem.")
                )
        return data


# -------------------
# Poem Serializers
# -------------------
class GanjoorPoemListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for poem list views."""

    poet_name = serializers.CharField(source="category.poet.name", read_only=True)
    category_title = serializers.CharField(source="category.title", read_only=True)
    verses_count = serializers.SerializerMethodField()

    class Meta:
        model = GanjoorPoem
        fields = [
            "id",
            "title",
            "url",
            "category",
            "category_title",
            "poet_name",
            "verses_count",
        ]
        read_only_fields = ["id"]

    def get_verses_count(self, obj) -> int:
        """Get number of verses in this poem."""
        annotated_count = getattr(obj, "verses_count", None)
        if annotated_count is not None:
            return annotated_count
        return obj.verses.count()


class GanjoorPoemSerializer(serializers.ModelSerializer):
    """Detailed serializer for individual poem views with verses."""

    poet_name = serializers.CharField(source="category.poet.name", read_only=True)
    poet_id = serializers.IntegerField(source="category.poet.id", read_only=True)
    category_title = serializers.CharField(source="category.title", read_only=True)
    verses = GanjoorVerseSerializer(many=True, read_only=True)
    verses_count = serializers.SerializerMethodField()
    audios = serializers.SerializerMethodField()
    previous_poem = serializers.SerializerMethodField()
    next_poem = serializers.SerializerMethodField()

    class Meta:
        model = GanjoorPoem
        fields = [
            "id",
            "title",
            "url",
            "category",
            "category_title",
            "poet_id",
            "poet_name",
            "verses",
            "verses_count",
            "audios",
            "previous_poem",
            "next_poem",
        ]
        read_only_fields = ["id"]

    def get_verses_count(self, obj) -> int:
        """Get number of verses in this poem."""
        annotated_count = getattr(obj, "verses_count", None)
        if annotated_count is not None:
            return annotated_count
        return obj.verses.count()

    def get_audios(self, obj) -> list[dict]:
        """Get audio files for this poem."""
        audios = obj.audios.filter(is_uploaded=True)
        return GanjoorPoemAudioSerializer(audios, many=True).data

    @staticmethod
    def _navigation_item(poem):
        if poem is None:
            return None
        return {"id": poem.id, "title": poem.title}

    def get_previous_poem(self, obj) -> dict | None:
        """Return the preceding imported poem in the same collection."""
        poem = (
            GanjoorPoem.objects.filter(category_id=obj.category_id, id__lt=obj.id)
            .order_by("-id")
            .only("id", "title")
            .first()
        )
        return self._navigation_item(poem)

    def get_next_poem(self, obj) -> dict | None:
        """Return the following imported poem in the same collection."""
        poem = (
            GanjoorPoem.objects.filter(category_id=obj.category_id, id__gt=obj.id)
            .order_by("id")
            .only("id", "title")
            .first()
        )
        return self._navigation_item(poem)

    def validate_title(self, value):
        """Validate poem title is not empty."""
        if not value or not value.strip():
            raise serializers.ValidationError(_("Poem title cannot be empty."))
        return value.strip()


# -------------------
# Favorite Serializers
# -------------------
class GanjoorFavoriteSerializer(serializers.ModelSerializer):
    """Serializer for user favorites."""

    user_username = serializers.CharField(source="user.username", read_only=True)
    poem_title = serializers.CharField(source="poem.title", read_only=True)
    verse_text = serializers.CharField(source="verse.text", read_only=True)
    poet_name = serializers.CharField(source="poem.category.poet.name", read_only=True)

    class Meta:
        model = GanjoorFavorite
        fields = [
            "id",
            "user",
            "user_username",
            "poem",
            "poem_title",
            "verse",
            "verse_text",
            "poet_name",
            "created_at",
        ]
        read_only_fields = ["id", "user", "created_at"]

    def validate(self, data):
        """Validate favorite doesn't already exist."""
        user = self.context["request"].user
        poem = data.get("poem", getattr(self.instance, "poem", None))
        verse = data.get("verse", getattr(self.instance, "verse", None))

        # Check if verse belongs to poem
        if poem and verse and verse.poem_id != poem.pk:
            raise serializers.ValidationError(
                _("This verse does not belong to this poem.")
            )

        # Check for duplicates
        duplicates = GanjoorFavorite.objects.filter(user=user, poem=poem, verse=verse)
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if poem and verse and duplicates.exists():
            raise serializers.ValidationError(
                _("This verse has already been added to favorites.")
            )

        return data


# -------------------
# Audio Serializers
# -------------------
class GanjoorPoemAudioSerializer(serializers.ModelSerializer):
    """Serializer for poem audio files."""

    poem_title = serializers.CharField(source="poem.title", read_only=True)
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = GanjoorPoemAudio
        fields = [
            "id",
            "poem",
            "poem_title",
            "file",
            "file_url",
            "description",
            "download_url",
            "is_direct",
            "sync_guid",
            "file_checksum",
            "is_uploaded",
        ]
        read_only_fields = ["id", "file_checksum", "is_uploaded"]

    def get_file_url(self, obj) -> str | None:
        """Get absolute URL for audio file."""
        request = self.context.get("request")
        if obj.file and hasattr(obj.file, "url"):
            if request:
                return request.build_absolute_uri(obj.file.url)
            return obj.file.url
        return None

    def validate_download_url(self, value):
        """Validate download URL format."""
        if not value.startswith(("http://", "https://")):
            raise serializers.ValidationError(
                _("Download URL must start with http:// or https://")
            )
        return value


class GanjoorAudioSyncSerializer(serializers.ModelSerializer):
    """Serializer for audio synchronization data."""

    poem_title = serializers.CharField(source="poem.title", read_only=True)
    verse_text = serializers.SerializerMethodField()

    class Meta:
        model = GanjoorAudioSync
        fields = [
            "id",
            "poem",
            "poem_title",
            "audio",
            "verse_order",
            "verse_text",
            "millisec",
        ]
        read_only_fields = ["id"]

    def get_verse_text(self, obj) -> str | None:
        """Get verse text for this sync point."""
        try:
            verse = obj.poem.verses.get(order=obj.verse_order)
            return verse.text
        except GanjoorVerse.DoesNotExist:
            return None

    def validate_verse_order(self, value):
        """Validate verse order is positive."""
        if value < 0:
            raise serializers.ValidationError(
                _("Verse order must be a positive number.")
            )
        return value

    def validate_millisec(self, value):
        """Validate milliseconds is positive."""
        if value < 0:
            raise serializers.ValidationError(_("Time must be a positive number."))
        return value

    def validate(self, data):
        """Validate audio belongs to poem and verse exists."""
        poem = data.get("poem", getattr(self.instance, "poem", None))
        audio = data.get("audio", getattr(self.instance, "audio", None))
        verse_order = data.get(
            "verse_order", getattr(self.instance, "verse_order", None)
        )

        # Check if audio belongs to poem
        if poem and audio and audio.poem_id != poem.pk:
            raise serializers.ValidationError(
                _("This audio file does not belong to this poem.")
            )

        # Check if verse exists in poem
        if (
            poem
            and verse_order is not None
            and not poem.verses.filter(order=verse_order).exists()
        ):
            raise serializers.ValidationError(
                _("A verse with this order does not exist in this poem.")
            )

        return data


# -------------------
# User Settings Serializer
# -------------------
class UserSettingSerializer(serializers.ModelSerializer):
    """Serializer for user settings."""

    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = UserSetting
        fields = [
            "id",
            "user",
            "username",
            "view_mode",
            "font_size",
            "show_line_numbers",
            "last_highlight",
            "browse_button_visible",
            "comments_button_visible",
            "copy_button_visible",
            "print_button_visible",
            "home_button_visible",
            "random_button_visible",
            "editor_button_visible",
            "download_button_visible",
        ]
        read_only_fields = ["id", "user"]

    def validate_font_size(self, value):
        """Validate font size is within reasonable range."""
        if value < 8 or value > 48:
            raise serializers.ValidationError(_("Font size must be between 8 and 48."))
        return value

    def validate_view_mode(self, value):
        """Validate view mode is acceptable."""
        valid_modes = ["centered", "rtl", "ltr", "justified"]
        if value not in valid_modes:
            raise serializers.ValidationError(
                _("View mode must be one of: %(modes)s")
                % {"modes": ", ".join(valid_modes)}
            )
        return value
