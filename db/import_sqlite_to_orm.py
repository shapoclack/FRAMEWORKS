"""Скрипт переноса данных из исходной базы ПР7 (SQLite) в базу Django ORM."""

from datetime import date
import os
from pathlib import Path
import sqlite3
import sys

import django
from django.db import transaction

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

SOURCE_DB = BASE_DIR / "data" / "coursework.sqlite"

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "coursework_project.settings")
django.setup()

from coursework.models import StatusHistory, Student, Supervisor, Topic  # noqa: E402


def main() -> None:
    """Прочитать записи из исходной SQLite-базы и перенести их через Django ORM."""
    if not SOURCE_DB.exists():
        raise FileNotFoundError(f"Исходная база не найдена: {SOURCE_DB}")

    with sqlite3.connect(SOURCE_DB) as connection:
        connection.row_factory = sqlite3.Row

        students = connection.execute(
            "SELECT id, full_name, group_name, direction, email FROM students ORDER BY id"
        ).fetchall()
        supervisors = connection.execute(
            "SELECT id, full_name, degree, position, email, max_topics FROM supervisors ORDER BY id"
        ).fetchall()
        topics = connection.execute(
            """
            SELECT id, title, description, supervisor_id, student_id, status, deadline
            FROM topics
            ORDER BY id
            """
        ).fetchall()
        history_rows = connection.execute(
            """
            SELECT id, topic_id, old_status, new_status, changed_by
            FROM status_history
            ORDER BY id
            """
        ).fetchall()

    with transaction.atomic():
        # Очищаем целевые таблицы предметной области в порядке зависимостей,
        # чтобы сохранить исходные первичные ключи и избежать конфликтов email
        # при наличии демонстрационных записей от seed_data.
        StatusHistory.objects.all().delete()
        Topic.objects.all().delete()
        Student.objects.all().delete()
        Supervisor.objects.all().delete()

        for row in students:
            Student.objects.update_or_create(
                pk=row["id"],
                defaults={
                    "full_name": row["full_name"],
                    "group_name": row["group_name"],
                    "direction": row["direction"] or "",
                    "email": row["email"],
                },
            )

        for row in supervisors:
            Supervisor.objects.update_or_create(
                pk=row["id"],
                defaults={
                    "full_name": row["full_name"],
                    "degree": row["degree"] or "",
                    "position": row["position"] or "",
                    "email": row["email"],
                    "max_topics": row["max_topics"],
                },
            )

        for row in topics:
            deadline_value = date.fromisoformat(row["deadline"]) if row["deadline"] else None
            Topic.objects.update_or_create(
                pk=row["id"],
                defaults={
                    "title": row["title"],
                    "description": row["description"] or "",
                    "supervisor_id": row["supervisor_id"],
                    "student_id": row["student_id"],
                    "status": row["status"],
                    "deadline": deadline_value,
                },
            )

        for row in history_rows:
            StatusHistory.objects.update_or_create(
                pk=row["id"],
                defaults={
                    "topic_id": row["topic_id"],
                    "old_status": row["old_status"],
                    "new_status": row["new_status"],
                    "changed_by": row["changed_by"] or "",
                },
            )

    print("Перенос данных завершён.")
    print(f"Студентов: {Student.objects.count()}")
    print(f"Руководителей: {Supervisor.objects.count()}")
    print(f"Тем: {Topic.objects.count()}")
    print(f"Записей истории статусов: {StatusHistory.objects.count()}")


if __name__ == "__main__":
    main()
