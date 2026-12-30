from datetime import date, timedelta

import pytest
from sqlalchemy import select

from songaday.models import DailyPick, Song

TODAY = date(2026, 12, 30)

pytestmark = pytest.mark.usefixtures("now")


@pytest.fixture
def get_today(migrated_app, session):
    """Ask for today's Daily Pick, as the page will."""
    return lambda: migrated_app.test_client().get("/api/today")


@pytest.fixture
def save_pick(session):
    def save_pick(day, **song_details):
        song = Song(
            **{
                "recording_mbid": f"00000000-0000-4000-8000-{day.toordinal():012}",
                "title": f"Song for {day}",
                "artist": "Artist",
                **song_details,
            }
        )
        session.add(
            DailyPick(
                date=day,
                song=song,
                genre="Trip Hop",
                popularity_label="Moderate",
                listener_count=12345,
            )
        )
        session.commit()
        # Forget what was saved, so that reading it back asks Postgres.
        session.expunge_all()

    return save_pick


def test_no_daily_picks_gives_a_503_with_a_message(get_today):
    response = get_today()

    assert response.status_code == 503
    assert response.json == {"error": "No Daily Pick is available yet."}


def test_todays_pick_is_returned_with_every_detail(get_today, save_pick):
    save_pick(
        TODAY,
        title="Glory Box",
        artist="Portishead",
        album="Dummy",
        year=1994,
        cover_release_mbid="39a6464c-3131-41a7-b44e-cb19416678e0",
        apple_url="https://music.apple.com/song/1",
        clip_url="https://audio.example/clip.m4a",
        explicit=False,
    )

    response = get_today()

    assert response.status_code == 200
    assert response.json == {
        "date": "2026-12-30",
        "title": "Glory Box",
        "artist": "Portishead",
        "album": "Dummy",
        "year": 1994,
        "cover_url": (
            "https://coverartarchive.org/release/"
            "39a6464c-3131-41a7-b44e-cb19416678e0/front-500"
        ),
        "genre": "Trip Hop",
        "popularity_label": "Moderate",
        "listener_count": 12345,
        "explicit": False,
        "apple_url": "https://music.apple.com/song/1",
        "clip_url": "https://audio.example/clip.m4a",
    }


def test_unknown_details_are_null(get_today, save_pick):
    save_pick(TODAY)

    details = get_today().json

    unknown = {name for name, value in details.items() if value is None}
    assert unknown == {
        "album",
        "year",
        "cover_url",
        "explicit",
        "apple_url",
        "clip_url",
    }


def test_a_replaced_pick_shows_its_new_song(get_today, save_pick, session):
    save_pick(TODAY, title="Old")
    old = get_today()

    pick = session.scalars(select(DailyPick)).one()
    pick.song = Song(
        recording_mbid="00000000-0000-4000-8000-000000000001",
        title="New",
        artist="Artist",
    )
    session.commit()
    session.expunge_all()
    new = get_today()

    assert old.json["title"] == "Old"
    assert new.json["title"] == "New"


def test_a_missing_day_gives_the_latest_earlier_pick_under_its_own_date(
    get_today, save_pick
):
    for day in (date(2026, 11, 2), date(2026, 12, 27), date(2026, 12, 26)):
        save_pick(day)

    response = get_today()

    assert response.status_code == 200
    assert response.json["date"] == "2026-12-27"
    assert response.json["title"] == "Song for 2026-12-27"


def test_a_future_pick_is_never_returned(get_today, save_pick):
    save_pick(TODAY + timedelta(days=1))

    response = get_today()

    assert response.status_code == 503
    assert response.json == {"error": "No Daily Pick is available yet."}


def test_a_future_pick_does_not_hide_an_earlier_one(get_today, save_pick):
    save_pick(TODAY - timedelta(days=2))
    save_pick(TODAY + timedelta(days=1))

    assert get_today().json["date"] == "2026-12-28"


def test_the_pick_changes_at_midnight_utc(get_today, save_pick, now):
    save_pick(TODAY)
    save_pick(TODAY + timedelta(days=1))

    # The clock starts a minute before midnight.
    before = get_today()
    now.time += timedelta(minutes=1)
    after = get_today()

    assert before.json["date"] == "2026-12-30"
    assert after.json["date"] == "2026-12-31"


def test_answers_are_never_stored(get_today, save_pick):
    without_a_pick = get_today()
    save_pick(TODAY)
    with_a_pick = get_today()

    assert without_a_pick.headers["Cache-Control"] == "no-store"
    assert with_a_pick.headers["Cache-Control"] == "no-store"


def test_turning_clips_off_hides_the_clip_but_keeps_the_apple_link(
    get_today, save_pick, migrated_app, monkeypatch
):
    save_pick(
        TODAY,
        apple_url="https://music.apple.com/song/1",
        clip_url="https://audio.example/clip.m4a",
    )
    monkeypatch.setitem(migrated_app.config, "CLIPS_ENABLED", False)

    response = get_today()

    assert response.json["clip_url"] is None
    assert response.json["apple_url"] == "https://music.apple.com/song/1"
