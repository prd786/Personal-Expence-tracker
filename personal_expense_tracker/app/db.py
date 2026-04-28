from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import date, datetime
from typing import Any

from flask import Flask, g
from werkzeug.security import generate_password_hash

from .config import (
    DATABASE_FILE,
    DEMO_USER_EMAIL,
    DEMO_USER_NAME,
    DEMO_USER_PASSWORD,
    INSTANCE_DIR,
    JSON_DATA_FILE,
    LEGACY_DATABASE_FILE,
)


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        connection = sqlite3.connect(DATABASE_FILE)
        connection.row_factory = sqlite3.Row
        g.db = connection
    return g.db


def close_db(_: Any = None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def normalize_json_item(raw_expense: dict[str, Any]) -> dict[str, Any] | None:
    raw_date = str(raw_expense.get("date", "")).strip()
    parsed_date = None

    for date_format in ("%Y-%m-%d", "%d-%m-%Y"):
        try:
            parsed_date = datetime.strptime(raw_date, date_format).date()
            break
        except ValueError:
            continue

    if parsed_date is None:
        return None

    title = str(raw_expense.get("title", "")).strip()
    category = str(raw_expense.get("category", "Other")).strip() or "Other"

    try:
        amount = float(raw_expense.get("amount", 0))
    except (TypeError, ValueError):
        return None

    if not title or amount <= 0:
        return None

    return {
        "title": title,
        "category": category,
        "expense_date": parsed_date.strftime("%Y-%m-%d"),
        "amount": amount,
    }


def load_json_expenses() -> list[dict[str, Any]]:
    if not JSON_DATA_FILE.exists():
        return []

    try:
        with JSON_DATA_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except json.JSONDecodeError:
        return []

    if not isinstance(data, list):
        return []

    normalized: list[dict[str, Any]] = []
    for item in data:
        if isinstance(item, dict):
            prepared = normalize_json_item(item)
            if prepared:
                normalized.append(prepared)
    return normalized


def ensure_column(database: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in database.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        database.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def serialize_expense(row: sqlite3.Row) -> dict[str, Any]:
    expense_date = datetime.strptime(row["expense_date"], "%Y-%m-%d").date()
    return {
        "id": row["id"],
        "title": row["title"],
        "category": row["category"],
        "date": row["expense_date"],
        "display_date": expense_date.strftime("%d %b %Y"),
        "amount": float(row["amount"]),
        "created_at": row["created_at"],
    }


def get_user_by_id(user_id: int | None) -> sqlite3.Row | None:
    if user_id is None:
        return None
    return get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def get_user_by_email(email: str) -> sqlite3.Row | None:
    return get_db().execute(
        "SELECT * FROM users WHERE lower(email) = lower(?)",
        (email.strip(),),
    ).fetchone()


def ensure_demo_user(database: sqlite3.Connection) -> sqlite3.Row:
    password_hash = generate_password_hash(DEMO_USER_PASSWORD)
    database.execute(
        """
        INSERT OR IGNORE INTO users (full_name, email, password_hash)
        VALUES (?, ?, ?)
        """,
        (DEMO_USER_NAME, DEMO_USER_EMAIL, password_hash),
    )
    user = database.execute(
        """
        SELECT *
        FROM users
        WHERE trim(lower(email)) = trim(lower(?))
        ORDER BY id ASC
        LIMIT 1
        """,
        (DEMO_USER_EMAIL,),
    ).fetchone()

    if user is None:
        user = database.execute("SELECT * FROM users ORDER BY id ASC LIMIT 1").fetchone()

    if user is None:
        raise RuntimeError("Could not prepare the demo login user.")

    database.execute(
        """
        UPDATE users
        SET full_name = ?, email = ?, password_hash = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (DEMO_USER_NAME, DEMO_USER_EMAIL, password_hash, user["id"]),
    )
    return database.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()


def initialize_database() -> None:
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    if not DATABASE_FILE.exists() and LEGACY_DATABASE_FILE.exists():
        shutil.copy2(LEGACY_DATABASE_FILE, DATABASE_FILE)

    database = sqlite3.connect(DATABASE_FILE)
    database.row_factory = sqlite3.Row
    try:
        database.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT,
                google_id TEXT UNIQUE,
                facebook_id TEXT UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        database.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                expense_date TEXT NOT NULL,
                amount REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        ensure_column(database, "expenses", "user_id", "INTEGER REFERENCES users(id)")
        database.execute(
            """
            CREATE TABLE IF NOT EXISTS user_monthly_budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                month_key TEXT NOT NULL,
                amount REAL NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, month_key),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """
        )
        database.execute(
            "CREATE INDEX IF NOT EXISTS idx_expenses_user_date ON expenses(user_id, expense_date)"
        )

        demo_user = ensure_demo_user(database)
        existing_count = database.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
        if existing_count == 0:
            records = load_json_expenses()
            if records:
                database.executemany(
                    """
                    INSERT INTO expenses (title, category, expense_date, amount)
                    VALUES (:title, :category, :expense_date, :amount)
                    """,
                    records,
                )
        database.execute(
            """
            UPDATE expenses
            SET user_id = ?
            WHERE user_id IS NULL
            """,
            (demo_user["id"],),
        )
        database.commit()
    finally:
        database.close()


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
