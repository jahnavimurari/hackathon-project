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
    secret = os.getenv("JWT_SECRET_KEY")
    is_deployed = environment == "production" or os.getenv("VERCEL") == "1"
    if not secret and is_deployed and not test_config:
        raise RuntimeError("JWT_SECRET_KEY must be configured in production.")
    default_db = "sqlite:////tmp/lost_found.db" if os.getenv("VERCEL") == "1" else "sqlite:///lost_found.db"
    db_url = (os.getenv("DATABASE_URL") or default_db).strip().replace("postgres://", "postgresql://", 1)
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
    db.init_app(app); migrate.init_app(app, db); jwt.init_app(app)
    origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if origin.strip()]
    vercel_url = os.getenv("VERCEL_URL", "").strip()
    if vercel_url:
        origins.append(f"https://{vercel_url}")
    CORS(app, origins=origins)
    from . import models
    from .routes import api
    app.register_blueprint(api, url_prefix="/api")
    @app.errorhandler(HTTPException)
    def api_http_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": error.description}), error.code
        return error
    @app.get("/api/health")
    def health(): return jsonify({"ok": True, "service": "lost-found-detective"})
    with app.app_context(): db.create_all()
    return app
