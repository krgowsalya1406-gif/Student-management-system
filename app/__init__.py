import os
import pymysql
from flask import Flask, g, render_template, request, flash, redirect, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from . import db, forms, security, services
from .config import Config


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config())
    app.config.update(overrides or {})
    if app.config["PRODUCTION"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    from .blueprints import auth, main, people, academics, attendance, exams, fees, work, comms, reports, google
    for module in (auth, google, main, people, academics, attendance, exams, fees, work, comms, reports):
        app.register_blueprint(module.bp)

    app.before_request(security.load_user)
    app.before_request(security.check_csrf)
    app.teardown_appcontext(db.close)

    @app.context_processor
    def inject():
        unread = db.scalar("SELECT COUNT(*) FROM notifications WHERE user_id=%s AND is_read=0",
                           (g.user["id"],)) if g.get("user") else 0
        return {"csrf_token": security.csrf_token, "user": g.get("user"), "roles": security.ROLES, "unread": unread, "google_enabled": google.enabled(),
                "college": app.config["COLLEGE_NAME"], "low_limit": app.config["LOW_ATTENDANCE"],
                "is_admin": bool(g.get("user")) and g.user["role"] in security.ADMINS, "today": services.today()}

    app.jinja_env.filters["money"] = lambda v: f"₹{v or 0:,.2f}"
    app.jinja_env.filters["d"] = lambda v: v.strftime("%d %b %Y") if v else "—"
    app.jinja_env.filters["dt"] = lambda v: v.strftime("%d %b %Y, %I:%M %p") if v else "—"
    app.jinja_env.filters["hm"] = lambda v: f"{int(v.total_seconds()) // 3600:02d}:{int(v.total_seconds()) % 3600 // 60:02d}"

    @app.after_request
    def headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                                   "script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        if not request.path.startswith("/static/"):
            resp.headers["Cache-Control"] = "no-store"
        if app.config["PRODUCTION"]:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000"
        return resp

    def back():
        ref = request.referrer
        return redirect(ref if ref and ref.startswith(request.host_url) else url_for("main.dashboard"))

    @app.errorhandler(forms.Invalid)
    def invalid(e):
        db.rollback()
        flash(str(e), "danger")
        return back()

    @app.errorhandler(pymysql.err.IntegrityError)
    def integrity(e):
        db.rollback()
        code = e.args[0]
        msg = ("A record with the same unique details already exists." if code == 1062 else
               "This record is in use by other records, so it cannot be deleted." if code == 1451 else
               "The data breaks a database rule. Check the values and try again.")
        flash(msg, "danger")
        return back()

    def error_page(code, title, message):
        return render_template("error.html", code=code, title=title, message=message), code

    app.register_error_handler(400, lambda e: error_page(400, "Request not accepted", e.description))
    app.register_error_handler(403, lambda e: error_page(403, "Access denied", "Your role does not have permission to view this."))
    app.register_error_handler(404, lambda e: error_page(404, "Not found", "That page or record does not exist."))
    app.register_error_handler(413, lambda e: error_page(413, "File too large", "Uploads are limited to 5 MB."))

    @app.cli.command("init-db")
    def init_db():
        """Create tables (safe to run repeatedly), the first super admin, and optional sample data."""
        from .seed import bootstrap
        bootstrap(app)

    return app
