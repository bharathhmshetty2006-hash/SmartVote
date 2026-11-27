"""
SmartVote Flask Application Entrypoint & Factory.

Initializes the Flask REST API, security headers, CORS, rate limiting,
centralized error handlers, and API route blueprints.
"""
from extensions import limiter
from datetime import datetime, timezone
from pathlib import Path
from flask import Flask, abort, jsonify, send_from_directory
from flask_cors import CORS

from config import get_config

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app(env_name: str | None = None) -> Flask:
    """Create and configure the SmartVote Flask application."""
    app = Flask(__name__)
    cfg = get_config(env_name)
    app.config.from_object(cfg)

    CORS(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=True,
    )

    limiter.init_app(app)

    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health")
    def health_check():
        return jsonify(
            {
                "status": "ok",
                "service": app.config["APP_NAME"],
                "version": app.config["APP_VERSION"],
                "supabase_configured": cfg.is_supabase_configured(),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ), 200

    # Register API Blueprints
    from routes.auth import auth_bp
    from routes.users import users_bp
    from routes.elections import elections_bp
    from routes.admin import admin_bp
    from routes.candidates import candidates_bp
    from routes.voting import voting_bp
    from routes.results import results_bp
    from routes.reports import reports_bp
    from routes.contact import contact_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(elections_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(candidates_bp)
    app.register_blueprint(voting_bp)
    app.register_blueprint(results_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(contact_bp)

    @app.get("/")
    def serve_index():
        if FRONTEND_DIR.is_dir():
            return send_from_directory(FRONTEND_DIR, "index.html")
        return jsonify({"service": app.config["APP_NAME"], "status": "ok"}), 200

    @app.get("/<path:asset_path>")
    def serve_frontend(asset_path: str):
        if asset_path == "api" or asset_path.startswith("api/"):
            abort(404)
        if FRONTEND_DIR.is_dir():
            target = (FRONTEND_DIR / asset_path).resolve()
            if str(target).startswith(str(FRONTEND_DIR.resolve())) and target.is_file():
                return send_from_directory(FRONTEND_DIR, asset_path)
        abort(404)

    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({"error": "Bad Request", "message": str(error)}), 400

    @app.errorhandler(401)
    def unauthorized(error):
        return jsonify({"error": "Unauthorized", "message": "Authentication required."}), 401

    @app.errorhandler(403)
    def forbidden(error):
        return jsonify({"error": "Forbidden", "message": "Insufficient permissions."}), 403

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Not Found", "message": "Requested resource was not found."}), 404

    @app.errorhandler(429)
    def rate_limit_exceeded(error):
        return jsonify({"error": "Too Many Requests", "message": "Rate limit exceeded. Please slow down."}), 429

    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({"error": "Internal Server Error", "message": "An unexpected server error occurred."}), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host=app.config["APP_HOST"],
        port=app.config["APP_PORT"],
        debug=app.config["DEBUG"],
    )
