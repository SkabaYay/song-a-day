"""The commands that choose Daily Picks."""

import sys
from datetime import UTC, datetime, timedelta
from random import Random

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select

from songaday import picker
from songaday.models import DailyPick, Song, db
from songaday.sources import MusicSourceError
from songaday.sources.listenbrainz import ListenBrainzClient

TRIES = 10
DAYS_FILLED = 4


@click.command("pick-daily")
@click.option(
    "--days",
    type=click.IntRange(min=1),
    default=DAYS_FILLED,
    show_default=True,
    help="How many days to fill, counting today.",
)
@with_appcontext
def pick_daily(days):
    """Choose a song for today and the days after it, in UTC.

    Dates that already have one are left alone.
    """
    _allow_any_title()
    today = datetime.now(UTC).date()
    dates = [today + timedelta(day) for day in range(days)]
    filled = set(db.session.scalars(select(DailyPick.date)))
    missing = [day for day in dates if day not in filled]
    if not missing:
        click.echo("Every date is already filled.")
        return
    try:
        client = ListenBrainzClient(current_app.config["LISTENBRAINZ_TOKEN"])
        rng = Random()
        for day in missing:
            pick = DailyPick(date=day, **_find_pick_details(day, client, rng))
            db.session.add(pick)
            db.session.commit()
            click.echo(_describe(pick))
    except MusicSourceError as error:
        raise click.ClickException(str(error)) from None


def _allow_any_title():
    """Print "?" for a character the output can't show, instead of failing."""
    sys.stdout.reconfigure(errors="replace")


def _find_pick_details(day, client, rng):
    """Return a new Song for a date, with the other details of its Daily Pick."""
    genres_by_date = {
        date: genre
        for date, genre in db.session.execute(select(DailyPick.date, DailyPick.genre))
    }
    used_keys = set(db.session.scalars(select(Song.matching_key)))
    used_mbids = set(db.session.scalars(select(Song.recording_mbid)))
    tried = set()
    for _ in range(TRIES):
        genre, label = picker.draw(day, genres_by_date, tried, rng)
        tried.add((genre, label))
        ranges = picker.LABELS[label]
        candidates = client.find_candidates(
            genre.lower(), ranges.pop_begin, ranges.pop_end
        )
        chosen = picker.choose(candidates, label, used_keys, used_mbids, rng)
        if chosen:
            return {
                "song": _song(chosen),
                "genre": genre,
                "popularity_label": label,
                "listener_count": chosen.listener_count,
            }
    raise click.ClickException(f"No Song was found for {day} after {TRIES} tries.")


def _song(candidate):
    return Song(
        recording_mbid=candidate.recording_mbid,
        title=candidate.title,
        artist=candidate.artist,
        album=candidate.album,
        year=candidate.year,
        cover_release_mbid=candidate.cover_release_mbid,
    )


def _describe(pick):
    return (
        f"{pick.date}: {pick.song.title} by {pick.song.artist} "
        f"({pick.genre}, {pick.popularity_label}, {pick.listener_count:,} listeners)"
    )
