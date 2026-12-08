import os
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv
from werkzeug.exceptions import HTTPException

load_dotenv()
db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()


def create_app(test_config=None):
    app = Flask(__name__)
    environment = os.getenv("FLASK_ENV", "development").lower()
    secret = (os.getenv("JWT_SECRET_KEY") or "").strip()
    is_vercel = os.getenv("VERCEL") == "1"
    if not secret and environment == "production" and not test_config:
        raise RuntimeError("JWT_SECRET_KEY must be configured in production.")

    config_error = None
    if not secret and is_vercel and not test_config:
        config_error = "JWT_SECRET_KEY is not configured in Vercel Environment Variables."

    default_db = "sqlite:////tmp/lost_found.db" if is_vercel else "sqlite:///lost_found.db"
    raw_db_url = (os.getenv("DATABASE_URL") or "").strip().strip("'\"")
    if raw_db_url.startswith("psql "):
        raw_db_url = raw_db_url[5:].strip().strip("'\"")
    db_url = (raw_db_url or default_db).replace("postgres://", "postgresql://", 1)
    engine_options = {"pool_pre_ping": True, "pool_recycle": 300} if not db_url.startswith("sqlite") else {}

    app.config.update(
        SQLALCHEMY_DATABASE_URI=db_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS=engine_options,
        JWT_SECRET_KEY=secret or "dev-only-change-me",
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
        DEBUG=os.getenv("FLASK_DEBUG", "0") == "1",
    )
    if test_config:
        app.config.update(test_config)
        if str(app.config.get("SQLALCHEMY_DATABASE_URI", "")).startswith("sqlite"):
            app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)

    origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if origin.strip()]
    vercel_url = os.getenv("VERCEL_URL", "").strip()
    if vercel_url:
        origins.append(f"https://{vercel_url}")
    CORS(app, origins=origins)

    from . import models  # noqa: F401
    from .routes import api

    app.register_blueprint(api, url_prefix="/api")

    state = {"db_ready": False, "db_error": None}

    def ensure_db():
        if state["db_ready"]:
            return True
        try:
            db.create_all()
            state["db_ready"] = True
            state["db_error"] = None
            return True
        except Exception as exc:
            state["db_error"] = f"{type(exc).__name__}: {exc}"
            return False

    with app.app_context():
        ensure_db()

    @app.before_request
    def check_runtime_ready():
        if request.path == "/api/health":
            return None
        if config_error:
            return jsonify({"error": config_error}), 503
        if not state["db_ready"] and not ensure_db():
            return jsonify({"error": f"Database connection failed: {state['db_error']}"}), 503
        return None

    @app.errorhandler(HTTPException)
    def api_http_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": error.description}), error.code
        return error

    @app.errorhandler(Exception)
    def api_unhandled_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": f"Internal server error: {type(error).__name__}"}), 500
        raise error

    @app.get("/api/health")
    def health():
        db_ok = ensure_db()
        if config_error or not db_ok:
            return jsonify({
                "ok": False,
                "service": "lost-found-detective",
                "config_error": config_error,
                "db_error": state["db_error"],
            }), 503
        return jsonify({"ok": True, "service": "lost-found-detective"})

    return app
