"""Формы фильтрации и CRUD-управления темами курсовых работ (ПР11)."""

from django import forms
from django.utils import timezone

from .models import Student, Supervisor, Topic

SORT_CHOICES = [
    ("title", "По названию (А–Я)"),
    ("-title", "По названию (Я–А)"),
    ("deadline", "По дедлайну"),
    ("status", "По статусу"),
    ("supervisor", "По руководителю"),
    ("newest", "Сначала новые"),
]


def validate_min_title_length(value: str) -> None:
    """Проверить, что название темы содержит не менее 10 значимых символов."""
    if len(value.strip()) < 10:
        raise forms.ValidationError(
            "Название темы должно содержать не менее 10 символов."
        )


class TopicFilterForm(forms.Form):
    """Форма поиска, фильтрации и сортировки каталога тем курсовых работ."""

    q = forms.CharField(
        label="Поиск",
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Поиск по названию или описанию...",
            }
        ),
    )
    status = forms.ChoiceField(
        label="Статус",
        required=False,
        choices=[],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    supervisor = forms.ModelChoiceField(
        label="Научный руководитель",
        required=False,
        queryset=Supervisor.objects.none(),
        empty_label="Все руководители",
        error_messages={"invalid_choice": "Указан некорректный научный руководитель."},
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    group = forms.ChoiceField(
        label="Группа студента",
        required=False,
        choices=[],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    sort = forms.ChoiceField(
        label="Сортировка",
        required=False,
        choices=SORT_CHOICES,
        initial="title",
        widget=forms.Select(
            attrs={"class": "form-select", "aria-label": "Сортировать по"}
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [("", "Все статусы"), *Topic.Status.choices]
        self.fields["supervisor"].queryset = Supervisor.objects.order_by("full_name")
        self.fields["supervisor"].label_from_instance = (
            lambda obj: f"{obj.full_name} ({obj.degree})"
        )
        groups = (
            Student.objects
            .values_list("group_name", flat=True)
            .distinct()
            .order_by("group_name")
        )
        self.fields["group"].choices = [("", "Все группы"), *[(g, g) for g in groups]]


class AvailableTopicsFilterForm(forms.Form):
    """Форма поиска свободных тем по дате дедлайна и ключевому слову."""

    date = forms.DateField(
        label="Крайний срок сдачи (до указанной даты):",
        required=False,
        help_text="Выберите дату дедлайна для фильтрации доступных тем",
        error_messages={"invalid": "Укажите корректную дату."},
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"type": "date", "class": "form-control"},
        ),
    )
    q = forms.CharField(
        label="Ключевое слово в теме:",
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Например: веб, ML, бот...",
            }
        ),
    )


class TopicForm(forms.ModelForm):
    """ModelForm для создания и редактирования тем курсовых работ."""

    class Meta:
        model = Topic
        fields = ["title", "description", "supervisor", "student", "deadline", "image"]
        labels = {
            "title": "Название темы",
            "description": "Описание и аннотация",
            "supervisor": "Научный руководитель",
            "student": "Закреплённый студент",
            "deadline": "Срок сдачи (дедлайн)",
            "image": "Иллюстрация / схема темы",
        }
        help_texts = {
            "title": "Минимум 10 символов. Сформулируйте предметную область и цель работы.",
            "student": "Оставьте пустым, если тема создаётся как свободная.",
            "deadline": "Укажите актуальную дату сдачи (не ранее сегодняшнего дня).",
            "image": "Поддерживаются изображения PNG, JPG, WEBP.",
        }
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Например: Разработка веб-платформы на Django",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Краткая аннотация, стек технологий и задачи работы...",
                }
            ),
            "supervisor": forms.Select(attrs={"class": "form-select"}),
            "student": forms.Select(attrs={"class": "form-select"}),
            "deadline": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "date", "class": "form-control"},
            ),
            "image": forms.ClearableFileInput(
                attrs={"class": "form-control", "accept": "image/*"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["title"].validators.append(validate_min_title_length)
        self.fields["supervisor"].queryset = Supervisor.objects.order_by("full_name")
        self.fields["supervisor"].empty_label = "Выберите научного руководителя"
        self.fields["student"].queryset = Student.objects.order_by(
            "group_name", "full_name"
        )
        self.fields["student"].empty_label = "— Не закреплён (свободная тема) —"

    def clean_title(self) -> str:
        """Нормализовать пробелы в названии темы."""
        title = " ".join((self.cleaned_data.get("title") or "").split())
        validate_min_title_length(title)
        return title

    def clean_deadline(self):
        """Запретить выбор даты сдачи в прошлом."""
        deadline = self.cleaned_data.get("deadline")
        if deadline is not None and deadline < timezone.localdate():
            raise forms.ValidationError("Срок сдачи не может быть в прошлом.")
        return deadline
