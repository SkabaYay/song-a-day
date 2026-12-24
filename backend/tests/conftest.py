import os
import re

import pytest

from songaday.settings import SettingsError, database_url, read_settings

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
