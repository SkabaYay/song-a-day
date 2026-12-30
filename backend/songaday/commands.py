"""The commands that choose Daily Picks."""

import sys
from datetime import UTC, datetime, timedelta
from random import Random

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from songaday import picker
from songaday.models import DailyPick, Song, db
from songaday.sources import MusicSourceError
from songaday.sources.listenbrainz import ListenBrainzClient

TRIES = 10
DAYS_FILLED = 4

# The database refuses these when another run has just taken the date or the Song.
TAKEN = {
    "uq_daily_picks_date",
    "uq_songs_matching_key",
    "uq_songs_recording_mbid",
}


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
    except MusicSourceError as error:
        raise click.ClickException(str(error)) from None
    rng = Random()
    for day in missing:
        click.echo(_fill(day, client, rng))


def _allow_any_title():
    """Print "?" for a character the output can't show, instead of failing."""
    sys.stdout.reconfigure(errors="replace")


def _fill(day, client, rng):
    """Save a Daily Pick for a date, and return a line saying what happened."""
    tried = set()
    failures = []
    while not _is_filled(day):
        if len(tried) == TRIES:
            raise click.ClickException(_describe_failure(day, failures))
        try:
            details = _find_pick_details(day, tried, client, rng)
        except MusicSourceError as error:
            failures.append(error)
            continue
        if not details:
            continue
        pick = DailyPick(date=day, **details)
        db.session.add(pick)
        try:
            db.session.commit()
        except IntegrityError as error:
            # This also undoes the Song, which would otherwise count as used.
            db.session.rollback()
            if error.orig.diag.constraint_name not in TAKEN:
                raise
        else:
            return _describe(pick)
    return f"{day}: already filled by another run."


def _is_filled(day):
    return db.session.scalar(select(DailyPick.id).filter_by(date=day)) is not None


def _find_pick_details(day, tried, client, rng):
    """Search once, and return a new Song with its other details, or None.

    Adds the Genre and Popularity Label searched for to `tried`.
    """
    genres_by_date = {
        date: genre
        for date, genre in db.session.execute(select(DailyPick.date, DailyPick.genre))
    }
    used_keys = set(db.session.scalars(select(Song.matching_key)))
    used_mbids = set(db.session.scalars(select(Song.recording_mbid)))

    genre, label = picker.draw(day, genres_by_date, tried, rng)
    tried.add((genre, label))
    ranges = picker.LABELS[label]
    candidates = client.find_candidates(
        genre.lower(), ranges.pop_begin, ranges.pop_end
    )
    chosen = picker.choose(candidates, label, used_keys, used_mbids, rng)
    if not chosen:
        return None
    return {
        "song": _song(chosen),
        "genre": genre,
        "popularity_label": label,
        "listener_count": chosen.listener_count,
    }


def _song(candidate):
    return Song(
        recording_mbid=candidate.recording_mbid,
        title=candidate.title,
        artist=candidate.artist,
        album=candidate.album,
        year=candidate.year,
        cover_release_mbid=candidate.cover_release_mbid,
    )


def _describe_failure(day, failures):
    message = (
        f"No Song was found for {day} after {TRIES} tries. "
        f"Service failures: {len(failures)}. "
        f"Searches with no usable Song: {TRIES - len(failures)}."
    )
    return f"{message} Last failure: {failures[-1]}" if failures else message


def _describe(pick):
    return (
        f"{pick.date}: {pick.song.title} by {pick.song.artist} "
        f"({pick.genre}, {pick.popularity_label}, {pick.listener_count:,} listeners)"
    )
