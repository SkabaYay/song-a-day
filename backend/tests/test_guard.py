"""Prove that pytest itself refuses to run against an unsafe database."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
SAFE_URL = "postgresql://u:hidden@localhost/other_test"
# Any quick test will do for runs that should be refused.
HARMLESS_TEST = "test_missing_database_url_is_named"


def run_pytest(test, **settings):
    # Always name one test: if the guard broke, running everything would make
    # this file start itself again and again.
    return subprocess.run(
        [sys.executable, "-m", "pytest", f"tests/test_app.py::{test}"],
        cwd=BACKEND,
        env={**os.environ, **settings},
        capture_output=True,
        text=True,
        timeout=60,
    )


def assert_refused(run, message):
    output = run.stdout + run.stderr
    assert run.returncode == pytest.ExitCode.USAGE_ERROR, output
    assert message in output
    assert "hidden" not in output
    # Nothing was even collected, so nothing could have connected.
    assert "collected" not in output
    assert "passed" not in output


def test_refuses_when_test_database_url_is_missing():
    # DATABASE_URL looks safe here, and must still not be used instead.
    run = run_pytest(
        HARMLESS_TEST,
        TEST_DATABASE_URL="",
        DATABASE_URL=SAFE_URL,
    )

    assert_refused(run, "TEST_DATABASE_URL is not set")


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:hidden@localhost/songaday",
        "postgresql://u:hidden@localhost/songaday_test_copy",
        "postgresql://u:hidden@localhost/songaday?application_name=x_test",
        # Postgres connects to the dbname given here, not the one in the path.
        "postgresql://u:hidden@localhost/songaday_test?dbname=songaday",
        # With no name, Postgres chooses a database itself.
        "postgresql://u:hidden@localhost",
        # Postgres ignores everything after a null character...
        "postgresql://u:hidden@localhost/songaday%00_test",
        "postgresql://u:hidden@localhost/songaday_test?host=localhost%00",
        # ...and after the 63rd character of a name.
        f"postgresql://u:hidden@localhost/{'a' * 63}_test",
    ],
)
def test_refuses_a_database_not_named_as_a_test_database(url):
    run = run_pytest(HARMLESS_TEST, TEST_DATABASE_URL=url)

    assert_refused(run, "TEST_DATABASE_URL must")


def test_app_created_without_settings_uses_the_test_database():
    run = run_pytest(
        "test_default_database_is_the_test_database",
        TEST_DATABASE_URL=SAFE_URL,
        DATABASE_URL="postgresql://u:hidden@localhost/songaday",
    )

    assert run.returncode == pytest.ExitCode.OK, run.stdout + run.stderr
