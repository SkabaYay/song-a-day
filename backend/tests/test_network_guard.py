"""Prove that a request without a prepared reply fails the test that made it."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
CATCHES_THE_ERROR = """
import requests

def test_catches_the_error():
    try:
        requests.get("https://unprepared.example/")
    except requests.RequestException:
        pass
"""


def test_an_unprepared_request_fails_the_test_even_if_its_error_is_caught(tmp_path):
    test_file = tmp_path / "test_unprepared.py"
    test_file.write_text(CATCHES_THE_ERROR)

    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "tests.conftest", str(test_file)],
        cwd=BACKEND,
        env=os.environ,
        capture_output=True,
        text=True,
        timeout=60,
    )

    output = run.stdout + run.stderr
    assert run.returncode == pytest.ExitCode.TESTS_FAILED, output
    assert "GET https://unprepared.example/" in output
    assert "with no prepared reply" in output
