from __future__ import annotations

from flask import Flask

from .auth.routes import register_auth_routes
from .config import SECRET_KEY
from .db import init_app, initialize_database
from .tracker.routes import register_tracker_routes


def create_app() -> Flask:
    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder="templates",
        static_folder="static",
    )
    app.secret_key = SECRET_KEY

    init_app(app)
    register_auth_routes(app)
    register_tracker_routes(app)
    initialize_database()

    return app
