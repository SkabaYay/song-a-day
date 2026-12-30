import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class SettingsError(RuntimeError):
    """A setting is missing or unusable."""


def read_settings():
    """Read settings from .env, letting real environment variables win."""
    return {**dotenv_values(ENV_FILE), **os.environ}


def optional_setting(settings, name):
    """Return the named setting, or None if it is missing or blank."""
    return (settings.get(name) or "").strip() or None


def enabled_unless_false(settings, name):
    """Return whether the named setting is on, which it is if missing or blank."""
    value = settings.get(name)
    text = "" if value is None else str(value).strip().lower()
    if text not in ("", "true", "false"):
        # A mistyped "false" must not leave the setting on.
        raise SettingsError(f"{name} must be true or false, not {value!r}.")
    return text != "false"


def database_url(settings, name):
    """Return the named setting as a URL that uses psycopg 3."""
    url = settings.get(name)
    if not url:
        raise SettingsError(
            f"{name} is not set. Add it to {ENV_FILE} or the environment."
        )
    try:
        parsed = make_url(url)
    except (ArgumentError, ValueError):
        # The original error is dropped because it may quote the password.
        raise SettingsError(f"{name} is not a valid database URL.") from None
    # Hosting providers supply either of these forms, with no driver.
    if parsed.drivername in ("postgres", "postgresql"):
        parsed = parsed.set(drivername="postgresql+psycopg")
    return parsed
