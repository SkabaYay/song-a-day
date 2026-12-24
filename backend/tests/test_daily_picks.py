from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from songaday.models import DailyPick, Song

CHRISTMAS = date(2026, 12, 25)
BOXING_DAY = date(2026, 12, 26)


def a_song(number=1):
    return Song(
        recording_mbid=f"00000000-0000-4000-8000-{number:012}",
        title=f"Title {number}",
        artist="Artist",
    )


def a_pick(**details):
    return DailyPick(
        **{
            "date": CHRISTMAS,
            "song": a_song(),
            "genre": "jazz",
            "popularity_label": "Moderate",
            "listener_count": 12345,
            **details,
        }
    )


def save(session, *picks):
    session.add_all(picks)
    session.commit()
    # Forget what was saved, so that reading it back asks Postgres.
    session.expunge_all()


def test_daily_pick_keeps_its_details(session):
    save(session, a_pick())

    pick = session.scalars(select(DailyPick)).one()
    assert pick.date == CHRISTMAS
    assert pick.song.title == "Title 1"
    assert pick.genre == "jazz"
    assert pick.popularity_label == "Moderate"
    assert pick.listener_count == 12345


@pytest.mark.parametrize(
    ("missing", "column"),
    [
        ("date", "date"),
        ("song", "song_id"),
        ("genre", "genre"),
        ("popularity_label", "popularity_label"),
        ("listener_count", "listener_count"),
    ],
)
def test_daily_pick_missing_a_detail_is_refused(session, missing, column):
    with pytest.raises(IntegrityError, match=f'null value in column "{column}"'):
        save(session, a_pick(**{missing: None}))


def test_second_daily_pick_for_a_date_is_refused(session):
    save(session, a_pick(song=a_song(1)))

    with pytest.raises(IntegrityError, match="uq_daily_picks_date"):
        save(session, a_pick(song=a_song(2)))


def test_song_used_by_another_daily_pick_is_refused(session):
    save(session, a_pick())
    used = session.scalars(select(Song)).one()

    with pytest.raises(IntegrityError, match="uq_daily_picks_song_id"):
        save(session, a_pick(date=BOXING_DAY, song=used))


@pytest.mark.parametrize("label", ["Popular", "Moderate", "Niche"])
def test_known_popularity_labels_are_accepted(session, label):
    save(session, a_pick(popularity_label=label))

    assert session.scalars(select(DailyPick)).one().popularity_label == label


@pytest.mark.parametrize("label", ["popular", "Unknown", ""])
def test_other_popularity_labels_are_refused(session, label):
    with pytest.raises(IntegrityError, match="popularity_label_known"):
        save(session, a_pick(popularity_label=label))


def test_any_genre_is_accepted(session):
    save(session, a_pick(genre="a genre nobody has listed yet"))

    pick = session.scalars(select(DailyPick)).one()
    assert pick.genre == "a genre nobody has listed yet"


def test_song_in_a_daily_pick_cannot_be_deleted(session):
    save(session, a_pick())
    session.delete(session.scalars(select(Song)).one())

    with pytest.raises(IntegrityError, match="fk_daily_picks_song_id"):
        session.commit()


def test_replaced_song_stays_stored(session):
    save(session, a_pick(song=a_song(1)))
    pick = session.scalars(select(DailyPick)).one()

    pick.song = a_song(2)
    session.commit()
    session.expunge_all()

    pick = session.scalars(select(DailyPick)).one()
    assert (pick.date, pick.song.title) == (CHRISTMAS, "Title 2")
    titles = session.scalars(select(Song.title).order_by(Song.title)).all()
    assert titles == ["Title 1", "Title 2"]
