"""Представления (view-функции) приложения coursework (ПР10–ПР11)."""

from django.core.paginator import Paginator
from django.db.models import Avg, Count, F, Max, Min, Q, Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import AvailableTopicsFilterForm, TopicFilterForm, TopicForm
from .models import StatusHistory, Student, Supervisor, Topic


def _resolve_target_status(student: Student | None, topic: Topic | None = None) -> str:
    """Определить статус темы при создании или редактировании через форму."""
    if topic is None:
        return Topic.Status.ASSIGNED if student else Topic.Status.FREE
    if student is None:
        if topic.status == Topic.Status.DEFENDED:
            return Topic.Status.DEFENDED
        return Topic.Status.FREE
    if topic.status == Topic.Status.FREE:
        return Topic.Status.ASSIGNED
    return topic.status


def _validate_topic_assignment(form: TopicForm, topic: Topic | None = None) -> str | None:
    """Проверить лимит тем руководителя и уникальность активной темы у студента."""
    supervisor = form.cleaned_data.get("supervisor")
    student = form.cleaned_data.get("student")
    target_status = _resolve_target_status(student, topic)

    if supervisor is not None and target_status != Topic.Status.FREE:
        supervisor_qs = supervisor.topics.exclude(status=Topic.Status.FREE)
        if topic is not None and topic.pk is not None:
            supervisor_qs = supervisor_qs.exclude(pk=topic.pk)
        if supervisor_qs.count() >= supervisor.max_topics:
            form.add_error(
                None,
                f"Руководитель {supervisor.full_name} уже достиг лимита активных тем "
                f"({supervisor.max_topics}).",
            )

    if student is not None and target_status in (
        Topic.Status.ASSIGNED,
        Topic.Status.IN_REVIEW,
    ):
        student_qs = Topic.objects.active().filter(student=student)
        if topic is not None and topic.pk is not None:
            student_qs = student_qs.exclude(pk=topic.pk)
        if student_qs.exists():
            form.add_error(
                None,
                f"У студента {student.full_name} уже есть активная курсовая тема.",
            )

    if form.non_field_errors():
        return None
    return target_status


def topic_list(request: HttpRequest) -> HttpResponse:
    """Каталог всех тем курсовых работ с поиском, фильтрацией через форму, сортировкой и пагинацией."""
    filter_form = TopicFilterForm(request.GET or None)
    sort_fields = {
        "title": ("title", "pk"),
        "-title": ("-title", "pk"),
        "deadline": ("deadline", "title"),
        "status": ("status", "title"),
        "supervisor": ("supervisor__full_name", "title"),
        "newest": ("-pk",),
    }

    query = ""
    status_filter = ""
    supervisor_filter = ""
    group_filter = ""
    sort = "title"
    error = None

    if filter_form.is_bound:
        if filter_form.is_valid():
            cleaned = filter_form.cleaned_data
            query = (cleaned.get("q") or "").strip()
            status_filter = cleaned.get("status") or ""
            supervisor_obj = cleaned.get("supervisor")
            supervisor_filter = str(supervisor_obj.id) if supervisor_obj else ""
            group_filter = cleaned.get("group") or ""
            sort = cleaned.get("sort") or "title"
        else:
            first_field = next(iter(filter_form.errors))
            error = filter_form.errors[first_field][0]
            query = request.GET.get("q", "").strip()
            raw_status = request.GET.get("status", "").strip()
            valid_statuses = {code for code, _ in Topic.Status.choices}
            if raw_status in valid_statuses:
                status_filter = raw_status
            raw_sup = request.GET.get("supervisor", "").strip()
            if "supervisor" not in filter_form.errors and raw_sup.isdigit():
                supervisor_filter = raw_sup
            raw_group = request.GET.get("group", "").strip()
            if "group" not in filter_form.errors:
                group_filter = raw_group
            raw_sort = request.GET.get("sort", "title").strip()
            sort = raw_sort if raw_sort in sort_fields else "title"

    if sort not in sort_fields:
        sort = "title"
    order_by_fields = sort_fields[sort]

    topics_qs = Topic.objects.select_related("supervisor", "student")

    if query:
        topics_qs = topics_qs.filter(
            Q(title__icontains=query) | Q(description__icontains=query)
        )

    if status_filter:
        topics_qs = topics_qs.filter(status=status_filter)

    if supervisor_filter:
        topics_qs = topics_qs.filter(supervisor_id=int(supervisor_filter))

    if group_filter:
        topics_qs = topics_qs.filter(student__group_name=group_filter)

    topics_qs = topics_qs.order_by(*order_by_fields)

    paginator = Paginator(topics_qs, 5)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "title": "Каталог тем курсовых работ",
        "filter_form": filter_form,
        "topics": page_obj,
        "page_obj": page_obj,
        "query": query,
        "current_status": status_filter,
        "current_supervisor": supervisor_filter,
        "current_group": group_filter,
        "sort": sort,
        "statuses": Topic.Status.choices,
        "total_found": paginator.count,
        "error": error,
    }
    return render(request, "coursework/topic_list.html", context)


def topic_detail(request: HttpRequest, slug: str) -> HttpResponse:
    """Детальная карточка темы по уникальному slug, участники и история статусов."""
    topic = get_object_or_404(
        Topic.objects.select_related("supervisor", "student").prefetch_related("status_history"),
        slug=slug,
    )

    context = {
        "title": f"Тема: {topic.title}",
        "topic": topic,
    }
    return render(request, "coursework/topic_detail.html", context)


def topic_detail_by_id(request: HttpRequest, pk: int) -> HttpResponse:
    """Перенаправление со старого числового URL темы на адрес со slug."""
    topic = get_object_or_404(Topic, pk=pk)
    return redirect(topic.get_absolute_url())


def active_topics(request: HttpRequest) -> HttpResponse:
    """Отображение активных тем в работе через пользовательский менеджер и аннотации."""
    topics = (
        Topic.objects
        .active()
        .filter(student__isnull=False)
        .annotate(
            supervisor_name=F("supervisor__full_name"),
            supervisor_degree=F("supervisor__degree"),
            supervisor_email=F("supervisor__email"),
            student_name=F("student__full_name"),
            student_group=F("student__group_name"),
            student_email=F("student__email"),
        )
        .values(
            "id",
            "slug",
            "title",
            "description",
            "status",
            "deadline",
            "supervisor_name",
            "supervisor_degree",
            "supervisor_email",
            "student_name",
            "student_group",
            "student_email",
        )
        .order_by("deadline", "title")
    )

    return render(
        request,
        "coursework/active_topics.html",
        {
            "title": "Активные темы в работе",
            "topics": topics,
        },
    )


def available_topics(request: HttpRequest) -> HttpResponse:
    """Поиск свободных тем курсовых работ по дедлайну и ключевым словам через форму."""
    form = AvailableTopicsFilterForm(request.GET or None)
    booking_date = request.GET.get("date", "").strip()
    query = request.GET.get("q", "").strip()
    error = None
    selected_date = None

    if form.is_bound:
        if form.is_valid():
            selected_date = form.cleaned_data.get("date")
            query = (form.cleaned_data.get("q") or "").strip()
        else:
            first_field = "date" if "date" in form.errors else next(iter(form.errors))
            error = form.errors[first_field][0]

    if error:
        topics = Topic.objects.none()
    else:
        unavailable_topic_ids = Topic.objects.filter(
            Q(student__isnull=False) | ~Q(status=Topic.Status.FREE)
        ).values_list("id", flat=True)

        topics_qs = (
            Topic.objects
            .exclude(pk__in=unavailable_topic_ids)
            .annotate(
                supervisor_name=F("supervisor__full_name"),
                supervisor_degree=F("supervisor__degree"),
            )
        )

        if selected_date is not None:
            topics_qs = topics_qs.before_deadline(selected_date)

        if query:
            topics_qs = topics_qs.filter(
                Q(title__icontains=query) | Q(description__icontains=query)
            )

        topics = topics_qs.values(
            "id",
            "slug",
            "title",
            "description",
            "status",
            "deadline",
            "supervisor_name",
            "supervisor_degree",
        ).order_by("title")

    return render(
        request,
        "coursework/available.html",
        {
            "title": "Поиск свободных тем",
            "form": form,
            "topics": topics,
            "booking_date": booking_date,
            "query": query,
            "error": error,
        },
    )


def statistics(request: HttpRequest) -> HttpResponse:
    """Страница статистики и аналитики курсовых работ на базе Django ORM."""
    summary = Topic.objects.aggregate(
        total_topics=Count("id"),
        free_topics=Count("id", filter=Q(status=Topic.Status.FREE)),
        active_topics=Count(
            "id",
            filter=Q(status__in=[Topic.Status.ASSIGNED, Topic.Status.IN_REVIEW]),
        ),
        defended_topics=Count("id", filter=Q(status=Topic.Status.DEFENDED)),
    )

    supervisor_limits = Supervisor.objects.aggregate(
        avg_max_topics=Avg("max_topics"),
        min_max_topics=Min("max_topics"),
        max_max_topics=Max("max_topics"),
        total_capacity=Sum("max_topics"),
    )

    supervisor_stats = (
        Supervisor.objects
        .annotate(
            supervisor_name=F("full_name"),
            topics_count=Count("topics"),
            active_topics_count=Count(
                "topics",
                filter=~Q(topics__status=Topic.Status.FREE),
            ),
        )
        .values(
            "id",
            "supervisor_name",
            "degree",
            "position",
            "max_topics",
            "is_high_capacity",
            "topics_count",
            "active_topics_count",
        )
        .order_by("-topics_count", "full_name")
    )

    status_stats = (
        Topic.objects
        .values("status")
        .annotate(count=Count("id"))
        .order_by("-count")
    )

    busy_supervisors = (
        Supervisor.objects
        .annotate(
            supervisor_name=F("full_name"),
            topics_count=Count("topics"),
        )
        .filter(topics_count__gt=1)
        .values("supervisor_name", "topics_count")
        .order_by("-topics_count", "full_name")
    )

    group_stats = (
        Student.objects
        .values("group_name")
        .annotate(students_count=Count("id"))
        .order_by("group_name")
    )

    context = {
        "title": "Статистика курсовых работ",
        "summary": summary,
        "supervisor_limits": supervisor_limits,
        "supervisor_stats": supervisor_stats,
        "status_stats": status_stats,
        "busy_supervisors": busy_supervisors,
        "group_stats": group_stats,
    }
    return render(request, "coursework/statistics.html", context)


def student_list(request: HttpRequest) -> HttpResponse:
    """Список студентов кафедры и закреплённых за ними тем через ORM."""
    query = request.GET.get("q", "").strip()

    students_qs = Student.objects.prefetch_related("topics").order_by("full_name")
    if query:
        students_qs = students_qs.filter(
            Q(full_name__icontains=query)
            | Q(group_name__icontains=query)
            | Q(direction__icontains=query)
        )

    context = {
        "title": "Список студентов",
        "students": students_qs,
        "query": query,
        "total_count": students_qs.count(),
    }
    return render(request, "coursework/student_list.html", context)


def supervisor_list(request: HttpRequest) -> HttpResponse:
    """Список научных руководителей кафедры с индикацией их нагрузки через ORM."""
    query = request.GET.get("q", "").strip()

    supervisors_qs = Supervisor.objects.prefetch_related("topics").order_by("full_name")
    if query:
        supervisors_qs = supervisors_qs.filter(
            Q(full_name__icontains=query)
            | Q(degree__icontains=query)
            | Q(position__icontains=query)
        )

    context = {
        "title": "Научные руководители",
        "supervisors": supervisors_qs,
        "query": query,
        "total_count": supervisors_qs.count(),
    }
    return render(request, "coursework/supervisor_list.html", context)


def topic_create(request: HttpRequest) -> HttpResponse:
    """Создание новой темы курсовой работы через ModelForm (GET и POST)."""
    if request.method == "POST":
        form = TopicForm(request.POST, request.FILES)
        if form.is_valid():
            target_status = _validate_topic_assignment(form)
            if target_status is not None:
                topic = form.save(commit=False)
                topic.status = target_status
                topic.save()
                if topic.status != Topic.Status.FREE:
                    StatusHistory.objects.create(
                        topic=topic,
                        old_status=Topic.Status.FREE,
                        new_status=topic.status,
                        changed_by="Пользователь (создание)",
                    )
                return redirect(topic.get_absolute_url())
    else:
        form = TopicForm(initial={"deadline": timezone.localdate()})

    return render(
        request,
        "coursework/topic_form.html",
        {
            "title": "Создание новой темы",
            "form": form,
            "topic": None,
        },
    )


def topic_update(request: HttpRequest, slug: str) -> HttpResponse:
    """Редактирование существующей темы курсовой работы через ModelForm."""
    topic = get_object_or_404(Topic, slug=slug)
    old_status = topic.status

    if request.method == "POST":
        form = TopicForm(request.POST, request.FILES, instance=topic)
        if form.is_valid():
            target_status = _validate_topic_assignment(form, topic=topic)
            if target_status is not None:
                updated_topic = form.save(commit=False)
                updated_topic.status = target_status
                updated_topic.save()
                if old_status != updated_topic.status:
                    StatusHistory.objects.create(
                        topic=updated_topic,
                        old_status=old_status,
                        new_status=updated_topic.status,
                        changed_by="Пользователь (редактирование)",
                    )
                return redirect(updated_topic.get_absolute_url())
    else:
        form = TopicForm(instance=topic)

    return render(
        request,
        "coursework/topic_form.html",
        {
            "title": f"Редактирование темы: {topic.title}",
            "form": form,
            "topic": topic,
        },
    )


@require_POST
def topic_release(request: HttpRequest, slug: str) -> HttpResponse:
    """Освобождение активной темы без её удаления (только POST)."""
    topic = get_object_or_404(Topic.objects.active(), slug=slug)
    topic.release(changed_by="Пользователь (освобождение)")
    return redirect(topic.get_absolute_url())
