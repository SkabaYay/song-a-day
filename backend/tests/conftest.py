import os

import pytest

from songaday.settings import SettingsError, database_url, read_settings


def pytest_configure():
    """Stop the whole run, before anything can connect, unless it is safe."""
    try:
        url = database_url(read_settings(), "TEST_DATABASE_URL")
    except SettingsError as error:
        raise pytest.UsageError(str(error)) from None

    # A dbname in the query string replaces the one in the path.
    names = [url.database, *url.normalized_query.get("dbname", ())]
    if not all(name and name.endswith("_test") for name in names):
        raise pytest.UsageError(
            "TEST_DATABASE_URL must name a database, and the name must end in "
            f"_test. Found: {', '.join(name or '(none)' for name in names)}."
        )

    # An app created without settings would otherwise use the real database.
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
