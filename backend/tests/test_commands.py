import json
from datetime import UTC, date, datetime, timedelta, timezone
from functools import partial
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select, update

from songaday import commands, picker
from songaday.models import DailyPick, Song

pytestmark = pytest.mark.usefixtures("clock")

API = "https://api.listenbrainz.org/1"
TODAY = date(2026, 12, 30)
NEXT_4_DAYS = [TODAY + timedelta(days) for days in range(4)]

# The label for each part of the popularity scale, and a Listener Count to fit.
SEARCHES = {
    ("0", "10"): ("Popular", 50_000),
    ("10", "50"): ("Moderate", 10_000),
    ("50", "90"): ("Niche", 1_000),
}


class FakeDatetime:
    """Stands in for the datetime class, shortly before midnight in UTC."""

    def __init__(self):
        self.time = datetime(2026, 12, 30, 23, 59, tzinfo=UTC)

    def now(self, tz=None):
        if tz:
            return self.time.astimezone(tz)
        # Without a time zone, Python gives the computer's local time.
        return self.time.astimezone(timezone(timedelta(hours=9))).replace(tzinfo=None)


@pytest.fixture(autouse=True)
def now(monkeypatch):
    now = FakeDatetime()
    monkeypatch.setattr(commands, "datetime", now)
    return now


class FakeListenBrainz:
    """Finds one new Candidate per search, unless a test changes `find` or `fails`."""

    def __init__(self, http):
        self.searches = []
        self.recordings = {}
        self.find = self.a_new_song
        self.fails = lambda: False
        http.add_callback("GET", f"{API}/lb-radio/tags", self._tags)
        http.add_callback("POST", f"{API}/popularity/recording", self._popularity)
        http.add_callback("POST", f"{API}/metadata/recording/", self._metadata)

    def a_new_song(self):
        """Return the MBID and title of each recording found."""
        number = len(self.searches)
        return [(f"00000000-0000-4000-8000-{number:012}", f"Title {number}")]

    def _tags(self, request):
        query = parse_qs(urlsplit(request.url).query)
        label, listeners = SEARCHES[query["pop_begin"][0], query["pop_end"][0]]
        self.searches.append((query["tag"][0], label))
        if self.fails():
            return 400, {}, ""
        found = self.find()
        self.recordings.update({mbid: (title, listeners) for mbid, title in found})
        return self._reply(
            [{"recording_mbid": mbid, "source": "recording"} for mbid, _ in found]
        )

    def _popularity(self, request):
        return self._reply(
            [
                {"recording_mbid": mbid, "total_user_count": self.recordings[mbid][1]}
                for mbid in json.loads(request.body)["recording_mbids"]
            ]
        )

    def _metadata(self, request):
        return self._reply(
            {
                mbid: {
                    "recording": {"name": self.recordings[mbid][0], "length": 1000},
                    "artist": {"name": "Artist"},
                    "release": {
                        "name": "Album",
                        "year": 1999,
                        "caa_release_mbid": "6b29fce8-b7b7-43cb-9300-ec6b90abd695",
                    },
                }
                for mbid in json.loads(request.body)["recording_mbids"]
            }
        )

    @staticmethod
    def _reply(content):
        return 200, {}, json.dumps(content)


@pytest.fixture
def listenbrainz(http):
    return FakeListenBrainz(http)


@pytest.fixture
def run(migrated_app, session):
    def run(*args, **settings):
        result = migrated_app.test_cli_runner(**settings).invoke(args=args)
        # Undo anything the command left unsaved, and forget the rest, so that
        # reading it back asks Postgres.
        session.rollback()
        session.expunge_all()
        return result

    return run


@pytest.fixture
def pick_daily(run):
    return partial(run, "pick-daily")


@pytest.fixture
def replace_pick(run):
    return partial(run, "replace-pick")


@pytest.fixture
def save_pick(session):
    def save_pick(day, genre="A genre", mbid=None, title=None):
        number = 900_000 + day.toordinal()
        song = Song(
            recording_mbid=mbid or f"00000000-0000-4000-8000-{number:012}",
            title=title or f"Saved for {day}",
            artist="Artist",
        )
        session.add(
            DailyPick(
                date=day,
                song=song,
                genre=genre,
                popularity_label="Niche",
                listener_count=300,
            )
        )
        session.commit()

    return save_pick


@pytest.fixture
def lose_first_song(listenbrainz, save_pick):
    """Have another run use the first Song found, just before it can be saved."""

    def lose_first_song(find_later):
        def find():
            if len(listenbrainz.searches) > 1:
                return find_later()
            save_pick(TODAY + timedelta(20), title="Title 1")
            return listenbrainz.a_new_song()

        listenbrainz.find = find

    return lose_first_song


def picks(session):
    return session.scalars(select(DailyPick).order_by(DailyPick.date)).all()


def picked_dates(session):
    return [pick.date for pick in picks(session)]


def test_today_and_the_next_3_days_are_filled(pick_daily, listenbrainz, session):
    result = pick_daily()

    assert result.exit_code == 0
    assert picked_dates(session) == NEXT_4_DAYS
    for number, pick in enumerate(picks(session), start=1):
        assert pick.song.title == f"Title {number}"
        # What was searched for is what was saved.
        assert (pick.genre.lower(), pick.popularity_label) == (
            listenbrainz.searches[number - 1]
        )
        assert pick.genre in picker.GENRES


def test_everything_known_about_the_song_is_saved(pick_daily, listenbrainz, session):
    pick_daily("--days", "1")

    song = session.scalars(select(Song)).one()
    assert song.recording_mbid == "00000000-0000-4000-8000-000000000001"
    assert (song.title, song.artist) == ("Title 1", "Artist")
    assert (song.album, song.year) == ("Album", 1999)
    assert song.cover_release_mbid == "6b29fce8-b7b7-43cb-9300-ec6b90abd695"
    assert (song.apple_url, song.clip_url, song.explicit) == (None, None, None)


def test_each_new_pick_is_printed_on_one_line(pick_daily, listenbrainz, session):
    lines = pick_daily().stdout.splitlines()

    assert len(lines) == 4
    for line, pick in zip(lines, picks(session)):
        assert line == (
            f"{pick.date}: {pick.song.title} by Artist "
            f"({pick.genre}, {pick.popularity_label}, {pick.listener_count:,} listeners)"
        )
    assert lines[0].startswith("2026-12-30: Title 1 by Artist (")


def test_a_second_run_adds_nothing(pick_daily, listenbrainz, session):
    pick_daily()

    result = pick_daily()

    assert result.exit_code == 0
    assert result.stdout == "Every date is already filled.\n"
    assert picked_dates(session) == NEXT_4_DAYS
    assert len(listenbrainz.searches) == 4


def test_a_hole_is_filled_but_missed_past_dates_are_not(
    pick_daily, listenbrainz, session, save_pick
):
    past = TODAY - timedelta(3)
    for day in (past, NEXT_4_DAYS[0], NEXT_4_DAYS[2]):
        save_pick(day)

    pick_daily()

    assert picked_dates(session) == [past, *NEXT_4_DAYS]
    assert picks(session)[1].song.title == f"Saved for {TODAY}"
    assert len(listenbrainz.searches) == 2


def test_the_number_of_days_can_be_chosen(pick_daily, listenbrainz, session):
    pick_daily("--days", "6")

    assert picked_dates(session) == [TODAY + timedelta(days) for days in range(6)]


@pytest.mark.parametrize("days", ["0", "-1", "many"])
def test_an_unusable_number_of_days_is_refused(pick_daily, session, days):
    result = pick_daily("--days", days)

    assert result.exit_code != 0
    assert "--days" in result.stderr
    assert picks(session) == []


def test_a_run_across_midnight_keeps_its_dates(pick_daily, listenbrainz, session, now):
    def find_after_midnight():
        now.time += timedelta(days=1)
        return listenbrainz.a_new_song()

    listenbrainz.find = find_after_midnight

    pick_daily()

    assert picked_dates(session) == NEXT_4_DAYS


@pytest.mark.parametrize("direction", [-1, 1])
def test_genres_on_nearby_dates_are_avoided(
    pick_daily, listenbrainz, session, save_pick, monkeypatch, direction
):
    monkeypatch.setattr(picker, "GENRES", picker.GENRES[:8])
    for days, genre in enumerate(picker.GENRES[:7], start=1):
        save_pick(TODAY + direction * timedelta(days), genre)

    pick_daily("--days", "1")

    pick = session.scalars(select(DailyPick).filter_by(date=TODAY)).one()
    assert pick.genre == picker.GENRES[7]


def test_a_search_with_no_song_is_followed_by_a_different_one(
    pick_daily, listenbrainz, session, monkeypatch
):
    # With only 12 pairs to draw from, a repeat would be almost certain.
    monkeypatch.setattr(picker, "GENRES", picker.GENRES[:4])

    def find_on_the_tenth_try():
        return listenbrainz.a_new_song() if len(listenbrainz.searches) == 10 else []

    listenbrainz.find = find_on_the_tenth_try

    result = pick_daily("--days", "1")

    assert result.exit_code == 0
    assert picks(session)[0].song.title == "Title 10"
    assert len(set(listenbrainz.searches)) == 10


def test_a_date_without_a_song_after_10_tries_stops_the_run(
    pick_daily, listenbrainz, session
):
    def find_only_once():
        return listenbrainz.a_new_song() if len(listenbrainz.searches) == 1 else []

    listenbrainz.find = find_only_once

    result = pick_daily()

    assert result.exit_code == 1
    assert result.stdout.startswith("2026-12-30: Title 1")
    assert result.stderr == (
        "Error: No Song was found for 2026-12-31 after 10 tries. "
        "Service failures: 0. Searches with no usable Candidate: 10.\n"
    )
    assert picked_dates(session) == [TODAY]
    assert len(listenbrainz.searches) == 11


@pytest.mark.parametrize(
    "again",
    [
        ("00000000-0000-4000-8000-000000000002", "title 1 (Live)"),
        ("00000000-0000-4000-8000-000000000001", "A new title"),
    ],
)
def test_a_song_is_never_picked_twice(pick_daily, listenbrainz, session, again):
    listenbrainz.find = lambda: (
        listenbrainz.a_new_song() if len(listenbrainz.searches) == 1 else [again]
    )

    result = pick_daily()

    assert result.exit_code == 1
    assert picked_dates(session) == [TODAY]


def test_a_service_failure_is_followed_by_a_different_search(
    pick_daily, listenbrainz, session, monkeypatch
):
    # With only 12 pairs to draw from, a repeat would be almost certain.
    monkeypatch.setattr(picker, "GENRES", picker.GENRES[:4])
    listenbrainz.fails = lambda: len(listenbrainz.searches) < 10

    result = pick_daily("--days", "1")

    assert (result.exit_code, result.stderr) == (0, "")
    assert picks(session)[0].song.title == "Title 10"
    assert len(set(listenbrainz.searches)) == 10


def test_an_outage_is_told_apart_from_a_lack_of_songs(
    pick_daily, listenbrainz, session
):
    # Today is filled, then 3 of tomorrow's searches fail and 7 find nothing.
    listenbrainz.fails = lambda: 2 <= len(listenbrainz.searches) <= 4
    listenbrainz.find = lambda: (
        listenbrainz.a_new_song() if len(listenbrainz.searches) == 1 else []
    )

    result = pick_daily()

    assert result.exit_code == 1
    assert result.stderr == (
        "Error: No Song was found for 2026-12-31 after 10 tries. "
        "Service failures: 3. Searches with no usable Candidate: 7. Last failure: "
        "ListenBrainz request GET /lb-radio/tags failed: HTTP 400.\n"
    )
    assert picked_dates(session) == [TODAY]
    assert len(listenbrainz.searches) == 11


def test_a_date_filled_by_another_run_is_skipped(
    pick_daily, listenbrainz, session, save_pick
):
    def find_while_another_run_fills_tomorrow():
        if len(listenbrainz.searches) == 2:
            save_pick(NEXT_4_DAYS[1])
        return listenbrainz.a_new_song()

    listenbrainz.find = find_while_another_run_fills_tomorrow

    result = pick_daily()

    assert (result.exit_code, result.stderr) == (0, "")
    assert result.stdout.splitlines()[1] == (
        "2026-12-31: already filled by another run."
    )
    assert picked_dates(session) == NEXT_4_DAYS
    # "Title 2" was found for tomorrow, and must stay available for later.
    titles = session.scalars(select(Song.title)).all()
    assert sorted(titles) == ["Saved for 2026-12-31", "Title 1", "Title 3", "Title 4"]


@pytest.mark.parametrize("number", [2, 11])
def test_a_date_filled_by_another_run_during_failed_searches_is_skipped(
    pick_daily, listenbrainz, session, save_pick, number
):
    # All 10 of tomorrow's searches would fail. Another run fills it during the
    # first or the last of them.
    def fail_while_another_run_fills_tomorrow():
        if len(listenbrainz.searches) == number:
            save_pick(NEXT_4_DAYS[1])
        return 2 <= len(listenbrainz.searches) <= number

    listenbrainz.fails = fail_while_another_run_fills_tomorrow

    result = pick_daily()

    assert (result.exit_code, result.stderr) == (0, "")
    assert picked_dates(session) == NEXT_4_DAYS
    assert len(listenbrainz.searches) == number + 2


def test_another_run_picking_the_same_song_for_the_same_date_is_skipped(
    pick_daily, listenbrainz, session, save_pick
):
    def find_while_another_run_picks_the_same():
        if len(listenbrainz.searches) == 1:
            save_pick(TODAY, title="Title 1")
        return listenbrainz.a_new_song()

    listenbrainz.find = find_while_another_run_picks_the_same

    result = pick_daily("--days", "1")

    assert result.stdout == "2026-12-30: already filled by another run.\n"
    assert len(listenbrainz.searches) == 1


@pytest.mark.parametrize(
    "taken",
    [
        {"title": "Title 1 (Live)"},
        {"mbid": "00000000-0000-4000-8000-000000000001"},
    ],
)
def test_a_song_just_used_by_another_run_is_passed_over(
    pick_daily, listenbrainz, session, save_pick, taken
):
    another_day = TODAY + timedelta(20)

    def find_while_another_run_uses_the_song():
        if len(listenbrainz.searches) == 1:
            save_pick(another_day, **taken)
            return listenbrainz.a_new_song()
        # The same Song again, beside a new one.
        first = ("00000000-0000-4000-8000-000000000001", "Title 1")
        return [first, *listenbrainz.a_new_song()]

    listenbrainz.find = find_while_another_run_uses_the_song

    result = pick_daily("--days", "1")

    assert (result.exit_code, result.stderr) == (0, "")
    assert picked_dates(session) == [TODAY, another_day]
    assert picks(session)[0].song.title == "Title 2"


def test_searches_use_the_token_and_stay_a_second_apart(
    pick_daily, listenbrainz, http, clock, migrated_app, monkeypatch
):
    monkeypatch.setitem(migrated_app.config, "LISTENBRAINZ_TOKEN", "a-token")

    pick_daily("--days", "2")

    sent = [call.request.headers["Authorization"] for call in http.calls]
    assert sent == ["Token a-token"] * 6
    assert clock.waits == [1] * 5


def test_a_title_the_output_cannot_show_does_not_stop_the_run(
    pick_daily, listenbrainz, session
):
    listenbrainz.find = lambda: [
        (mbid, f"夜 {title}") for mbid, title in listenbrainz.a_new_song()
    ]

    # Windows uses this encoding when the output goes to a file.
    result = pick_daily(charset="cp1252")

    assert result.exit_code == 0
    assert result.stdout.startswith("2026-12-30: ? Title 1 by Artist")
    assert picked_dates(session) == NEXT_4_DAYS


def test_an_unusable_token_is_reported_without_a_traceback(
    pick_daily, migrated_app, monkeypatch
):
    monkeypatch.setitem(migrated_app.config, "LISTENBRAINZ_TOKEN", "bad\ntoken")

    result = pick_daily()

    assert result.exit_code == 1
    assert result.stderr == (
        "Error: The ListenBrainz token contains characters that can't be sent.\n"
    )


@pytest.mark.parametrize("day", [TODAY, TODAY + timedelta(3)])
def test_a_pick_for_today_or_later_can_be_replaced(
    replace_pick, listenbrainz, session, save_pick, day
):
    save_pick(day)

    result = replace_pick(str(day))

    assert (result.exit_code, result.stderr) == (0, "")
    pick = picks(session)[0]
    assert picked_dates(session) == [day]
    assert pick.song.title == "Title 1"
    assert [(pick.genre.lower(), pick.popularity_label)] == listenbrainz.searches
    assert result.stdout.splitlines() == [
        f"Old: {day}: Saved for {day} by Artist (A genre, Niche, 300 listeners)",
        f"New: {day}: Title 1 by Artist "
        f"({pick.genre}, {pick.popularity_label}, {pick.listener_count:,} listeners)",
    ]


def test_only_the_dates_own_genre_may_be_drawn_again(
    replace_pick, listenbrainz, session, save_pick, monkeypatch
):
    monkeypatch.setattr(picker, "GENRES", picker.GENRES[:8])
    for days, genre in zip((-7, -3, -1, 0, 1, 2, 5, 7), picker.GENRES):
        save_pick(TODAY + timedelta(days), genre)

    replace_pick(str(TODAY))

    pick = session.scalars(select(DailyPick).filter_by(date=TODAY)).one()
    assert (pick.song.title, pick.genre) == ("Title 1", picker.GENRES[3])


def test_a_replaced_song_is_never_picked_again(
    pick_daily, replace_pick, listenbrainz, session, save_pick
):
    save_pick(TODAY, title="A bad song")
    replace_pick(str(TODAY))
    listenbrainz.find = lambda: [
        ("00000000-0000-4000-8000-000000999999", "A Bad Song (Live)")
    ]

    for result in (pick_daily(), replace_pick(str(TODAY))):
        assert result.exit_code == 1
        assert "Searches with no usable Candidate: 10." in result.stderr

    assert [pick.song.title for pick in picks(session)] == ["Title 1"]


@pytest.mark.parametrize(
    ("day", "problem"),
    [
        ("2026-12-29", "2026-12-29 is in the past"),
        ("2026-12-31", "no pick for 2026-12-31"),
        ("2026-02-30", "2026-02-30"),
        ("tomorrow", "tomorrow"),
    ],
)
def test_a_date_that_cannot_be_replaced_is_refused(
    replace_pick, listenbrainz, session, save_pick, day, problem
):
    save_pick(date(2026, 12, 29))
    save_pick(TODAY)

    result = replace_pick(day)

    assert result.exit_code != 0
    assert problem in result.stderr
    assert result.stdout == ""
    assert [pick.song.title for pick in picks(session)] == [
        "Saved for 2026-12-29",
        "Saved for 2026-12-30",
    ]
    assert listenbrainz.searches == []


def test_the_old_pick_stays_if_no_replacement_is_found(
    replace_pick, listenbrainz, session, save_pick, lose_first_song
):
    save_pick(TODAY)
    # The first Song is refused when saved, the next search fails and the rest
    # find nothing.
    lose_first_song(find_later=list)
    listenbrainz.fails = lambda: len(listenbrainz.searches) == 2

    result = replace_pick(str(TODAY))

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "after 10 tries. Service failures: 1." in result.stderr
    pick = picks(session)[0]
    assert pick.song.title == "Saved for 2026-12-30"
    assert (pick.genre, pick.popularity_label, pick.listener_count) == (
        "A genre",
        "Niche",
        300,
    )


def test_overlapping_replacements_do_not_mix_their_details(
    replace_pick, listenbrainz, session, save_pick, monkeypatch
):
    # With 12 pairs to draw from, 10 tries are sure to include a "Niche" one.
    monkeypatch.setattr(picker, "GENRES", picker.GENRES[:4])
    save_pick(TODAY)

    def find_a_niche_song_while_another_run_replaces_the_pick():
        if listenbrainz.searches[-1][1] != "Niche":
            return []
        # The command's session doesn't notice this, as with a separate run.
        session.execute(
            update(DailyPick).values(popularity_label="Popular", listener_count=50_000),
            execution_options={"synchronize_session": False},
        )
        return listenbrainz.a_new_song()

    listenbrainz.find = find_a_niche_song_while_another_run_replaces_the_pick

    replace_pick(str(TODAY))

    pick = picks(session)[0]
    assert pick.song.title.startswith("Title ")
    assert (pick.popularity_label, pick.listener_count) == ("Niche", 1_000)


def test_a_replacement_song_just_used_by_another_run_is_passed_over(
    replace_pick, listenbrainz, session, save_pick, lose_first_song
):
    save_pick(TODAY)
    lose_first_song(find_later=listenbrainz.a_new_song)

    result = replace_pick(str(TODAY))

    assert (result.exit_code, result.stderr) == (0, "")
    assert picks(session)[0].song.title == "Title 2"
