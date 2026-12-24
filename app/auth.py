"""Login, roles and CSRF protection."""
import hmac
import secrets
from functools import wraps
from urllib.parse import urlsplit

from flask import (Blueprint, abort, flash, g, redirect, render_template, request, session, url_for)

from . import db

bp = Blueprint("auth", __name__)
HOME = {"admin": "admin.dashboard", "consultant": "consultant.inquiries", "tutor": "tutor.students"}


def load_user():
    """Read the account on every request, so a deactivated user is out at once."""
    g.user = None
    if request.endpoint == "static" or "user_id" not in session:
        return
    staff = db.row("auth", "select * from v_staff where user_id = %s and is_active", (session["user_id"],))
    if staff is None:
        session.clear()
        return
    staff["roles"] = [r for r in ("admin", "consultant", "tutor") if staff[f"is_{r}"]]
    g.user = staff


def current_user():
    return g.get("user")


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user():
                return redirect(url_for("auth.login"))
            if role not in g.user["roles"]:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def csrf_token():
    return session.setdefault("csrf", secrets.token_urlsafe(32))


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        if not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
            abort(400)


def back_url():
    """The page the form was on, if it belongs to this site."""
    source = urlsplit(request.referrer or "")
    if source.netloc == request.host and source.path != request.path:
        return source.path + (f"?{source.query}" if source.query else "")
    if source.netloc == request.host and "GET" in _methods():
        return source.path
    return url_for(HOME[g.user["roles"][0]]) if current_user() else url_for("auth.login")


def _methods():
    return request.url_rule.methods if request.url_rule else ()


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        with db.connection("auth") as conn, conn.cursor(dictionary=True) as cur:
            cur.callproc("sp_login", (request.form.get("username", "").strip()[:40],
                                      request.form.get("password", "")[:100]))
            found = [r for result in cur.stored_results() for r in result.fetchall()]
        if found:
            session.clear()
            session.permanent = True
            session["user_id"] = found[0]["user_id"]
            role = next(r for r in ("admin", "consultant", "tutor") if found[0][f"is_{r}"])
            return redirect(url_for(HOME[role]))
        flash("Wrong username or password.", "danger")
    return render_template("login.html")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("public.home"))
