"""Настройка панели администратора Django для моделей учета курсовых работ (ПР10)."""

from django.contrib import admin, messages
from django.db.models import Count, Q
from django.utils.html import format_html

from .models import StatusHistory, Student, Supervisor, Topic


class StudentTopicInline(admin.TabularInline):
    """Встроенная таблица тем в карточке студента."""

    model = Topic
    fields = ("title", "supervisor", "status", "deadline")
    extra = 0
    can_delete = False
    show_change_link = True


class SupervisorTopicInline(admin.TabularInline):
    """Встроенная таблица тем в карточке научного руководителя."""

    model = Topic
    fields = ("title", "student", "status", "deadline")
    extra = 0
    can_delete = False
    show_change_link = True


class StatusHistoryInline(admin.TabularInline):
    """Встроенная история изменений статусов в карточке темы."""

    model = StatusHistory
    extra = 0
    can_delete = False
    readonly_fields = ("old_status", "new_status", "changed_at", "changed_by")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    """Административный интерфейс для модели Student."""

    list_display = (
        "id",
        "full_name",
        "group_name",
        "direction",
        "email",
        "topics_count",
        "created_at",
    )
    list_display_links = ("full_name",)
    search_fields = ("full_name", "group_name", "direction", "email")
    list_filter = ("group_name", "direction")
    ordering = ("full_name",)
    list_per_page = 20
    readonly_fields = ("id", "created_at")
    inlines = (StudentTopicInline,)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.annotate(topics_total=Count("topics"))

    @admin.display(description="Тем", ordering="topics_total")
    def topics_count(self, obj) -> int:
        return obj.topics_total


@admin.register(Supervisor)
class SupervisorAdmin(admin.ModelAdmin):
    """Административный интерфейс для модели Supervisor."""

    list_display = (
        "id",
        "full_name",
        "degree",
        "position",
        "max_topics",
        "is_high_capacity",
        "active_topics_admin",
        "created_at",
    )
    list_display_links = ("full_name",)
    list_editable = ("max_topics",)
    search_fields = ("full_name", "degree", "position", "email")
    list_filter = ("degree", "position", "is_high_capacity")
    ordering = ("full_name",)
    list_per_page = 20
    readonly_fields = ("id", "is_high_capacity", "created_at")
    inlines = (SupervisorTopicInline,)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.annotate(
            active_topics_annotated=Count(
                "topics",
                filter=~Q(topics__status=Topic.Status.FREE),
            )
        )

    @admin.display(description="Активных тем", ordering="active_topics_annotated")
    def active_topics_admin(self, obj) -> int:
        return obj.active_topics_annotated


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    """Административный интерфейс для модели Topic."""

    list_display = (
        "id",
        "title",
        "supervisor",
        "student",
        "student_group",
        "status",
        "deadline",
        "site_link",
    )
    list_display_links = ("title",)
    list_select_related = ("supervisor", "student")
    list_filter = ("status", "deadline", "supervisor")
    search_fields = (
        "title",
        "description",
        "supervisor__full_name",
        "student__full_name",
        "student__group_name",
    )
    ordering = ("-created_at", "title")
    list_per_page = 20
    date_hierarchy = "deadline"
    autocomplete_fields = ("supervisor", "student")
    readonly_fields = ("id", "slug", "created_at")
    view_on_site = True
    inlines = (StatusHistoryInline,)
    actions = ("mark_as_in_review", "mark_as_defended", "reset_to_free")

    @admin.display(description="Группа студента", ordering="student__group_name")
    def student_group(self, obj) -> str:
        return obj.student.group_name if obj.student else "—"

    @admin.display(description="Страница на сайте")
    def site_link(self, obj):
        return format_html(
            '<a href="{}" target="_blank">Открыть</a>',
            obj.get_absolute_url(),
        )

    @admin.action(description="Перевести выбранные темы в статус «На проверке»")
    def mark_as_in_review(self, request, queryset):
        updated = 0
        for topic in queryset:
            if topic.status != Topic.Status.IN_REVIEW:
                StatusHistory.objects.create(
                    topic=topic,
                    old_status=topic.status,
                    new_status=Topic.Status.IN_REVIEW,
                    changed_by=request.user.username or "admin",
                )
                topic.status = Topic.Status.IN_REVIEW
                topic.save(update_fields=["status"])
                updated += 1
        self.message_user(
            request,
            f"Переведено в статус «На проверке»: {updated}.",
            messages.SUCCESS,
        )

    @admin.action(description="Отметить выбранные темы как «Защищена»")
    def mark_as_defended(self, request, queryset):
        updated = 0
        for topic in queryset:
            if topic.status != Topic.Status.DEFENDED:
                StatusHistory.objects.create(
                    topic=topic,
                    old_status=topic.status,
                    new_status=Topic.Status.DEFENDED,
                    changed_by=request.user.username or "admin",
                )
                topic.status = Topic.Status.DEFENDED
                topic.save(update_fields=["status"])
                updated += 1
        self.message_user(
            request,
            f"Отмечено защищёнными: {updated}.",
            messages.SUCCESS,
        )

    @admin.action(description="Освободить выбранные темы (статус «Свободна»)")
    def reset_to_free(self, request, queryset):
        updated = queryset.update(status=Topic.Status.FREE, student=None)
        self.message_user(
            request,
            f"Освобождено тем: {updated}.",
            messages.SUCCESS,
        )


@admin.register(StatusHistory)
class StatusHistoryAdmin(admin.ModelAdmin):
    """Административный интерфейс для модели StatusHistory."""

    list_display = ("id", "topic", "old_status", "new_status", "changed_at", "changed_by")
    list_select_related = ("topic",)
    list_filter = ("old_status", "new_status", "changed_at")
    search_fields = ("topic__title", "changed_by")
    ordering = ("-changed_at",)
    list_per_page = 20
    readonly_fields = ("id", "changed_at")
