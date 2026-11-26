"""Представления (view-функции) приложения core на основе Django ORM."""

from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from coursework.models import Student, Supervisor, Topic


def home(request: HttpRequest) -> HttpResponse:
    """Главная страница: витрина системы и общая статистика через Django ORM."""
    summary = Topic.objects.aggregate(
        total_topics=Count("id"),
        free_topics=Count("id", filter=Q(status=Topic.Status.FREE)),
        assigned_topics=Count("id", filter=Q(status=Topic.Status.ASSIGNED)),
        in_review_topics=Count("id", filter=Q(status=Topic.Status.IN_REVIEW)),
        defended_topics=Count("id", filter=Q(status=Topic.Status.DEFENDED)),
    )

    total_students = Student.objects.count()
    total_supervisors = Supervisor.objects.count()

    recent_topics = (
        Topic.objects
        .select_related("supervisor", "student")
        .order_by("-pk")[:6]
    )

    context = {
        "title": "Главная — Система учёта курсовых работ",
        "total_topics": summary["total_topics"] or 0,
        "free_topics": summary["free_topics"] or 0,
        "assigned_topics": summary["assigned_topics"] or 0,
        "in_review_topics": summary["in_review_topics"] or 0,
        "defended_topics": summary["defended_topics"] or 0,
        "total_students": total_students,
        "total_supervisors": total_supervisors,
        "recent_topics": recent_topics,
    }
    return render(request, "core/home.html", context)


def about(request: HttpRequest) -> HttpResponse:
    """Страница «О проекте»: архитектура, предметная область и стек технологий."""
    context = {
        "title": "О проекте — Система учёта курсовых работ",
    }
    return render(request, "core/about.html", context)


def http_info(request: HttpRequest) -> HttpResponse:
    """Информационная страница об HTTP-протоколе и элементах запроса/ответа.

    Демонстрирует разбор входящего HTTP-запроса в Django и формат HTTP-ответа.
    """
    interesting_headers = {
        "Host": request.META.get("HTTP_HOST", "—"),
        "User-Agent": request.META.get("HTTP_USER_AGENT", "—"),
        "Accept": request.META.get("HTTP_ACCEPT", "—"),
        "Accept-Language": request.META.get("HTTP_ACCEPT_LANGUAGE", "—"),
        "Accept-Encoding": request.META.get("HTTP_ACCEPT_ENCODING", "—"),
        "Connection": request.META.get("HTTP_CONNECTION", "—"),
    }

    context = {
        "title": "HTTP Протокол: Запросы и Ответы",
        "method": request.method,
        "path": request.path,
        "full_path": request.get_full_path(),
        "scheme": request.scheme,
        "is_secure": request.is_secure(),
        "headers": interesting_headers,
        "query_params": dict(request.GET),
    }
    return render(request, "core/http_info.html", context)
