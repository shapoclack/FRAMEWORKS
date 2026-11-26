"""Контекстный процессор приложения coursework для общих данных шаблонов."""

from django.db.models import Count, Q
from django.http import HttpRequest

from .models import Topic


def coursework_context(request: HttpRequest) -> dict:
    """Передать общие данные проекта (название и счётчики тем) во все шаблоны."""
    stats = Topic.objects.aggregate(
        topics_count=Count("id"),
        free_topics_count=Count(
            "id",
            filter=Q(status=Topic.Status.FREE, student__isnull=True),
        ),
    )
    return {
        "site_name": "Курсовые работы",
        "topics_count": stats["topics_count"] or 0,
        "free_topics_count": stats["free_topics_count"] or 0,
    }
