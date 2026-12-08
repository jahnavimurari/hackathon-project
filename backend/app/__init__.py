import os
from flask import Flask, jsonify
from flask_cors import CORS
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv

load_dotenv()
db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()

def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///lost_found.db").replace("postgres://", "postgresql://", 1),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY", "dev-only-change-me"),
        DEBUG=os.getenv("FLASK_DEBUG", "0") == "1",
    )
    if test_config:
        app.config.update(test_config)
    db.init_app(app); migrate.init_app(app, db); jwt.init_app(app)
    CORS(app, origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","))
    from . import models
    from .routes import api
    app.register_blueprint(api, url_prefix="/api")
    @app.get("/api/health")
    def health(): return jsonify({"ok": True, "service": "lost-found-detective"})
    with app.app_context(): db.create_all()
    return app
