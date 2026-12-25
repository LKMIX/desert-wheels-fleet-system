"""Desert Wheels Fleet and Booking Management Application (entry point & app factory)."""
import os
import secrets

from flask import Flask, render_template

from db import close_db, get_db as db, init_db, migrate
from routes.auth import auth_bp
from routes.bookings import bookings_bp
from routes.customers import customers_bp
from routes.reports import reports_bp
from routes.users import users_bp
from routes.vehicles import vehicles_bp
from security import FAILED_LOGINS as FAILS, apply_security_headers, cipher, load_or_create_secret, verify_csrf

BASE = os.path.dirname(os.path.abspath(__file__))


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    flask_app = Flask(__name__)
    flask_app.config.update(
        DB=os.path.join(BASE, "fleet.db"),
        SECRET_KEY=load_or_create_secret(".session_key", lambda: secrets.token_bytes(32)),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=3 * 1024 * 1024,
        CARS=os.path.join(BASE, "static", "cars"),
    )
    if test_config:
        flask_app.config.update(test_config)

    flask_app.teardown_appcontext(close_db)
    flask_app.before_request(verify_csrf)
    flask_app.after_request(apply_security_headers)

    flask_app.register_blueprint(auth_bp)
    flask_app.register_blueprint(bookings_bp)
    flask_app.register_blueprint(customers_bp)
    flask_app.register_blueprint(vehicles_bp)
    flask_app.register_blueprint(reports_bp)
    flask_app.register_blueprint(users_bp)

    @flask_app.errorhandler(400)
    def bad_request(_err):
        return render_template("error.html", code=400, title="Bad Request", message="The request could not be verified. Please refresh and try again."), 400

    @flask_app.errorhandler(403)
    def forbidden(_err):
        return render_template("error.html", code=403, title="Access Denied", message="You do not have permission to access this resource."), 403

    @flask_app.errorhandler(404)
    def not_found(_err):
        return render_template("error.html", code=404, title="Not Found", message="The requested record or page does not exist."), 404

    @flask_app.errorhandler(413)
    def payload_too_large(_err):
        return render_template("error.html", code=413, title="File Too Large", message="Uploaded files must be under 3 MB."), 413

    @flask_app.errorhandler(500)
    def server_error(_err):
        return render_template("error.html", code=500, title="Server Error", message="An unexpected error occurred. Please try again."), 500

    return flask_app


app = create_app()

if __name__ == "__main__":
    if not os.path.exists(app.config["DB"]):
        with app.app_context():
            init_db()
    with app.app_context():
        migrate()
    app.run()
