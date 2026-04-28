# Personal Expense Tracker

This project uses a more standard Flask package layout for a scalable app structure.

## Structure

```text
personal_expense_tracker/
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── db.py
│   ├── auth/
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── tracker/
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── static/
│   └── templates/
├── instance/
│   └── expenses.db
├── tests/
├── run.py
├── main.py
└── requirements.txt
```

## Features

- Dummy login page and protected dashboard
- Add, edit, delete, search, and filter expenses
- Monthly budget tracking
- Category summaries from SQL queries
- Excel export
- SQLite storage inside `instance/expenses.db`

## Run the project

```bash
pip install -r requirements.txt
python3 run.py
```

Then open `http://127.0.0.1:5001`

## Notes

- `run.py` is the standard entry point.
- `main.py` is kept as a compatibility runner.
- If an older root-level `expenses.db` exists, it is copied into `instance/expenses.db` automatically on first startup.
