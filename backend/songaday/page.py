"""The page itself, built by Vite from the frontend folder."""

import mimetypes
from pathlib import Path

from flask import Blueprint, current_app, send_from_directory

# Windows can be set to call these files plain text, which browsers won't run.
mimetypes.add_type("text/javascript", ".js")

NOT_BUILT = """\
The page hasn't been built yet. From the frontend folder, run:

    npm ci
    npm run build

Then reload this page. See docs/setup.md for details.
"""

blueprint = Blueprint("page", __name__)


@blueprint.get("/")
def index():
    build = Path(current_app.config["PAGE_BUILD"])
    if not (build / "index.html").is_file():
        return NOT_BUILT, 503, {"Content-Type": "text/plain; charset=utf-8"}
    return send_from_directory(build, "index.html")


@blueprint.get("/assets/<path:name>")
def assets(name):
    return send_from_directory(Path(current_app.config["PAGE_BUILD"]) / "assets", name)
