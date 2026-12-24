from flask import Flask
from flask_sqlalchemy import SQLAlchemy

from songaday.settings import database_url, read_settings

db = SQLAlchemy()

def create_app(overrides=None):
    """Create the application. `overrides` win over .env and the environment."""
    overrides = overrides or {}
    app = Flask(__name__)
    app.config.update(overrides)
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url(
        {**read_settings(), **overrides}, "DATABASE_URL"
    )
    db.init_app(app)
    return app
