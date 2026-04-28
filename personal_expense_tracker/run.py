from __future__ import annotations

try:
    from personal_expense_tracker.app import create_app
    from personal_expense_tracker.app.config import DEFAULT_PORT
except ImportError:
    from app import create_app
    from app.config import DEFAULT_PORT


app = create_app()


if __name__ == "__main__":
    app.run(debug=True, port=DEFAULT_PORT)
