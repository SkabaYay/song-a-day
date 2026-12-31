import pytest

INDEX = "<!doctype html><title>Stand-in page</title>"
SCRIPT = "console.log('stand-in script')"


@pytest.fixture
def build(tmp_path, migrated_app, monkeypatch):
    """A stand-in for the built page, so that these tests don't need Node.js."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    (tmp_path / "assets" / "index-abc123.js").write_text(SCRIPT, encoding="utf-8")
    monkeypatch.setitem(migrated_app.config, "PAGE_BUILD", tmp_path)
    return tmp_path


@pytest.fixture
def no_build(tmp_path, migrated_app, monkeypatch):
    monkeypatch.setitem(migrated_app.config, "PAGE_BUILD", tmp_path / "missing")


@pytest.fixture
def client(migrated_app):
    return migrated_app.test_client()


def test_the_site_opens_on_the_built_page(build, client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert response.text == INDEX


def test_the_pages_files_are_served_with_it(build, client):
    response = client.get("/assets/index-abc123.js")

    assert response.status_code == 200
    # Browsers refuse to run a module sent as any other type.
    assert response.mimetype == "text/javascript"
    assert response.text == SCRIPT


def test_a_missing_build_is_explained(no_build, client):
    response = client.get("/")

    assert response.status_code == 503
    assert response.mimetype == "text/plain"
    assert "npm run build" in response.text
    assert "docs/setup.md" in response.text


def test_an_unknown_file_is_not_found(build, client):
    assert client.get("/assets/missing.js").status_code == 404


@pytest.mark.parametrize("state", ["build", "no_build"])
def test_the_api_answers_with_or_without_a_build(state, request, client, session):
    request.getfixturevalue(state)

    response = client.get("/api/today")

    # The test database is empty, so this is the API's own answer.
    assert response.status_code == 503
    assert response.json == {"error": "No Daily Pick is available yet."}
