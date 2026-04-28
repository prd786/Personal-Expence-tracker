from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from typing import Any

from flask import flash, g, redirect, render_template, request, send_file, url_for
from openpyxl import Workbook

from ..auth.routes import login_required
from ..db import get_db, parse_date, serialize_expense


def validate_expense_form(form: Any) -> tuple[dict[str, Any] | None, str | None]:
    title = form.get("title", "").strip()
    category = form.get("category", "").strip() or "Other"
    date_value = form.get("date", "").strip()
    amount_value = form.get("amount", "").strip()

    if not title:
        return None, "Please enter an expense title."

    try:
        expense_date = parse_date(date_value).strftime("%Y-%m-%d")
    except ValueError:
        return None, "Please choose a valid date."

    try:
        amount = float(amount_value)
    except ValueError:
        return None, "Amount must be a valid number."

    if amount <= 0:
        return None, "Amount must be greater than zero."

    return {
        "title": title,
        "category": category,
        "expense_date": expense_date,
        "amount": amount,
    }, None


def validate_budget_form(form: Any) -> tuple[float | None, str | None]:
    amount_value = form.get("budget_amount", "").strip()

    try:
        amount = float(amount_value)
    except ValueError:
        return None, "Monthly budget must be a valid number."

    if amount <= 0:
        return None, "Monthly budget must be greater than zero."

    return amount, None


def fetch_expenses(user_id: int, selected_category: str, query_text: str) -> list[dict[str, Any]]:
    sql = """
        SELECT id, title, category, expense_date, amount, created_at
        FROM expenses
        WHERE user_id = ?
    """
    params: list[Any] = [user_id]

    if selected_category:
        sql += " AND category = ?"
        params.append(selected_category)

    if query_text:
        like_term = f"%{query_text}%"
        sql += " AND (title LIKE ? OR category LIKE ?)"
        params.extend([like_term, like_term])

    sql += " ORDER BY expense_date DESC, datetime(created_at) DESC, id DESC"
    rows = get_db().execute(sql, params).fetchall()
    return [serialize_expense(row) for row in rows]


def build_summary(user_id: int) -> dict[str, Any]:
    database = get_db()
    current_month_key = date.today().strftime("%Y-%m")
    totals = database.execute(
        """
        SELECT
            COUNT(*) AS entry_count,
            COALESCE(SUM(amount), 0) AS total_amount,
            COALESCE(AVG(amount), 0) AS average_amount
        FROM expenses
        WHERE user_id = ?
        """,
        (user_id,),
    ).fetchone()

    categories = [
        row["category"]
        for row in database.execute(
            """
            SELECT DISTINCT category
            FROM expenses
            WHERE user_id = ?
            ORDER BY category ASC
            """,
            (user_id,),
        ).fetchall()
    ]

    top_category = database.execute(
        """
        SELECT category, SUM(amount) AS total_amount
        FROM expenses
        WHERE user_id = ?
        GROUP BY category
        ORDER BY total_amount DESC, category ASC
        LIMIT 1
        """,
        (user_id,),
    ).fetchone()

    category_breakdown_rows = database.execute(
        """
        SELECT category, COUNT(*) AS entry_count, SUM(amount) AS total_amount
        FROM expenses
        WHERE user_id = ?
        GROUP BY category
        ORDER BY total_amount DESC, category ASC
        """,
        (user_id,),
    ).fetchall()

    recent_items = [
        serialize_expense(row)
        for row in database.execute(
            """
            SELECT id, title, category, expense_date, amount, created_at
            FROM expenses
            WHERE user_id = ?
            ORDER BY expense_date DESC, datetime(created_at) DESC, id DESC
            LIMIT 5
            """,
            (user_id,),
        ).fetchall()
    ]

    monthly_rows = database.execute(
        """
        SELECT substr(expense_date, 1, 7) AS month_key, SUM(amount) AS total_amount
        FROM expenses
        WHERE user_id = ?
        GROUP BY month_key
        ORDER BY month_key DESC
        LIMIT 6
        """,
        (user_id,),
    ).fetchall()

    monthly_budget_row = database.execute(
        """
        SELECT amount
        FROM user_monthly_budgets
        WHERE user_id = ? AND month_key = ?
        """,
        (user_id, current_month_key),
    ).fetchone()

    current_month_totals = database.execute(
        """
        SELECT
            COUNT(*) AS entry_count,
            COALESCE(SUM(amount), 0) AS total_amount
        FROM expenses
        WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
        """,
        (user_id, current_month_key),
    ).fetchone()

    monthly_budget = float(monthly_budget_row["amount"]) if monthly_budget_row else 0.0
    monthly_spend = float(current_month_totals["total_amount"] or 0.0)
    monthly_count = int(current_month_totals["entry_count"] or 0)
    monthly_remaining = monthly_budget - monthly_spend
    monthly_progress = min((monthly_spend / monthly_budget) * 100, 100.0) if monthly_budget > 0 else 0.0

    return {
        "total": float(totals["total_amount"] or 0.0),
        "count": int(totals["entry_count"] or 0),
        "average": float(totals["average_amount"] or 0.0),
        "current_month_label": datetime.strptime(current_month_key, "%Y-%m").strftime("%B %Y"),
        "monthly_budget": monthly_budget,
        "monthly_spend": monthly_spend,
        "monthly_remaining": monthly_remaining,
        "monthly_count": monthly_count,
        "monthly_progress": monthly_progress,
        "categories": categories,
        "top_category": top_category["category"] if top_category else "No data",
        "top_category_amount": float(top_category["total_amount"]) if top_category else 0.0,
        "recent_items": recent_items,
        "monthly_breakdown": [
            {
                "label": datetime.strptime(row["month_key"], "%Y-%m").strftime("%b %Y"),
                "amount": float(row["total_amount"]),
            }
            for row in monthly_rows
        ],
        "category_breakdown": [
            {
                "category": row["category"],
                "count": int(row["entry_count"]),
                "amount": float(row["total_amount"]),
            }
            for row in category_breakdown_rows
        ],
    }


def get_expense_by_id(user_id: int, expense_id: int) -> dict[str, Any] | None:
    row = get_db().execute(
        """
        SELECT id, title, category, expense_date, amount, created_at
        FROM expenses
        WHERE id = ? AND user_id = ?
        """,
        (expense_id, user_id),
    ).fetchone()
    return serialize_expense(row) if row else None


def register_tracker_routes(app) -> None:
    @app.route("/dashboard", methods=["GET"])
    @login_required
    def dashboard():
        selected_category = request.args.get("category", "").strip()
        query_text = request.args.get("q", "").strip()
        edit_id = request.args.get("edit", type=int)

        return render_template(
            "dashboard.html",
            expenses=fetch_expenses(g.user["id"], selected_category, query_text),
            summary=build_summary(g.user["id"]),
            selected_category=selected_category,
            query=query_text,
            today=date.today().strftime("%Y-%m-%d"),
            editing_expense=get_expense_by_id(g.user["id"], edit_id) if edit_id else None,
        )

    @app.route("/add", methods=["POST"])
    @login_required
    def add_expense():
        payload, error_message = validate_expense_form(request.form)
        if error_message:
            flash(error_message, "error")
            return redirect(url_for("dashboard"))

        get_db().execute(
            """
            INSERT INTO expenses (user_id, title, category, expense_date, amount)
            VALUES (:user_id, :title, :category, :expense_date, :amount)
            """,
            {**payload, "user_id": g.user["id"]},
        )
        get_db().commit()
        flash("Expense added successfully.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/budget", methods=["POST"])
    @login_required
    def save_budget():
        budget_amount, error_message = validate_budget_form(request.form)
        if error_message:
            flash(error_message, "error")
            return redirect(url_for("dashboard"))

        current_month_key = date.today().strftime("%Y-%m")
        get_db().execute(
            """
            INSERT INTO user_monthly_budgets (user_id, month_key, amount, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, month_key) DO UPDATE SET
                amount = excluded.amount,
                updated_at = CURRENT_TIMESTAMP
            """,
            (g.user["id"], current_month_key, budget_amount),
        )
        get_db().commit()
        flash("Monthly budget saved successfully.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/edit/<int:expense_id>", methods=["POST"])
    @login_required
    def edit_expense(expense_id: int):
        payload, error_message = validate_expense_form(request.form)
        if error_message:
            flash(error_message, "error")
            return redirect(url_for("dashboard", edit=expense_id))

        cursor = get_db().execute(
            """
            UPDATE expenses
            SET title = :title,
                category = :category,
                expense_date = :expense_date,
                amount = :amount
            WHERE id = :id AND user_id = :user_id
            """,
            {**payload, "id": expense_id, "user_id": g.user["id"]},
        )
        get_db().commit()

        if cursor.rowcount == 0:
            flash("Expense not found.", "error")
        else:
            flash("Expense updated successfully.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/delete/<int:expense_id>", methods=["POST"])
    @login_required
    def delete_expense(expense_id: int):
        cursor = get_db().execute(
            "DELETE FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, g.user["id"]),
        )
        get_db().commit()

        if cursor.rowcount == 0:
            flash("Expense not found.", "error")
        else:
            flash("Expense deleted.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/export/excel", methods=["GET"])
    @login_required
    def export_excel():
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Expenses"
        sheet.append(["ID", "Title", "Category", "Date", "Amount", "Created At"])

        rows = get_db().execute(
            """
            SELECT id, title, category, expense_date, amount, created_at
            FROM expenses
            WHERE user_id = ?
            ORDER BY expense_date DESC, datetime(created_at) DESC, id DESC
            """,
            (g.user["id"],),
        ).fetchall()

        for row in rows:
            sheet.append(
                [
                    row["id"],
                    row["title"],
                    row["category"],
                    row["expense_date"],
                    row["amount"],
                    row["created_at"],
                ]
            )

        for column in ("A", "B", "C", "D", "E", "F"):
            sheet.column_dimensions[column].width = 20

        output = BytesIO()
        workbook.save(output)
        output.seek(0)

        filename = f"expense_report_{date.today().strftime('%Y%m%d')}.xlsx"
        return send_file(
            output,
            as_attachment=True,
            download_name=filename,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
