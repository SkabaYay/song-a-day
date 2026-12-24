import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from songaday.models import Song

TAKE_FIVE = {
    "recording_mbid": "11111111-1111-4111-8111-111111111111",
    "title": "Take Five",
    "artist": "The Dave Brubeck Quartet",
}


def save(session, **details):
    session.add(Song(**details))
    session.commit()
    # Forget what was saved, so that reading it back asks Postgres.
    session.expunge_all()


def only_song(session):
    return session.scalars(select(Song)).one()


def test_song_needs_only_recording_title_and_artist(session):
    save(session, **TAKE_FIVE)

    song = only_song(session)
    assert song.recording_mbid == TAKE_FIVE["recording_mbid"]
    assert song.title == "Take Five"
    assert song.artist == "The Dave Brubeck Quartet"
    assert song.album is None
    assert song.year is None
    assert song.cover_release_mbid is None
    assert song.apple_url is None
    assert song.clip_url is None
    assert song.explicit is None


def test_song_keeps_its_optional_details(session):
    details = {
        "album": "Time Out",
        "year": 1959,
        "cover_release_mbid": "22222222-2222-4222-8222-222222222222",
        "apple_url": "https://music.apple.com/song/1",
        "clip_url": "https://audio.example/clip.m4a",
    }

    save(session, **TAKE_FIVE, **details)

    song = only_song(session)
    assert {name: getattr(song, name) for name in details} == details


@pytest.mark.parametrize("missing", ["recording_mbid", "title", "artist"])
def test_song_without_a_required_detail_is_refused(session, missing):
    details = {name: value for name, value in TAKE_FIVE.items() if name != missing}

    with pytest.raises(IntegrityError, match=f'"{missing}"'):
        save(session, **details)


@pytest.mark.parametrize("explicit", [None, False, True])
def test_unknown_explicit_flag_is_distinct_from_not_explicit(session, explicit):
    save(session, **TAKE_FIVE, explicit=explicit)

    assert only_song(session).explicit is explicit


def test_second_song_with_the_same_recording_is_refused(session):
    save(session, **TAKE_FIVE)

    with pytest.raises(IntegrityError, match="recording_mbid"):
        save(
            session,
            recording_mbid=TAKE_FIVE["recording_mbid"],
            title="Blue Rondo",
            artist="Someone Else",
        )

    session.rollback()
    assert only_song(session).title == "Take Five"


@pytest.mark.parametrize("attempt", ["first", "second"])
def test_each_test_starts_with_no_songs(session, attempt):
    # Whichever of these runs second would see the other's committed song.
    assert session.scalars(select(Song)).all() == []

    save(session, **TAKE_FIVE)


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
@pytest.mark.parametrize("detail", ["title", "artist"])
def test_song_with_a_blank_title_or_artist_is_refused(session, detail, blank):
    with pytest.raises(IntegrityError, match=f"songs_{detail}_not_blank"):
        save(session, **{**TAKE_FIVE, detail: blank})
