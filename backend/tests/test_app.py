import pytest
from sqlalchemy import text

from songaday import create_app, db


def test_missing_database_url_is_named(monkeypatch):
    # An empty variable also hides any value in the developer's .env.
    monkeypatch.setenv("DATABASE_URL", "")

    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        create_app()


def engine_of(app):
    # Creating the engine does not connect to the database.
    with app.app_context():
        return db.engine


def test_settings_override_the_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/from_environment")

    app = create_app(
        {"DATABASE_URL": "postgresql://u:p@localhost/from_settings", "TESTING": True}
    )

    assert engine_of(app).url.database == "from_settings"
    assert app.testing


@pytest.mark.parametrize(
    "scheme", ["postgresql", "postgres", "postgresql+psycopg"]
)
def test_standard_postgres_urls_use_psycopg_3(scheme):
    app = create_app({"DATABASE_URL": f"{scheme}://u:p%40ss@db.example:6543/songs"})

    engine = engine_of(app)

    assert engine.driver == "psycopg"
    assert engine.url.render_as_string(hide_password=False).endswith(
        "://u:p%40ss@db.example:6543/songs"
    )


def test_unreadable_database_url_is_named_without_showing_it():
    with pytest.raises(RuntimeError, match="DATABASE_URL is not a valid") as error:
        create_app({"DATABASE_URL": "secret-but-not-a-url"})

    assert "secret" not in str(error.value)


def test_default_database_is_the_test_database():
    # The guard in conftest.py arranges this, so a test that forgets to pass
    # settings cannot reach the development database.
    assert engine_of(create_app()).url.database.endswith("_test")


def test_a_second_app_cannot_save_outside_the_rolled_back_session(session):
    with create_app().app_context():
        with pytest.raises(RuntimeError, match="Use the session fixture"):
            db.session.execute(text("SELECT 1"))


def test_listenbrainz_token_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("LISTENBRAINZ_TOKEN", " from-environment ")

    assert create_app().config["LISTENBRAINZ_TOKEN"] == "from-environment"


@pytest.mark.parametrize("blank", ["", "  ", None])
def test_blank_listenbrainz_token_counts_as_not_set(blank):
    app = create_app({"LISTENBRAINZ_TOKEN": blank})

    assert app.config["LISTENBRAINZ_TOKEN"] is None


def test_listenbrainz_token_is_optional(monkeypatch):
    monkeypatch.setattr("songaday.read_settings", dict)

    app = create_app({"DATABASE_URL": "postgresql://u:p@localhost/songs"})

    assert app.config["LISTENBRAINZ_TOKEN"] is None


@pytest.mark.parametrize("blank", ["", "  ", None])
def test_clips_are_on_when_the_setting_is_blank(blank):
    assert create_app({"CLIPS_ENABLED": blank}).config["CLIPS_ENABLED"] is True


def test_clips_are_on_when_the_setting_is_missing(monkeypatch):
    monkeypatch.setattr("songaday.read_settings", dict)

    app = create_app({"DATABASE_URL": "postgresql://u:p@localhost/songs"})

    assert app.config["CLIPS_ENABLED"] is True


@pytest.mark.parametrize(
    ("value", "enabled"),
    [("true", True), ("TRUE", True), ("false", False), (" False ", False)],
)
def test_clips_are_turned_on_or_off_from_the_environment(monkeypatch, value, enabled):
    monkeypatch.setenv("CLIPS_ENABLED", value)

    assert create_app().config["CLIPS_ENABLED"] is enabled


@pytest.mark.parametrize("enabled", [True, False])
def test_clips_setting_can_be_overridden_with_a_boolean(enabled):
    assert create_app({"CLIPS_ENABLED": enabled}).config["CLIPS_ENABLED"] is enabled


@pytest.mark.parametrize("value", ["flase", "0", "no"])
def test_any_other_clips_setting_stops_the_app(value):
    with pytest.raises(RuntimeError, match="CLIPS_ENABLED must be true or false"):
        create_app({"CLIPS_ENABLED": value})
