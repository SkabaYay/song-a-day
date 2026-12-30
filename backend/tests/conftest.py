import os
import re
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone

import flask_migrate
import pytest
import responses
from responses.registries import FirstMatchRegistry
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool

from songaday import api, commands, create_app, db
from songaday.settings import SettingsError, database_url, read_settings
from songaday.sources import listenbrainz

# Postgres cuts names off at 63 characters, which could drop the suffix.
SAFE_NAME = re.compile(r"[A-Za-z0-9_-]{0,58}_test")


def pytest_configure():
    """Stop the whole run, before anything can connect, unless it is safe."""
    try:
        url = database_url(read_settings(), "TEST_DATABASE_URL")
    except SettingsError as error:
        raise pytest.UsageError(str(error)) from None

    # A dbname in the query string replaces the one in the path.
    names = [url.database, *url.normalized_query.get("dbname", ())]
    if not all(name and SAFE_NAME.fullmatch(name) for name in names):
        raise pytest.UsageError(
            "TEST_DATABASE_URL must name a database, and the name must end in "
            "_test, with at most 63 letters, digits, hyphens and underscores. "
            f"Found: {', '.join(repr(name) for name in names)}."
        )
    # Postgres stops reading at a null character, which could drop the name.
    if "%00" in url.render_as_string(hide_password=False):
        raise pytest.UsageError("TEST_DATABASE_URL must not contain %00.")

    # An app created without settings would otherwise use the real database.
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)


connections_allowed = False


@contextmanager
def allow_connections():
    global connections_allowed
    connections_allowed = True
    try:
        yield
    finally:
        connections_allowed = False


@event.listens_for(Engine, "do_connect")
def refuse_other_connections(*_):
    """Stop tests saving anything that would not be rolled back."""
    if not connections_allowed:
        raise RuntimeError(
            "This connection would not be rolled back after the test. "
            "Use the session fixture instead, and don't create another app."
        )


class PreparedReplies(FirstMatchRegistry):
    """Prepared replies, with a note of each request that had none."""

    def __init__(self):
        super().__init__()
        self.unprepared = []

    def find(self, request):
        reply, reasons = super().find(request)
        if reply is None:
            self.unprepared.append(f"{request.method} {request.url}")
        return reply, reasons


@pytest.fixture(autouse=True)
def http():
    """Prepare replies to a test's HTTP requests, which never reach the network.

    This covers only requests made with the `requests` package.
    """
    with responses.RequestsMock(
        assert_all_requests_are_fired=False, registry=PreparedReplies
    ) as http:
        yield http
        unprepared = http.get_registry().unprepared
    # The request also raises an error, but the code under test may catch it.
    if unprepared:
        pytest.fail(f"Requests with no prepared reply: {', '.join(unprepared)}")


class FakeClock:
    """Stands in for the time module, noting each wait instead of waiting."""

    def __init__(self):
        self.now = 1000.0
        self.waits = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(listenbrainz, "time", clock)
    return clock


class FakeDatetime:
    """Stands in for the datetime class, shortly before midnight in UTC."""

    def __init__(self):
        self.time = datetime(2026, 12, 30, 23, 59, tzinfo=UTC)

    def now(self, tz=None):
        if tz:
            return self.time.astimezone(tz)
        # Without a time zone, Python gives the computer's local time.
        return self.time.astimezone(timezone(timedelta(hours=9))).replace(tzinfo=None)


@pytest.fixture
def now(monkeypatch):
    now = FakeDatetime()
    monkeypatch.setattr(commands, "datetime", now)
    monkeypatch.setattr(api, "datetime", now)
    return now


@pytest.fixture(scope="session")
def migrated_app():
    """The application, with its test database emptied and migrated afresh."""
    # A pooled connection could be reused without passing the check above.
    app = create_app(
        {
            "SQLALCHEMY_ENGINE_OPTIONS": {"poolclass": NullPool},
            # The developer's .env may turn Clips off.
            "CLIPS_ENABLED": "true",
        }
    )
    with app.app_context(), allow_connections():
        with db.engine.begin() as connection:
            # Ask Postgres itself before destroying anything.
            name = connection.scalar(text("SELECT current_database()"))
            assert SAFE_NAME.fullmatch(name), f"Refusing to empty {name!r}"
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))
        flask_migrate.upgrade()
    return app


@pytest.fixture
def session(migrated_app):
    """The application's session. Even its commits are undone after the test."""
    with migrated_app.app_context():
        engine = db.engine
        with allow_connections():
            connection = engine.connect()
        with connection:
            transaction = connection.begin()
            # Run everything on this connection, with each commit or rollback
            # confined to a savepoint inside the transaction.
            db.engines[None] = connection
            db.session.configure(join_transaction_mode="create_savepoint")
            try:
                yield db.session
            finally:
                db.session.remove()
                db.engines[None] = engine
                transaction.rollback()
