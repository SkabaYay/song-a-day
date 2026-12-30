from pathlib import Path

from flask import Flask
from flask_migrate import Migrate

from songaday.commands import pick_daily, replace_pick
from songaday.models import db
from songaday.settings import database_url, optional_setting, read_settings

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"

migrate = Migrate(directory=str(MIGRATIONS))


def create_app(overrides=None):
    """Create the application. `overrides` win over .env and the environment."""
    overrides = overrides or {}
    app = Flask(__name__)
    app.config.update(overrides)
    settings = {**read_settings(), **overrides}
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url(settings, "DATABASE_URL")
    app.config["LISTENBRAINZ_TOKEN"] = optional_setting(
        settings, "LISTENBRAINZ_TOKEN"
    )
    db.init_app(app)
    migrate.init_app(app, db)
    app.cli.add_command(pick_daily)
    app.cli.add_command(replace_pick)
    return app
