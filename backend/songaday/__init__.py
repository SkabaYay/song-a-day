from pathlib import Path

from flask import Flask
from flask_migrate import Migrate

from songaday import api, page
from songaday.commands import pick_daily, replace_pick
from songaday.models import db
from songaday.settings import (
    database_url,
    enabled_unless_false,
    optional_setting,
    read_settings,
)

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
PAGE_BUILD = Path(__file__).resolve().parents[2] / "frontend" / "dist"

migrate = Migrate(directory=str(MIGRATIONS))


def create_app(overrides=None):
    """Create the application. `overrides` win over .env and the environment."""
    overrides = overrides or {}
    # Flask's own static folder is off, because the page's files come from its build.
    app = Flask(__name__, static_folder=None)
    app.config["PAGE_BUILD"] = PAGE_BUILD
    app.config.update(overrides)
    settings = {**read_settings(), **overrides}
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url(settings, "DATABASE_URL")
    app.config["LISTENBRAINZ_TOKEN"] = optional_setting(
        settings, "LISTENBRAINZ_TOKEN"
    )
    app.config["CLIPS_ENABLED"] = enabled_unless_false(settings, "CLIPS_ENABLED")
    db.init_app(app)
    migrate.init_app(app, db)
    app.register_blueprint(api.blueprint)
    app.register_blueprint(page.blueprint)
    app.cli.add_command(pick_daily)
    app.cli.add_command(replace_pick)
    return app
