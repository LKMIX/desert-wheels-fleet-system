"""Authentication routes: login with rate limiting and logout."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from db import get_db
from security import clear_login_failures, is_rate_limited, record_login_failure

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if is_rate_limited(request.remote_addr, username):
            return render_template(
                "error.html",
                code=429,
                title="Too Many Login Attempts",
                message="Too many attempts. Try again in 5 minutes.",
            ), 429

        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and user["active"] and check_password_hash(user["password"], password):
            session.clear()
            session.update(role=user["role"], user=user["username"], branch=user["branch"])
            clear_login_failures(request.remote_addr, username)
            return redirect(url_for("bookings.index"))

        record_login_failure(request.remote_addr, username)
        flash("Wrong username or password")
    return render_template("login.html")


@auth_bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
