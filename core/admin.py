from django.contrib import admin
from django.db.models import Count
from django.templatetags.static import static
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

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


admin.site.site_header = _("Ganjoor administration")
admin.site.site_title = _("Ganjoor admin")
admin.site.index_title = _("Poetry collection overview")
admin.site.empty_value_display = "—"


class VerseInline(admin.TabularInline):
    model = GanjoorVerse
    fields = ("order", "position", "text")
    ordering = ("order", "position")
    extra = 0
    show_change_link = True
    classes = ("collapse",)


class AudioSyncInline(admin.TabularInline):
    model = GanjoorAudioSync
    fk_name = "audio"
    fields = ("verse_order", "millisec")
    ordering = ("verse_order", "millisec")
    extra = 0
    classes = ("collapse",)


@admin.register(GanjoorPoet)
class GanjoorPoetAdmin(admin.ModelAdmin):
    list_display = (
        "portrait",
        "name",
        "century",
        "category_count",
        "poem_count",
    )
    list_display_links = ("portrait", "name")
    list_filter = ("century",)
    search_fields = ("name", "description", "image_slug")
    ordering = ("name",)
    list_per_page = 40
    save_on_top = True
    fieldsets = (
        (None, {"fields": ("name", "century", "description")}),
        (_("Portrait"), {"fields": ("image", "image_slug")}),
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                _category_count=Count("categories", distinct=True),
                _poem_count=Count("categories__poems", distinct=True),
            )
        )

    @admin.display(description="", ordering="name")
    def portrait(self, obj):
        if obj.image:
            url = obj.image.url
        elif obj.image_slug:
            url = static(f"core/images/poets/{obj.image_slug}.gif")
        else:
            return format_html('<span class="admin-avatar">{}</span>', obj.name[:1])
        return format_html(
            '<img class="admin-avatar admin-avatar--image" src="{}" alt="">', url
        )

    @admin.display(description=_("Categories"), ordering="_category_count")
    def category_count(self, obj):
        url = (
            reverse("admin:core_ganjoorcategory_changelist")
            + f"?poet__id__exact={obj.pk}"
        )
        return format_html(
            '<a class="admin-count" href="{}">{}</a>', url, obj._category_count
        )

    @admin.display(description=_("Poems"), ordering="_poem_count")
    def poem_count(self, obj):
        return obj._poem_count


@admin.register(GanjoorCategory)
class GanjoorCategoryAdmin(admin.ModelAdmin):
    list_display = ("title", "poet", "parent", "poem_count", "child_count")
    list_filter = ("poet",)
    search_fields = ("title", "poet__name", "parent__title")
    autocomplete_fields = ("poet", "parent")
    list_select_related = ("poet", "parent")
    ordering = ("poet__name", "title")
    list_per_page = 50
    save_on_top = True

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                _poem_count=Count("poems", distinct=True),
                _child_count=Count("children", distinct=True),
            )
        )

    @admin.display(description=_("Poems"), ordering="_poem_count")
    def poem_count(self, obj):
        url = (
            reverse("admin:core_ganjoorpoem_changelist")
            + f"?category__id__exact={obj.pk}"
        )
        return format_html(
            '<a class="admin-count" href="{}">{}</a>', url, obj._poem_count
        )

    @admin.display(description=_("Subcategories"), ordering="_child_count")
    def child_count(self, obj):
        return obj._child_count


@admin.register(GanjoorPoem)
class GanjoorPoemAdmin(admin.ModelAdmin):
    list_display = ("title", "poet_name", "category", "verse_count", "audio_count")
    list_filter = ("category__poet", "category")
    search_fields = ("title", "verses__text", "category__title", "category__poet__name")
    autocomplete_fields = ("category",)
    list_select_related = ("category", "category__poet")
    ordering = ("category__poet__name", "category__title", "title")
    list_per_page = 40
    save_on_top = True
    inlines = (VerseInline,)

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                _verse_count=Count("verses", distinct=True),
                _audio_count=Count("audios", distinct=True),
            )
        )

    @admin.display(description=_("Poet"), ordering="category__poet__name")
    def poet_name(self, obj):
        return obj.category.poet.name

    @admin.display(description=_("Verses"), ordering="_verse_count")
    def verse_count(self, obj):
        url = (
            reverse("admin:core_ganjoorverse_changelist") + f"?poem__id__exact={obj.pk}"
        )
        return format_html(
            '<a class="admin-count" href="{}">{}</a>', url, obj._verse_count
        )

    @admin.display(description=_("Audio"), ordering="_audio_count")
    def audio_count(self, obj):
        return obj._audio_count


@admin.register(GanjoorVerse)
class GanjoorVerseAdmin(admin.ModelAdmin):
    list_display = ("text_excerpt", "poem", "poet_name", "order", "position")
    list_filter = ("position", "poem__category__poet")
    search_fields = ("text", "poem__title", "poem__category__poet__name")
    autocomplete_fields = ("poem",)
    list_select_related = ("poem", "poem__category", "poem__category__poet")
    ordering = ("poem", "order", "position")
    list_per_page = 60
    save_on_top = True

    @admin.display(description=_("Text"), ordering="text")
    def text_excerpt(self, obj):
        text = obj.text.strip()
        return text if len(text) <= 80 else f"{text[:77]}…"

    @admin.display(description=_("Poet"), ordering="poem__category__poet__name")
    def poet_name(self, obj):
        return obj.poem.category.poet.name


@admin.register(GanjoorFavorite)
class GanjoorFavoriteAdmin(admin.ModelAdmin):
    list_display = ("user", "poem", "poet_name", "verse_excerpt", "created_at")
    list_filter = ("created_at", "poem__category__poet")
    search_fields = ("user__username", "user__email", "poem__title", "verse__text")
    autocomplete_fields = ("user", "poem", "verse")
    list_select_related = (
        "user",
        "poem",
        "poem__category",
        "poem__category__poet",
        "verse",
    )
    date_hierarchy = "created_at"
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)
    list_per_page = 50

    @admin.display(description=_("Poet"), ordering="poem__category__poet__name")
    def poet_name(self, obj):
        return obj.poem.category.poet.name

    @admin.display(description=_("Verse"))
    def verse_excerpt(self, obj):
        text = obj.verse.text.strip()
        return text if len(text) <= 60 else f"{text[:57]}…"


@admin.action(description=_("Mark selected audio as uploaded"))
def mark_uploaded(modeladmin, request, queryset):
    queryset.update(is_uploaded=True)


@admin.action(description=_("Mark selected audio as not uploaded"))
def mark_not_uploaded(modeladmin, request, queryset):
    queryset.update(is_uploaded=False)


@admin.register(GanjoorPoemAudio)
class GanjoorPoemAudioAdmin(admin.ModelAdmin):
    list_display = ("poem", "poet_name", "is_uploaded", "is_direct", "sync_count")
    list_filter = ("is_uploaded", "is_direct", "poem__category__poet")
    search_fields = (
        "poem__title",
        "poem__category__poet__name",
        "description",
        "sync_guid",
    )
    autocomplete_fields = ("poem",)
    list_select_related = ("poem", "poem__category", "poem__category__poet")
    actions = (mark_uploaded, mark_not_uploaded)
    inlines = (AudioSyncInline,)
    list_per_page = 40

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_sync_count=Count("syncs"))

    @admin.display(description=_("Poet"), ordering="poem__category__poet__name")
    def poet_name(self, obj):
        return obj.poem.category.poet.name

    @admin.display(description=_("Sync points"), ordering="_sync_count")
    def sync_count(self, obj):
        return obj._sync_count


@admin.register(GanjoorAudioSync)
class GanjoorAudioSyncAdmin(admin.ModelAdmin):
    list_display = ("poem", "audio", "verse_order", "millisec", "timestamp")
    list_filter = ("poem__category__poet",)
    search_fields = ("poem__title", "poem__category__poet__name", "audio__sync_guid")
    autocomplete_fields = ("poem", "audio")
    list_select_related = ("poem", "poem__category", "poem__category__poet", "audio")
    ordering = ("poem", "verse_order", "millisec")
    list_per_page = 60

    @admin.display(description=_("Time"), ordering="millisec")
    def timestamp(self, obj):
        minutes, remainder = divmod(obj.millisec, 60_000)
        seconds = remainder / 1000
        return f"{minutes:02d}:{seconds:06.3f}"


@admin.register(UserSetting)
class UserSettingAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "view_mode",
        "font_size",
        "show_line_numbers",
        "visible_action_count",
    )
    list_filter = ("view_mode", "show_line_numbers")
    search_fields = ("user__username", "user__email")
    autocomplete_fields = ("user",)
    list_select_related = ("user",)
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "user",
                    "view_mode",
                    "font_size",
                    "show_line_numbers",
                    "last_highlight",
                )
            },
        ),
        (
            _("Visible controls"),
            {
                "fields": (
                    "browse_button_visible",
                    "comments_button_visible",
                    "copy_button_visible",
                    "print_button_visible",
                    "home_button_visible",
                    "random_button_visible",
                    "editor_button_visible",
                    "download_button_visible",
                ),
                "classes": ("collapse",),
            },
        ),
    )

    @admin.display(description=_("Visible controls"))
    def visible_action_count(self, obj):
        fields = (
            "browse_button_visible",
            "comments_button_visible",
            "copy_button_visible",
            "print_button_visible",
            "home_button_visible",
            "random_button_visible",
            "editor_button_visible",
            "download_button_visible",
        )
        return sum(bool(getattr(obj, field)) for field in fields)
