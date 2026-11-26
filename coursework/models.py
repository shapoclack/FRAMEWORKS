"""Модели предметной области системы учета тем курсовых работ.

Сущности соответствуют спроектированной схеме базы данных (ПР3) и
расширены возможностями Django ORM (ПР10):
- Студенты (Student)
- Научные руководители (Supervisor) с вычисляемым полем GeneratedField
- Темы курсовых работ (Topic) с TextChoices, пользовательским менеджером и slug
- История изменения статусов тем (StatusHistory)
"""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Case, Value, When
from django.urls import reverse
from django.utils.text import slugify
from unidecode import unidecode


class Student(models.Model):
    """Студент, выполняющий курсовую работу."""

    full_name = models.CharField(
        "ФИО студента",
        max_length=150,
        help_text="Фамилия, имя и отчество студента",
    )
    group_name = models.CharField(
        "Учебная группа",
        max_length=20,
        help_text="Например: ПИ-21-1",
    )
    direction = models.CharField(
        "Направление подготовки",
        max_length=200,
        blank=True,
        default="",
        help_text="Например: Программная инженерия",
    )
    email = models.EmailField(
        "Электронная почта",
        max_length=100,
        unique=True,
    )
    created_at = models.DateTimeField(
        "Дата добавления",
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Студент"
        verbose_name_plural = "Студенты"
        ordering = ["full_name"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.group_name})"


class Supervisor(models.Model):
    """Научный руководитель курсовых работ."""

    full_name = models.CharField(
        "ФИО руководителя",
        max_length=150,
        help_text="Фамилия, имя и отчество преподавателя",
    )
    degree = models.CharField(
        "Учёная степень",
        max_length=50,
        blank=True,
        default="",
        help_text="Например: к.т.н., д.т.н.",
    )
    position = models.CharField(
        "Должность",
        max_length=100,
        blank=True,
        default="",
        help_text="Например: доцент, профессор",
    )
    email = models.EmailField(
        "Электронная почта",
        max_length=100,
        unique=True,
    )
    max_topics = models.PositiveSmallIntegerField(
        "Максимум тем",
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
        help_text="Лимит тем, которые может вести руководитель (от 1 до 20)",
    )
    is_high_capacity = models.GeneratedField(
        expression=Case(
            When(max_topics__gte=5, then=Value(True)),
            default=Value(False),
            output_field=models.BooleanField(),
        ),
        output_field=models.BooleanField(),
        db_persist=True,
        verbose_name="Расширенный лимит тем",
    )
    created_at = models.DateTimeField(
        "Дата добавления",
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Научный руководитель"
        verbose_name_plural = "Научные руководители"
        ordering = ["full_name"]

    def __str__(self) -> str:
        degree_part = f" ({self.degree})" if self.degree else ""
        return f"{self.full_name}{degree_part}"

    @property
    def active_topics_count(self) -> int:
        """Количество активных тем (закреплена, на проверке, защищена)."""
        prefetched = getattr(self, "_prefetched_objects_cache", {})
        if "topics" in prefetched:
            return sum(
                1 for topic in self.topics.all() if topic.status != Topic.Status.FREE
            )
        return self.topics.exclude(status=Topic.Status.FREE).count()

    @property
    def available_slots(self) -> int:
        """Количество оставшихся доступных мест для ведения тем."""
        return max(0, self.max_topics - self.active_topics_count)


class TopicQuerySet(models.QuerySet):
    """Пользовательский QuerySet для типовых выборок тем курсовых работ."""

    def free(self):
        """Свободные темы без закреплённого студента."""
        return self.filter(
            status=self.model.Status.FREE,
            student__isnull=True,
        )

    def active(self):
        """Активные темы в процессе выполнения (закреплена или на проверке)."""
        return self.filter(
            status__in=[self.model.Status.ASSIGNED, self.model.Status.IN_REVIEW],
        )

    def in_review(self):
        """Темы, находящиеся на проверке у руководителя."""
        return self.filter(status=self.model.Status.IN_REVIEW)

    def defended(self):
        """Защищённые темы курсовых работ."""
        return self.filter(status=self.model.Status.DEFENDED)

    def before_deadline(self, target_date):
        """Темы с дедлайном не позднее указанной даты."""
        return self.filter(deadline__lte=target_date)


class TopicManager(models.Manager.from_queryset(TopicQuerySet)):
    """Менеджер модели Topic с методами TopicQuerySet."""

    pass


class Topic(models.Model):
    """Тема курсовой работы."""

    class Status(models.TextChoices):
        """Допустимые статусы темы курсовой работы."""

        FREE = "свободна", "Свободна"
        ASSIGNED = "закреплена", "Закреплена"
        IN_REVIEW = "на проверке", "На проверке"
        DEFENDED = "защищена", "Защищена"

    # Совместимость со старыми константами
    STATUS_FREE = Status.FREE
    STATUS_ASSIGNED = Status.ASSIGNED
    STATUS_IN_REVIEW = Status.IN_REVIEW
    STATUS_DEFENDED = Status.DEFENDED
    STATUS_CHOICES = Status.choices

    title = models.CharField(
        "Название темы",
        max_length=300,
        help_text="Формулировка темы курсовой работы",
    )
    slug = models.SlugField(
        "URL-идентификатор",
        max_length=180,
        unique=True,
        editable=False,
    )
    description = models.TextField(
        "Описание темы",
        blank=True,
        default="",
        help_text="Аннотация, стек технологий и задачи работы",
    )
    supervisor = models.ForeignKey(
        Supervisor,
        on_delete=models.RESTRICT,
        related_name="topics",
        verbose_name="Научный руководитель",
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="topics",
        verbose_name="Студент",
    )
    status = models.CharField(
        "Статус темы",
        max_length=20,
        choices=Status.choices,
        default=Status.FREE,
    )
    deadline = models.DateField(
        "Срок сдачи",
        null=True,
        blank=True,
    )
    image = models.ImageField(
        "Иллюстрация",
        upload_to="topics/",
        blank=True,
        null=True,
        help_text="Изображение или схема к теме (необязательно)",
    )
    created_at = models.DateTimeField(
        "Дата добавления",
        auto_now_add=True,
    )

    objects = TopicManager()

    class Meta:
        verbose_name = "Тема курсовой работы"
        verbose_name_plural = "Темы курсовых работ"
        ordering = ["-created_at", "title"]

    def __str__(self) -> str:
        return self.title

    def _build_slug(self) -> str:
        """Сформировать транслитерированный slug с первичным ключом."""
        transliterated_title = unidecode(self.title)
        base_slug = slugify(transliterated_title)[:160].rstrip("-") or "topic"
        return f"{base_slug}-{self.pk}"

    def save(self, *args, **kwargs):
        """Сохранить тему и автоматически сформировать slug, если он ещё не задан."""
        if not self.slug:
            if self.pk:
                self.slug = self._build_slug()
            else:
                super().save(*args, **kwargs)
                self.slug = self._build_slug()
                super().save(update_fields=["slug"])
                return
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        """Вернуть URL детальной страницы темы по её slug."""
        return reverse("coursework:topic_detail", kwargs={"slug": self.slug})

    def release(self, changed_by: str = "Пользователь") -> None:
        """Освободить тему: снять закрепление за студентом и вернуть статус FREE без удаления."""
        old_status = self.status
        self.status = self.Status.FREE
        self.student = None
        self.save(update_fields=["status", "student"])
        if old_status != self.Status.FREE:
            StatusHistory.objects.create(
                topic=self,
                old_status=old_status,
                new_status=self.Status.FREE,
                changed_by=changed_by,
            )

    @property
    def is_available(self) -> bool:
        """Доступна ли тема для закрепления."""
        return self.status == self.Status.FREE and self.student is None

    @property
    def status_badge_class(self) -> str:
        """CSS-класс Bootstrap для красивого отображения статуса."""
        mapping = {
            self.Status.FREE: "success",
            self.Status.ASSIGNED: "primary",
            self.Status.IN_REVIEW: "warning text-dark",
            self.Status.DEFENDED: "secondary",
        }
        return mapping.get(self.status, "info")


class StatusHistory(models.Model):
    """Аудит изменения статусов тем курсовых работ."""

    topic = models.ForeignKey(
        Topic,
        on_delete=models.CASCADE,
        related_name="status_history",
        verbose_name="Тема курсовой работы",
    )
    old_status = models.CharField(
        "Предыдущий статус",
        max_length=20,
    )
    new_status = models.CharField(
        "Новый статус",
        max_length=20,
    )
    changed_at = models.DateTimeField(
        "Дата изменения",
        auto_now_add=True,
    )
    changed_by = models.CharField(
        "Кем изменено",
        max_length=100,
        blank=True,
        default="",
    )

    class Meta:
        verbose_name = "История статуса"
        verbose_name_plural = "История статусов"
        ordering = ["-changed_at"]

    def __str__(self) -> str:
        return f"{self.topic.title}: {self.old_status} → {self.new_status}"
