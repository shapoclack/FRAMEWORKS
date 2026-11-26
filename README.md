# Система учета тем курсовых работ

Веб-приложение на фреймворке **Django** с интерфейсом на **Bootstrap 5**, предназначенное для централизованного учета, распределения и контроля статусов выполнения курсовых работ между студентами и научными руководителями кафедры.

Проект разработан в рамках сквозного курса практических работ:
- **ПР1–ПР3:** Консольное приложение, ООП-модели, JSON-хранилище, реляционное проектирование;
- **ПР5–ПР6:** Архитектура Django (MVT), маршрутизация HTTP, шаблонизатор DTL, статические файлы и Bootstrap 5;
- **ПР7:** Слой реляционной СУБД **SQLite**, схема `sql/schema.sql`, перенос данных из JSON и каталог SQL-запросов `sql/queries.sql`;
- **ПР9:** Перевод слоя доступа к данным на **Django ORM**, миграции, перенос данных из `data/coursework.sqlite` в `db.sqlite3`, фильтрация, сортировка и пагинация (`Paginator`);
- **ПР10:** Настройка административной панели **Django Admin** (`ModelAdmin`, `TabularInline`, локализация, массовые действия, `list_editable`, `list_select_related`, `autocomplete_fields`, `date_hierarchy`), развитие моделей (`TextChoices`, `TopicQuerySet` / `TopicManager`, `GeneratedField`, транслитерированный `slug` через `Unidecode`, `get_absolute_url()`), контекстный процессор `coursework_context` и анализ SQL-запросов через **Django Debug Toolbar**;
- **ПР11 (Текущий этап):** Пользовательские и модельные формы **Django Forms** (`TopicFilterForm`, `AvailableTopicsFilterForm`, `TopicForm`), кастомная серверная валидация (длина названия, дедлайн не в прошлом, квота научного руководителя и отсутствие дублирующей активной темы у студента через `non_field_errors`), CRUD-представления (`topic_create`, `topic_update`, `@require_POST topic_release`), загрузка и отображение изображений (`ImageField` + `Pillow`, `MEDIA_URL` / `MEDIA_ROOT`).

---

## 1. Технологии

- **Python** 3.13
- **Django** 6.1 (MVT, Django ORM, Django Forms / `ModelForm`, Django Admin, миграции, `Paginator`, `GeneratedField`, `TextChoices`)
- **Pillow** — обработка и загрузка изображений в `ImageField` (`Topic.image`)
- **Django Debug Toolbar** — отладка и анализ SQL-запросов при `DEBUG = True`
- **Unidecode** — транслитерация кириллических названий тем в URL-идентификаторы `slug`
- **SQLite** — целевая база данных `db.sqlite3` (управляется миграциями Django, не включается в Git согласно `.gitignore`)
- **Bootstrap** 5.3 + Bootstrap Icons
- **pytest**, **Django TestCase**, **flake8**

---

## 2. Модели данных и связи (`coursework/models.py`)

Структура данных описана моделями Django и управляется миграциями (`coursework/migrations/0001_initial.py` – `0005_topic_image.py`):

1. **`Student`** — студент, выполняющий курсовую работу:
   - поля: `full_name`, `group_name`, `direction`, `email` (`unique=True`), `created_at`.
2. **`Supervisor`** — научный руководитель:
   - поля: `full_name`, `degree`, `position`, `email` (`unique=True`), `max_topics` (от 1 до 20), `created_at`;
   - вычисляемое поле БД (`GeneratedField`, `db_persist=True`): `is_high_capacity` (`True` при `max_topics >= 5`);
   - вычисляемые свойства: `active_topics_count` (использует предзагруженный кэш `topics` при наличии либо `exclude(status=Topic.Status.FREE)`), `available_slots`.
3. **`Topic`** — тема курсовой работы:
   - перечисление статусов `Topic.Status(models.TextChoices)`: `FREE`, `ASSIGNED`, `IN_REVIEW`, `DEFENDED`;
   - пользовательский `TopicQuerySet` и менеджер `TopicManager` (`free()`, `active()`, `in_review()`, `defended()`, `before_deadline()`);
   - поля: `title`, `slug` (`SlugField(unique=True, editable=False)` с автоматической транслитерацией и `pk`), `description`, `status`, `deadline`, `image` (`ImageField`, `upload_to="topics/"`), `created_at`;
   - методы `get_absolute_url()` (`/coursework/topics/<slug>/`) и `release()` (освобождение темы без удаления с записью в аудит);
   - связи: `supervisor` (`ForeignKey`, `on_delete=models.RESTRICT`), `student` (`ForeignKey`, `on_delete=models.SET_NULL`, `null=True`, `blank=True`).
4. **`StatusHistory`** — аудит изменения статусов тем:
   - поля: `old_status`, `new_status`, `changed_at`, `changed_by`;
   - связь: `topic` (`ForeignKey`, `on_delete=models.CASCADE`).

---

## 3. Административная панель Django (`coursework/admin.py`)

- Локализованы названия приложений (`CoreConfig.verbose_name`, `CourseworkConfig.verbose_name`), моделей и полей (`LANGUAGE_CODE = 'ru-ru'`, `TIME_ZONE = 'Europe/Moscow'`).
- Зарегистрированы все модели предметной области:
  - `StudentAdmin`: табличный список с аннотированным количеством тем (`get_queryset` + `Count`), поиск, фильтрация, `readonly_fields`, встроенные формы `StudentTopicInline`.
  - `SupervisorAdmin`: редактирование `max_topics` в списке (`list_editable`), отображение вычисляемого поля `is_high_capacity`, аннотация `active_topics_admin`, встроенные формы `SupervisorTopicInline`.
  - `TopicAdmin`: `list_select_related = ("supervisor", "student")`, поиск по связанным полям (`supervisor__full_name`, `student__full_name`, `student__group_name`), `date_hierarchy = "deadline"`, `autocomplete_fields`, `view_on_site = True`, столбец `site_link` через `get_absolute_url()`, встроенный аудит `StatusHistoryInline` и массовые действия (`mark_as_in_review`, `mark_as_defended`, `reset_to_free`).
  - `StatusHistoryAdmin`: `list_select_related = ("topic",)`, фильтрация, поиск и поля только для чтения.

---

## 4. Структура проекта

```text
COURSEWORK/
├── coursework_project/       # Конфигурация проекта Django (settings.py, urls.py, Debug Toolbar)
├── core/                     # Приложение общих страниц (Главная, О проекте, HTTP & Web)
│   ├── apps.py               # Локализация имени приложения в админке
│   ├── views.py              # Главная страница на Django ORM (aggregate, count, select_related)
│   └── urls.py
├── coursework/               # Приложение предметной области
│   ├── apps.py               # Локализация имени приложения в админке
│   ├── models.py             # Модели, TextChoices, TopicQuerySet, GeneratedField, slug, get_absolute_url, image, release()
│   ├── forms.py              # Формы фильтрации (TopicFilterForm, AvailableTopicsFilterForm) и TopicForm
│   ├── admin.py              # Настройки ModelAdmin, Inline, actions, list_editable, autocomplete
│   ├── context_processors.py # Контекстный процессор coursework_context (site_name, счётчики тем)
│   ├── migrations/           # Миграции 0001..0005 (включая populate_topic_slugs и topic_image)
│   ├── views.py              # Представления ORM + CRUD через формы (topic_create, topic_update, topic_release)
│   ├── urls.py               # Маршруты: topics/create/, topics/<slug>/edit/, topics/<slug>/release/, topics/<slug>/
│   ├── tests.py              # Автотесты моделей, админки, форм, загрузки медиа и ORM-представлений
│   └── management/commands/  # Команда seed_data для демонстрационного наполнения
├── templates/                # HTML-шаблоны Bootstrap 5 (используют get_absolute_url и coursework_context)
├── db/                       # Скрипты работы с SQLite и переноса данных в ORM
├── sql/                      # SQL-слой ПР7 (сохранён как предыдущая реализация)
├── data/                     # Исходные данные ПР7 (coursework.sqlite, coursework_backup.sqlite, *.json)
├── tests/                    # Модульные и SQL-тесты pytest (22 теста)
├── manage.py
├── pytest.ini
├── .flake8
└── requirements.txt
```

---

## 5. Запуск проекта и наполнение базы данных

### 1. Клонирование и виртуальное окружение
```bash
git clone <адрес репозитория>
cd COURSEWORK
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
```

### 2. Установка зависимостей
```bash
pip install -r requirements.txt
```

### 3. Применение миграций и создание суперпользователя
```bash
python manage.py migrate
python manage.py createsuperuser
```

### 4. Наполнение и перенос данных
Перенос данных из исходной базы ПР7 (`data/coursework.sqlite`) в целевую базу Django (`db.sqlite3`):
```bash
python db/inspect_source_db.py
python db/import_sqlite_to_orm.py
```
Либо наполнение демонстрационными данными:
```bash
python manage.py seed_data
```

### 5. Запуск сервера разработки
```bash
python manage.py runserver
```
- Пользовательский интерфейс: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- Административная панель: [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/)

---

## 6. Проверки качества проекта

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py showmigrations
python manage.py test
pytest -v
flake8 . --extend-exclude=venv
```

---

## 7. Автор

Фролов Кирилл Иванович
