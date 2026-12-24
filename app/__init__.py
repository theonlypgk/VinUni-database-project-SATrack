"""SATrack web app."""
import os
from datetime import date, timedelta
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, url_for

from . import admin, auth, consultant, db, public, tutor


def create_app():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ["FLASK_SECRET_KEY"], AES_KEY=os.environ["AES_KEY"],
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8))

    app.before_request(auth.load_user)
    app.before_request(auth.check_csrf)
    app.context_processor(lambda: {"today": date.today()})
    app.jinja_env.globals["csrf_token"] = auth.csrf_token
    app.add_template_filter(lambda d: d.strftime("%d %b %Y") if d else "", "day")
    for module in (public, auth, consultant, tutor, admin):
        app.register_blueprint(module.bp)

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if auth.current_user():
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(mysql.connector.Error)
    def database_error(error):
        message = db.friendly_message(error)
        if message is None or request.method == "GET":
            app.logger.exception("Database error")
            return render_template("error.html", title="Something went wrong",
                                   message="The database could not finish this request."), 500
        flash(message, "danger")
        return redirect(auth.back_url())

    @app.errorhandler(db.InputError)
    def input_error(error):
        flash(str(error), "danger")
        return redirect(auth.back_url() if request.method == "POST" else url_for("public.home"))

    for code, title, message in (
            (400, "Bad request", "The form has expired. Go back, reload the page and try again."),
            (403, "No access", "Your account does not have the role this page needs."),
            (404, "Not found", "This page does not exist.")):
        app.register_error_handler(code, lambda e, c=code, t=title, m=message: (
            render_template("error.html", title=t, message=m), c))
    return app
