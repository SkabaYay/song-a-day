"""The API that the page reads."""

from datetime import UTC, datetime

from flask import Blueprint, current_app
from sqlalchemy import select

from songaday.models import DailyPick, db
from songaday.sources.cover_art import cover_url

blueprint = Blueprint("api", __name__, url_prefix="/api")


@blueprint.after_request
def forbid_storing(response):
    """Stop a stored copy outliving midnight or a replaced pick."""
    response.headers["Cache-Control"] = "no-store"
    return response


@blueprint.get("/today")
def today():
    pick = db.session.scalar(
        select(DailyPick)
        .where(DailyPick.date <= datetime.now(UTC).date())
        .order_by(DailyPick.date.desc())
        .limit(1)
    )
    if not pick:
        return {"error": "No Daily Pick is available yet."}, 503
    return _details(pick)


def _details(pick):
    song = pick.song
    return {
        "date": pick.date.isoformat(),
        "title": song.title,
        "artist": song.artist,
        "album": song.album,
        "year": song.year,
        "cover_url": cover_url(song.cover_release_mbid),
        "genre": pick.genre,
        "popularity_label": pick.popularity_label,
        "listener_count": pick.listener_count,
        "explicit": song.explicit,
        "apple_url": song.apple_url,
        "clip_url": song.clip_url if current_app.config["CLIPS_ENABLED"] else None,
    }
