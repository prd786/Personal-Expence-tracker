from __future__ import annotations

from functools import wraps
from typing import Any

from flask import flash, g, redirect, render_template, request, session, url_for

from ..config import DEMO_USER_EMAIL, DEMO_USER_PASSWORD
from ..db import get_user_by_email, get_user_by_id


def validate_login_form(form: Any) -> tuple[dict[str, str] | None, str | None]:
    email = form.get("email", "").strip().lower()
    password = form.get("password", "")

    if not email or "@" not in email:
        return None, "Please enter a valid email address."
    if not password:
        return None, "Please enter your password."

    return {"email": email, "password": password}, None


def login_required(view):
    @wraps(view)
    def wrapped_view(*args: Any, **kwargs: Any):
        if g.user is None:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


def load_logged_in_user() -> None:
    user_id = session.get("user_id")
    g.user = get_user_by_id(user_id) if user_id else None


def register_auth_routes(app) -> None:
    app.before_request(load_logged_in_user)

    @app.route("/", methods=["GET"])
    def home():
        if g.user is not None:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user is not None:
            return redirect(url_for("dashboard"))

        context = {
            "demo_email": DEMO_USER_EMAIL,
            "demo_password": DEMO_USER_PASSWORD,
        }

        if request.method == "POST":
            payload, error_message = validate_login_form(request.form)
            if error_message:
                flash(error_message, "error")
                return render_template("auth.html", **context)

            if payload["email"] != DEMO_USER_EMAIL or payload["password"] != DEMO_USER_PASSWORD:
                flash("Use the demo credentials shown on the page to sign in.", "error")
                return render_template("auth.html", **context)

            user = get_user_by_email(DEMO_USER_EMAIL)
            if user is None:
                flash("Demo account is not available yet. Please restart the app once.", "error")
                return render_template("auth.html", **context)

            session.clear()
            session["user_id"] = user["id"]
            flash("Login successful. Welcome to your expense tracker.", "success")
            return redirect(url_for("dashboard"))

        return render_template("auth.html", **context)

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        session.clear()
        flash("You have been logged out.", "success")
        return redirect(url_for("login"))
