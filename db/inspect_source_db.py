"""Скрипт инспекции исходной базы данных SQLite из ПР7 (только чтение)."""

from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent.parent
SOURCE_DB = BASE_DIR / "data" / "coursework.sqlite"


def inspect_database() -> None:
    """Вывести структуру таблиц, столбцы, количество записей и проверить связи."""
    if not SOURCE_DB.exists():
        raise FileNotFoundError(f"Исходная база не найдена: {SOURCE_DB}")

    with sqlite3.connect(SOURCE_DB) as connection:
        connection.row_factory = sqlite3.Row
        tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        for (table_name,) in tables:
            print(f"\nТаблица: {table_name}")
            columns = connection.execute(f'PRAGMA table_info("{table_name}")').fetchall()
            print("Столбцы:")
            for column in columns:
                print(
                    f"  имя={column['name']}, "
                    f"тип={column['type']}, "
                    f"NOT NULL={column['notnull']}, "
                    f"PRIMARY KEY={column['pk']}"
                )
            count = connection.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0]
            print(f"Количество записей: {count}")

        broken_supervisors = connection.execute(
            """
            SELECT COUNT(*)
            FROM topics t
            LEFT JOIN supervisors sv ON t.supervisor_id = sv.id
            WHERE sv.id IS NULL
            """
        ).fetchone()[0]
        broken_students = connection.execute(
            """
            SELECT COUNT(*)
            FROM topics t
            LEFT JOIN students s ON t.student_id = s.id
            WHERE t.student_id IS NOT NULL AND s.id IS NULL
            """
        ).fetchone()[0]
        print("\nПроверка ссылочной целостности topics:")
        print(f"  Битых ссылок на supervisors: {broken_supervisors}")
        print(f"  Битых ссылок на students: {broken_students}")


if __name__ == "__main__":
    inspect_database()
