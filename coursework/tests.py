"""Автоматизированные тесты моделей, админ-панели, форм и представлений (ПР10–ПР11)."""

from datetime import date, timedelta
from io import BytesIO
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .forms import AvailableTopicsFilterForm, TopicFilterForm, TopicForm
from .models import StatusHistory, Student, Supervisor, Topic


class CourseworkModelsTestCase(TestCase):
    """Тестирование моделей, TextChoices, GeneratedField, slug и TopicManager."""

    def setUp(self):
        self.student = Student.objects.create(
            full_name="Иванов Иван Иванович",
            group_name="ПИ-21-1",
            direction="Программная инженерия",
            email="ivanov@example.com",
        )
        self.supervisor = Supervisor.objects.create(
            full_name="Петрова Анна Сергеевна",
            degree="к.т.н.",
            position="доцент",
            email="petrova@example.com",
            max_topics=5,
        )
        self.topic = Topic.objects.create(
            title="Разработка веб-приложения на Django",
            description="Описание темы",
            supervisor=self.supervisor,
            status=Topic.Status.FREE,
            deadline=date(2026, 12, 15),
        )

    def test_student_str(self):
        self.assertEqual(str(self.student), "Иванов Иван Иванович (ПИ-21-1)")

    def test_supervisor_str_slots_and_generated_field(self):
        self.assertIn("Петрова Анна Сергеевна", str(self.supervisor))
        self.assertEqual(self.supervisor.active_topics_count, 0)
        self.assertEqual(self.supervisor.available_slots, 5)
        self.supervisor.refresh_from_db()
        self.assertTrue(self.supervisor.is_high_capacity)

        self.supervisor.max_topics = 3
        self.supervisor.save()
        self.supervisor.refresh_from_db()
        self.assertFalse(self.supervisor.is_high_capacity)

    def test_topic_slug_get_absolute_url_and_availability(self):
        self.assertEqual(str(self.topic), "Разработка веб-приложения на Django")
        self.assertTrue(self.topic.is_available)
        self.assertTrue(self.topic.slug.startswith("razrabotka-veb-prilozheniia"))
        self.assertTrue(self.topic.slug.endswith(f"-{self.topic.pk}"))
        self.assertEqual(
            self.topic.get_absolute_url(),
            f"/coursework/topics/{self.topic.slug}/",
        )

    def test_topic_assignment_and_custom_queryset(self):
        self.assertEqual(Topic.objects.free().count(), 1)
        self.assertEqual(Topic.objects.active().count(), 0)

        self.topic.student = self.student
        self.topic.status = Topic.Status.ASSIGNED
        self.topic.save()

        self.assertFalse(self.topic.is_available)
        self.assertEqual(self.supervisor.active_topics_count, 1)
        self.assertEqual(self.supervisor.available_slots, 4)
        self.assertEqual(Topic.objects.free().count(), 0)
        self.assertEqual(Topic.objects.active().count(), 1)
        self.assertEqual(Topic.objects.before_deadline(date(2026, 12, 15)).count(), 1)
        self.assertEqual(Topic.objects.before_deadline(date(2026, 12, 10)).count(), 0)

    def test_status_history(self):
        history = StatusHistory.objects.create(
            topic=self.topic,
            old_status=Topic.Status.FREE,
            new_status=Topic.Status.ASSIGNED,
            changed_by="Методист",
        )
        self.assertIn("Разработка веб-приложения", str(history))


class CourseworkViewsTestCase(TestCase):
    """Тестирование view-функций, админ-панели, контекстного процессора и ORM-запросов."""

    @classmethod
    def setUpTestData(cls):
        cls.s1 = Student.objects.create(
            pk=1,
            full_name="Иванов Иван Иванович",
            group_name="ПИ-21-1",
            direction="Программная инженерия",
            email="ivanov@example.com",
        )
        cls.s2 = Student.objects.create(
            pk=2,
            full_name="Петров Пётр Петрович",
            group_name="ПИ-21-1",
            direction="Программная инженерия",
            email="petrov@example.com",
        )
        cls.s3 = Student.objects.create(
            pk=3,
            full_name="Сидорова Анна Сергеевна",
            group_name="ПИ-21-2",
            direction="Прикладная информатика",
            email="sidorova@example.com",
        )
        cls.s4 = Student.objects.create(
            pk=4,
            full_name="Смирнов Алексей Игоревич",
            group_name="ПИ-21-2",
            direction="Прикладная информатика",
            email="smirnov@example.com",
        )

        cls.sup1 = Supervisor.objects.create(
            pk=1,
            full_name="Петрова Анна Сергеевна",
            degree="к.т.н.",
            position="доцент",
            email="petrova@example.com",
            max_topics=5,
        )
        cls.sup2 = Supervisor.objects.create(
            pk=2,
            full_name="Сидоров Пётр Алексеевич",
            degree="д.т.н.",
            position="профессор",
            email="sidorov@example.com",
            max_topics=3,
        )
        cls.sup3 = Supervisor.objects.create(
            pk=3,
            full_name="Кузнецов Дмитрий Игоревич",
            degree="к.ф.-м.н.",
            position="ст. преподаватель",
            email="kuznetsov@example.com",
            max_topics=7,
        )
        cls.sup4 = Supervisor.objects.create(
            pk=4,
            full_name="Морозова Ольга Владимировна",
            degree="к.т.н.",
            position="доцент",
            email="morozova@example.com",
            max_topics=4,
        )

        cls.t1 = Topic.objects.create(
            pk=1,
            title="Разработка веб-приложения для учета курсовых работ",
            description="Веб-приложение на Django",
            supervisor=cls.sup1,
            student=None,
            status=Topic.Status.FREE,
            deadline=date(2026, 12, 15),
        )
        cls.t2 = Topic.objects.create(
            pk=2,
            title="Анализ алгоритмов машинного обучения на открытых данных",
            description="Сравнение моделей ML на датасетах Kaggle",
            supervisor=cls.sup2,
            student=None,
            status=Topic.Status.FREE,
            deadline=date(2026, 12, 20),
        )
        cls.t3 = Topic.objects.create(
            pk=3,
            title="Оптимизация SQL-запросов в высоконагруженных системах",
            description="Исследование планов выполнения EXPLAIN",
            supervisor=cls.sup2,
            student=None,
            status=Topic.Status.FREE,
            deadline=date(2026, 12, 10),
        )
        cls.t4 = Topic.objects.create(
            pk=4,
            title="Разработка Telegram-бота для учета студенческих заявок",
            description="Асинхронный бот на Python (aiogram)",
            supervisor=cls.sup3,
            student=cls.s1,
            status=Topic.Status.ASSIGNED,
            deadline=date(2026, 12, 25),
        )
        cls.t5 = Topic.objects.create(
            pk=5,
            title="Интеллектуальный анализ логов веб-сервера",
            description="Построение конвейера обработки данных",
            supervisor=cls.sup1,
            student=cls.s2,
            status=Topic.Status.IN_REVIEW,
            deadline=date(2026, 11, 30),
        )
        cls.t6 = Topic.objects.create(
            pk=6,
            title="Проектирование микросервисной архитектуры корпоративного портала",
            description="Разделение монолита на сервисы",
            supervisor=cls.sup3,
            student=cls.s3,
            status=Topic.Status.DEFENDED,
            deadline=date(2026, 10, 15),
        )
        cls.t7 = Topic.objects.create(
            pk=7,
            title="Безопасность веб-приложений и предотвращение SQL-инъекций",
            description="Анализ уязвимостей и защита СУБД",
            supervisor=cls.sup1,
            student=cls.s4,
            status=Topic.Status.ASSIGNED,
            deadline=date(2026, 12, 18),
        )
        cls.t8 = Topic.objects.create(
            pk=8,
            title="Разработка кроссплатформенного клиента на Flutter",
            description="Мобильный клиент для каталога тем",
            supervisor=cls.sup3,
            student=None,
            status=Topic.Status.FREE,
            deadline=date(2026, 12, 28),
        )

        StatusHistory.objects.create(
            topic=cls.t4,
            old_status=Topic.Status.FREE,
            new_status=Topic.Status.ASSIGNED,
            changed_by="Методист кафедры",
        )

        cls.admin_user = User.objects.create_superuser(
            username="admin_test",
            email="admin_test@example.com",
            password="strong-password-123",
        )

    def setUp(self):
        self.client = Client()

    def test_home_view_and_context_processor(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "core/home.html")
        self.assertEqual(response.context["total_topics"], 8)
        self.assertEqual(response.context["free_topics"], 4)
        self.assertEqual(response.context["total_students"], 4)
        self.assertEqual(response.context["total_supervisors"], 4)
        self.assertEqual(len(response.context["recent_topics"]), 6)
        self.assertEqual(response.context["site_name"], "Курсовые работы")
        self.assertEqual(response.context["topics_count"], 8)
        self.assertEqual(response.context["free_topics_count"], 4)

    def test_about_view(self):
        response = self.client.get(reverse("core:about"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "core/about.html")
        self.assertContains(response, "О проекте")

    def test_http_info_view(self):
        response = self.client.get(reverse("core:http_info"), {"test": "val"})
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "core/http_info.html")
        self.assertEqual(response.context["method"], "GET")
        self.assertContains(response, "HTTP/1.1 200 OK")

    def test_topic_list_view_and_pagination(self):
        response = self.client.get(reverse("coursework:topic_list"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "coursework/topic_list.html")
        self.assertEqual(response.context["total_found"], 8)
        self.assertEqual(len(response.context["topics"]), 5)
        self.assertEqual(response.context["page_obj"].paginator.num_pages, 2)

        response_p2 = self.client.get(reverse("coursework:topic_list"), {"page": 2})
        self.assertEqual(response_p2.status_code, 200)
        self.assertEqual(len(response_p2.context["topics"]), 3)
        self.assertContains(response_p2, "Разработка веб-приложения")

        response_bad_page = self.client.get(reverse("coursework:topic_list"), {"page": "abc"})
        self.assertEqual(response_bad_page.status_code, 200)
        self.assertEqual(response_bad_page.context["page_obj"].number, 1)

    def test_topic_list_search_filter_and_sort(self):
        response = self.client.get(reverse("coursework:topic_list"), {"q": "Telegram"})
        self.assertEqual(response.context["total_found"], 1)

        response_empty = self.client.get(reverse("coursework:topic_list"), {"q": "несуществующая тема 123"})
        self.assertEqual(response_empty.context["total_found"], 0)

        response_defended = self.client.get(reverse("coursework:topic_list"), {"status": "защищена"})
        self.assertEqual(response_defended.context["total_found"], 1)

        response_free = self.client.get(reverse("coursework:topic_list"), {"status": "свободна"})
        self.assertEqual(response_free.context["total_found"], 4)

        response_group = self.client.get(reverse("coursework:topic_list"), {"group": "ПИ-21-1"})
        self.assertEqual(response_group.context["total_found"], 2)

        response_sort_sup = self.client.get(reverse("coursework:topic_list"), {"sort": "supervisor"})
        self.assertEqual(response_sort_sup.status_code, 200)
        first_topic = list(response_sort_sup.context["topics"])[0]
        self.assertEqual(first_topic.supervisor.full_name, "Кузнецов Дмитрий Игоревич")

        response_bad_sort = self.client.get(reverse("coursework:topic_list"), {"sort": "invalid_col"})
        self.assertEqual(response_bad_sort.status_code, 200)
        self.assertEqual(response_bad_sort.context["sort"], "title")

        response_bad_sup = self.client.get(reverse("coursework:topic_list"), {"supervisor": "abc"})
        self.assertEqual(response_bad_sup.status_code, 200)
        self.assertIsNotNone(response_bad_sup.context["error"])

    def test_topic_detail_by_slug_and_id_redirect(self):
        response = self.client.get(self.t1.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "coursework/topic_detail.html")
        self.assertContains(response, "Разработка веб-приложения")
        self.assertContains(response, "Петрова Анна Сергеевна")

        response_redirect = self.client.get(
            reverse("coursework:topic_detail_by_id", kwargs={"pk": self.t1.pk})
        )
        self.assertRedirects(response_redirect, self.t1.get_absolute_url())

    def test_topic_detail_404(self):
        response = self.client.get(
            reverse("coursework:topic_detail", kwargs={"slug": "nesushchestvuyushchaya-tema-99999"})
        )
        self.assertEqual(response.status_code, 404)

        response_id = self.client.get(
            reverse("coursework:topic_detail_by_id", kwargs={"pk": 99999})
        )
        self.assertEqual(response_id.status_code, 404)

    def test_student_list_view(self):
        response = self.client.get(reverse("coursework:student_list"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "coursework/student_list.html")
        self.assertContains(response, "Иванов Иван Иванович")

        response_search = self.client.get(reverse("coursework:student_list"), {"q": "ПИ-21-2"})
        self.assertEqual(response_search.context["total_count"], 2)

    def test_supervisor_list_view_and_no_n_plus_1(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(reverse("coursework:supervisor_list"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "coursework/supervisor_list.html")
        self.assertContains(response, "Петрова Анна Сергеевна")
        self.assertContains(response, "Морозова Ольга Владимировна")
        self.assertContains(response, "Расширенный лимит")
        # Контекстный процессор (1) + руководители (1) + prefetch тем (1) = <= 4 запросов
        self.assertLessEqual(len(queries), 4)

    def test_active_topics_view(self):
        response = self.client.get(reverse("coursework:active_topics"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "coursework/active_topics.html")
        self.assertContains(response, "Разработка Telegram-бота")
        self.assertEqual(len(response.context["topics"]), 3)

    def test_available_topics_view(self):
        response = self.client.get(reverse("coursework:available"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "coursework/available.html")
        self.assertContains(response, "Анализ алгоритмов машинного обучения")
        self.assertEqual(len(response.context["topics"]), 4)

    def test_available_topics_filter_by_date_and_invalid_date(self):
        response = self.client.get(reverse("coursework:available"), {"date": "2026-12-15"})
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "coursework/available.html")
        self.assertEqual(len(response.context["topics"]), 2)

        response_invalid = self.client.get(reverse("coursework:available"), {"date": "не-дата"})
        self.assertEqual(response_invalid.status_code, 200)
        self.assertEqual(response_invalid.context["error"], "Укажите корректную дату.")
        self.assertEqual(len(response_invalid.context["topics"]), 0)

    def test_statistics_view(self):
        response = self.client.get(reverse("coursework:statistics"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "coursework/statistics.html")
        self.assertEqual(response.context["summary"]["total_topics"], 8)
        self.assertEqual(response.context["summary"]["free_topics"], 4)
        self.assertEqual(response.context["summary"]["active_topics"], 3)
        self.assertEqual(response.context["summary"]["defended_topics"], 1)
        self.assertIn("supervisor_limits", response.context)
        self.assertEqual(len(response.context["supervisor_stats"]), 4)
        names = [item["supervisor_name"] for item in response.context["supervisor_stats"]]
        self.assertIn("Морозова Ольга Владимировна", names)
        self.assertIn("status_stats", response.context)
        self.assertIn("busy_supervisors", response.context)
        self.assertIn("group_stats", response.context)

    def test_admin_panel_views(self):
        self.client.force_login(self.admin_user)
        admin_urls = [
            reverse("admin:index"),
            reverse("admin:coursework_student_changelist"),
            reverse("admin:coursework_supervisor_changelist"),
            reverse("admin:coursework_topic_changelist"),
            reverse("admin:coursework_statushistory_changelist"),
            reverse("admin:coursework_supervisor_change", args=[self.sup1.pk]),
            reverse("admin:coursework_topic_change", args=[self.t1.pk]),
        ]
        for url in admin_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, msg=f"Admin URL failed: {url}")

        # Проверка поиска и фильтрации в админке Topic
        resp_search = self.client.get(
            reverse("admin:coursework_topic_changelist"),
            {"q": "Петрова", "status__exact": Topic.Status.FREE},
        )
        self.assertEqual(resp_search.status_code, 200)
        self.assertContains(resp_search, "Разработка веб-приложения")


class CourseworkFormsTestCase(TestCase):
    """Тестирование Django Forms, ModelForm, валидации, загрузки изображений и CRUD (ПР11)."""

    def setUp(self):
        self.sup_limited = Supervisor.objects.create(
            full_name="Смирнов Алексей Петрович",
            degree="к.т.н.",
            position="доцент",
            email="smirnov_forms@example.com",
            max_topics=1,
        )
        self.sup_free = Supervisor.objects.create(
            full_name="Козлова Елена Викторовна",
            degree="д.т.н.",
            position="профессор",
            email="kozlova_forms@example.com",
            max_topics=5,
        )
        self.student_busy = Student.objects.create(
            full_name="Орлов Артём Олегович",
            group_name="ПИ-22-1",
            direction="Программная инженерия",
            email="orlov_forms@example.com",
        )
        self.student_free = Student.objects.create(
            full_name="Соколова Мария Денисовна",
            group_name="ИВТ-22-2",
            direction="Информатика и ВТ",
            email="sokolova_forms@example.com",
        )
        self.active_topic = Topic.objects.create(
            title="Аналитический сервис на Django",
            description="Активная тема для проверки ограничений и освобождения",
            supervisor=self.sup_limited,
            student=self.student_busy,
            status=Topic.Status.ASSIGNED,
            deadline=timezone.localdate() + timedelta(days=30),
        )
        self.free_topic = Topic.objects.create(
            title="Система рекомендаций на Python",
            description="Свободная тема для проверки редактирования",
            supervisor=self.sup_free,
            status=Topic.Status.FREE,
            deadline=timezone.localdate() + timedelta(days=45),
        )

    def _make_png_file(self, filename: str = "scheme.png") -> SimpleUploadedFile:
        buffer = BytesIO()
        img = Image.new("RGB", (12, 12), color=(40, 110, 210))
        img.save(buffer, format="PNG")
        return SimpleUploadedFile(
            filename,
            buffer.getvalue(),
            content_type="image/png",
        )

    def test_filter_forms_validation_and_choices(self):
        filter_form = TopicFilterForm()
        group_values = [choice[0] for choice in filter_form.fields["group"].choices]
        self.assertIn("ПИ-22-1", group_values)
        self.assertIn("ИВТ-22-2", group_values)

        invalid_avail = AvailableTopicsFilterForm(data={"date": "not-a-date"})
        self.assertFalse(invalid_avail.is_valid())
        self.assertEqual(invalid_avail.errors["date"][0], "Укажите корректную дату.")

    def test_topic_form_field_validators(self):
        past_date = timezone.localdate() - timedelta(days=1)
        form = TopicForm(
            data={
                "title": "Коротко",
                "description": "Описание",
                "supervisor": self.sup_free.pk,
                "deadline": past_date.isoformat(),
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("title", form.errors)
        self.assertIn("deadline", form.errors)

    def test_topic_create_get_and_post_free_and_assigned(self):
        get_resp = self.client.get(reverse("coursework:topic_create"))
        self.assertEqual(get_resp.status_code, 200)
        self.assertTemplateUsed(get_resp, "coursework/topic_form.html")
        self.assertContains(get_resp, 'enctype="multipart/form-data"')
        self.assertContains(get_resp, "csrfmiddlewaretoken")

        future_date = (timezone.localdate() + timedelta(days=14)).isoformat()
        resp_free = self.client.post(
            reverse("coursework:topic_create"),
            data={
                "title": "Мониторинг микросервисов на FastAPI",
                "description": "Свободная тема от свободного руководителя",
                "supervisor": self.sup_limited.pk,
                "deadline": future_date,
            },
        )
        created_free = Topic.objects.get(title="Мониторинг микросервисов на FastAPI")
        self.assertRedirects(resp_free, created_free.get_absolute_url())
        self.assertEqual(created_free.status, Topic.Status.FREE)
        self.assertIsNone(created_free.student)

        resp_assigned = self.client.post(
            reverse("coursework:topic_create"),
            data={
                "title": "Нейросетевая классификация документов",
                "description": "Сразу закрепляем за свободным студентом",
                "supervisor": self.sup_free.pk,
                "student": self.student_free.pk,
                "deadline": future_date,
            },
        )
        created_assigned = Topic.objects.get(
            title="Нейросетевая классификация документов"
        )
        self.assertRedirects(resp_assigned, created_assigned.get_absolute_url())
        self.assertEqual(created_assigned.status, Topic.Status.ASSIGNED)
        self.assertEqual(created_assigned.student, self.student_free)
        self.assertTrue(
            StatusHistory.objects.filter(
                topic=created_assigned,
                new_status=Topic.Status.ASSIGNED,
            ).exists()
        )

    def test_topic_create_business_rule_errors(self):
        future_date = (timezone.localdate() + timedelta(days=10)).isoformat()
        # Превышение лимита активных тем научного руководителя
        resp_quota = self.client.post(
            reverse("coursework:topic_create"),
            data={
                "title": "Платформа онлайн-тестирования студентов",
                "description": "Попытка занять сверх лимита max_topics=1",
                "supervisor": self.sup_limited.pk,
                "student": self.student_free.pk,
                "deadline": future_date,
            },
        )
        self.assertEqual(resp_quota.status_code, 200)
        self.assertTrue(resp_quota.context["form"].non_field_errors())
        self.assertContains(resp_quota, "уже достиг лимита активных тем")

        # Попытка назначить студента, уже имеющего активную тему
        resp_busy = self.client.post(
            reverse("coursework:topic_create"),
            data={
                "title": "Веб-каталог лабораторных работ кафедры",
                "description": "Попытка закрепить занятого студента",
                "supervisor": self.sup_free.pk,
                "student": self.student_busy.pk,
                "deadline": future_date,
            },
        )
        self.assertEqual(resp_busy.status_code, 200)
        self.assertTrue(resp_busy.context["form"].non_field_errors())
        self.assertContains(resp_busy, "уже есть активная курсовая тема")

    def test_topic_update_self_exclusion_and_404(self):
        resp_404 = self.client.get(
            reverse("coursework:topic_update", kwargs={"slug": "no-such-slug-999"})
        )
        self.assertEqual(resp_404.status_code, 404)

        future_date = (timezone.localdate() + timedelta(days=20)).isoformat()
        # Редактирование активной темы с тем же руководителем (при max_topics=1) и тем же студентом
        resp_ok = self.client.post(
            reverse("coursework:topic_update", kwargs={"slug": self.active_topic.slug}),
            data={
                "title": "Аналитический сервис на Django ORM",
                "description": "Обновлённое описание без смены участников",
                "supervisor": self.sup_limited.pk,
                "student": self.student_busy.pk,
                "deadline": future_date,
            },
        )
        self.assertRedirects(resp_ok, self.active_topic.get_absolute_url())
        self.active_topic.refresh_from_db()
        self.assertEqual(self.active_topic.title, "Аналитический сервис на Django ORM")

    def test_topic_release_post_get_405_and_csrf(self):
        release_url = reverse(
            "coursework:topic_release",
            kwargs={"slug": self.active_topic.slug},
        )
        resp_get = self.client.get(release_url)
        self.assertEqual(resp_get.status_code, 405)

        csrf_client = Client(enforce_csrf_checks=True)
        resp_no_csrf = csrf_client.post(release_url)
        self.assertEqual(resp_no_csrf.status_code, 403)

        resp_post = self.client.post(release_url)
        self.assertRedirects(resp_post, self.active_topic.get_absolute_url())
        self.active_topic.refresh_from_db()
        self.assertEqual(self.active_topic.status, Topic.Status.FREE)
        self.assertIsNone(self.active_topic.student)
        self.assertTrue(
            StatusHistory.objects.filter(
                topic=self.active_topic,
                old_status=Topic.Status.ASSIGNED,
                new_status=Topic.Status.FREE,
            ).exists()
        )

        # Освобождение уже свободной темы недоступно (404)
        resp_free_release = self.client.post(
            reverse("coursework:topic_release", kwargs={"slug": self.free_topic.slug})
        )
        self.assertEqual(resp_free_release.status_code, 404)

    def test_topic_image_upload_and_detail_display(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                uploaded = self._make_png_file("architecture.png")
                future_date = (timezone.localdate() + timedelta(days=25)).isoformat()
                resp = self.client.post(
                    reverse("coursework:topic_create"),
                    data={
                        "title": "Визуализация архитектуры распределённых систем",
                        "description": "Тема с прикреплённой схемой",
                        "supervisor": self.sup_free.pk,
                        "deadline": future_date,
                        "image": uploaded,
                    },
                )
                topic = Topic.objects.get(
                    title="Визуализация архитектуры распределённых систем"
                )
                self.assertRedirects(resp, topic.get_absolute_url())
                self.assertTrue(bool(topic.image))
                self.assertTrue(topic.image.name.startswith("topics/"))

                detail_resp = self.client.get(topic.get_absolute_url())
                self.assertEqual(detail_resp.status_code, 200)
                self.assertContains(detail_resp, topic.image.url)
