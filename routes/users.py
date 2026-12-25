"""Manager-only staff account administration routes."""
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

from db import get_branches, get_db, query_all, save_write
from security import login_required

users_bp = Blueprint("users", __name__)


@users_bp.route("/users", methods=["GET", "POST"])
@login_required("manager")
def index():
    if request.method == "POST":
        form = request.form
        username = form.get("username", "").strip()
        password = form.get("password", "")
        role = form.get("role", "")
        branch = form.get("branch", "").strip()
        if not username or len(password) < 8 or role not in ("staff", "manager") or (role == "staff" and branch not in get_branches()):
            flash("Enter a username, a password of 8+ characters, and a branch for staff")
        else:
            save_write(
                "INSERT INTO users(username, password, role, branch) VALUES(?, ?, ?, ?)",
                (username, generate_password_hash(password), role, branch if role == "staff" else None),
                f"User {username} added",
            )
        return redirect(url_for("users.index"))

    items = query_all("SELECT id, username, role, branch, active FROM users ORDER BY username")
    return render_template("users.html", items=items, branches=get_branches())


@users_bp.post("/users/<int:user_id>/<action>")
@login_required("manager")
def change_user(user_id: int, action: str):
    user = get_db().execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        abort(404)

    if action in ("deactivate", "activate"):
        if user["username"] == session["user"]:
            flash("You cannot deactivate your own account")
        else:
            save_write(
                "UPDATE users SET active = ? WHERE id = ?",
                (int(action == "activate"), user_id),
                f"User {user['username']} {action}d",
            )
    elif action == "password" and len(request.form.get("password", "")) >= 8:
        save_write(
            "UPDATE users SET password = ? WHERE id = ?",
            (generate_password_hash(request.form["password"]), user_id),
            f"Password reset for {user['username']}",
        )
    else:
        flash("Password must be at least 8 characters")
    return redirect(url_for("users.index"))
