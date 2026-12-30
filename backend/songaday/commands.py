"""The commands that choose Daily Picks."""

import sys
from datetime import UTC, datetime, timedelta
from random import Random
from typing import NamedTuple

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
TAKEN_CONSTRAINTS = {
    "uq_daily_picks_date",
    "uq_songs_matching_key",
    "uq_songs_recording_mbid",
}


class PickDetails(NamedTuple):
    """Everything in a Daily Pick except its date."""

    song: Song
    genre: str
    popularity_label: str
    listener_count: int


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
    client = _listenbrainz()
    rng = Random()
    for day in missing:
        pick = _fill(day, client, rng)
        click.echo(_describe(pick) if pick else f"{day}: already filled by another run.")


@click.command("replace-pick")
@click.argument("day", metavar="DATE", type=click.DateTime(["%Y-%m-%d"]))
@with_appcontext
def replace_pick(day):
    """Choose a different song for DATE, which can be today or later, in UTC.

    The old song is never picked again. It stays if no other can be found.
    """
    _allow_any_title()
    day = day.date()
    if day < datetime.now(UTC).date():
        raise click.ClickException(f"{day} is in the past, so its pick can't change.")
    pick = _pick_for(day)
    if not pick:
        raise click.ClickException(f"There is no pick for {day} to replace.")
    old = _describe(pick)
    _replace(pick, _listenbrainz(), Random())
    click.echo(f"Old: {old}")
    click.echo(f"New: {_describe(pick)}")


def _listenbrainz():
    try:
        return ListenBrainzClient(current_app.config["LISTENBRAINZ_TOKEN"])
    except MusicSourceError as error:
        raise click.ClickException(str(error)) from None


def _allow_any_title():
    """Print "?" for a character the output can't show, instead of failing."""
    sys.stdout.reconfigure(errors="replace")


def _pick_for(day):
    return db.session.scalar(select(DailyPick).filter_by(date=day))


def _fill(day, client, rng):
    """Save and return a new Daily Pick, or None if another run fills the date."""
    searches = _search_repeatedly(day, client, rng)
    while not _pick_for(day):
        details = next(searches)
        pick = DailyPick(date=day)
        if details and _save(pick, details):
            return pick
    return None


def _replace(pick, client, rng):
    """Give a saved Daily Pick a new Song, and the details that go with it."""
    for details in _search_repeatedly(pick.date, client, rng):
        if not details:
            continue
        # Another run may have replaced it during the search. Only details that
        # differ are written, so compare with what is there now.
        db.session.refresh(pick, with_for_update=True)
        if _save(pick, details):
            return


def _save(pick, details):
    """Save a Daily Pick, or return False if another run took its date or Song."""
    pick.song = details.song
    pick.genre = details.genre
    pick.popularity_label = details.popularity_label
    pick.listener_count = details.listener_count
    db.session.add(pick)
    try:
        db.session.commit()
    except IntegrityError as error:
        # This also undoes the Song, which would otherwise count as used.
        db.session.rollback()
        if error.orig.diag.constraint_name not in TAKEN_CONSTRAINTS:
            raise
        return False
    return True


def _search_repeatedly(day, client, rng):
    """Yield what each try finds, which may be None, until there are none left."""
    tried = set()
    failures = []
    while len(tried) < TRIES:
        try:
            details = _find_pick_details(day, tried, client, rng)
        except MusicSourceError as error:
            failures.append(error)
            details = None
        yield details
    raise click.ClickException(_describe_failure(day, failures))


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
    return PickDetails(_song(chosen), genre, label, chosen.listener_count)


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
        f"Searches with no usable Candidate: {TRIES - len(failures)}."
    )
    return f"{message} Last failure: {failures[-1]}" if failures else message


def _describe(pick):
    return (
        f"{pick.date}: {pick.song.title} by {pick.song.artist} "
        f"({pick.genre}, {pick.popularity_label}, {pick.listener_count:,} listeners)"
    )
