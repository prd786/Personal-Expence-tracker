from __future__ import annotations

import os
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
INSTANCE_DIR = PROJECT_ROOT / "instance"

JSON_DATA_FILE = PROJECT_ROOT / "newfile.json"
DATABASE_FILE = INSTANCE_DIR / "expenses.db"
LEGACY_DATABASE_FILE = PROJECT_ROOT / "expenses.db"

SECRET_KEY = os.environ.get("SECRET_KEY", "expense-tracker-dev-key")
DEFAULT_PORT = int(os.environ.get("PORT", 5001))

DEMO_USER_NAME = "Demo User"
DEMO_USER_EMAIL = "demo@moneynote.app"
DEMO_USER_PASSWORD = "demo123"
