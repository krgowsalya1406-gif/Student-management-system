import hmac
import secrets
from functools import wraps
from flask import abort, g, redirect, request, session, url_for
from . import db

ROLES = {"super_admin": "Super Admin", "college_admin": "College Admin", "faculty": "Faculty", "student": "Student"}
ADMINS = ("super_admin", "college_admin")
STAFF = ADMINS + ("faculty",)


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("_csrf", "")
        if not sent or not hmac.compare_digest(sent, session.get("_csrf", "")):
            abort(400, "Your form expired. Go back, reload the page and try again.")


def load_user():
    g.user = g.student = g.faculty = None
    uid = session.get("uid")
    if not uid:
        return
    user = db.one("SELECT * FROM users WHERE id=%s", (uid,))
    if not user or not user["is_active"] or user["session_version"] != session.get("sv"):
        session.clear()
        return
    g.user = user
    if user["role"] == "student":
        g.student = db.one("SELECT * FROM students WHERE user_id=%s", (uid,))
    elif user["role"] == "faculty":
        g.faculty = db.one("SELECT * FROM faculty WHERE user_id=%s", (uid,))


def login_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not g.user:
                return redirect(url_for("auth.login"))
            if g.user["must_change_password"] and request.endpoint not in ("auth.profile", "auth.logout"):
                return redirect(url_for("auth.profile"))
            if roles and g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def is_admin():
    return g.user["role"] in ADMINS
