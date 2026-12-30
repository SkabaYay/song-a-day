from collections import Counter
from datetime import date, timedelta
from random import Random

import pytest

from songaday.matching import matching_key
from songaday.picker import GENRES, choose, draw
from songaday.sources import Candidate

DAY = date(2026, 12, 25)


def draws(genres_by_date=None, tried=(), times=5000):
    rng = Random(1)
    return [draw(DAY, genres_by_date or {}, tried, rng) for _ in range(times)]


def drawn_genres(genres_by_date):
    return {genre for genre, _ in draws(genres_by_date)}


def test_every_genre_can_be_drawn():
    assert len(GENRES) == 101
    assert drawn_genres({}) == set(GENRES)


@pytest.mark.parametrize("days", [-7, -1, 1, 7])
def test_a_genre_used_within_7_days_either_way_is_not_drawn(days):
    nearby = {DAY + timedelta(days): "Jazz"}

    assert drawn_genres(nearby) == set(GENRES) - {"Jazz"}


@pytest.mark.parametrize("days", [-8, 8])
def test_a_genre_used_8_days_away_can_be_drawn(days):
    assert "Jazz" in drawn_genres({DAY + timedelta(days): "Jazz"})


def test_the_dates_own_genre_can_be_drawn_again():
    assert "Jazz" in drawn_genres({DAY: "Jazz"})


def test_genres_and_labels_have_equal_chances():
    drawn = draws(times=30_000)

    genres = Counter(genre for genre, _ in drawn)
    assert min(genres.values()) > 200 and max(genres.values()) < 400
    blocked = {"Classical", "Opera", "Gospel", "Afrobeat", "UK Garage"}
    labels = Counter(label for genre, label in drawn if genre not in blocked)
    assert labels.keys() == {"Popular", "Moderate", "Niche"}
    assert max(labels.values()) - min(labels.values()) < 600


@pytest.mark.parametrize(
    "genre", ["Classical", "Opera", "Gospel", "Afrobeat", "UK Garage"]
)
def test_blocked_pairs_are_never_drawn(genre):
    assert {label for drawn, label in draws() if drawn == genre} == {
        "Moderate",
        "Niche",
    }


def test_a_pair_already_tried_is_not_drawn_again():
    tried = {("Jazz", "Popular"), ("Rock", "Popular"), ("Rock", "Moderate")}
    tried |= {("Classical", "Moderate"), ("Classical", "Niche")}

    drawn = set(draws(tried=tried))

    assert not drawn & tried
    assert {("Jazz", "Moderate"), ("Jazz", "Niche"), ("Rock", "Niche")} <= drawn


def a_candidate(title="Take Five", listeners=10_000, mbid="mbid", artist="Artist"):
    return Candidate(
        recording_mbid=mbid, title=title, artist=artist, listener_count=listeners
    )


def choices(*candidates, label="Moderate", used_keys=(), used_mbids=(), times=300):
    rng = Random(1)
    return [
        choose(candidates, label, used_keys, used_mbids, rng) for _ in range(times)
    ]


@pytest.mark.parametrize(
    ("listeners", "fitting"),
    [
        (0, None),
        (299, None),
        (300, "Niche"),
        (4_999, "Niche"),
        (5_000, "Moderate"),
        (39_999, "Moderate"),
        (40_000, "Popular"),
        (2_000_000, "Popular"),
    ],
)
def test_a_candidate_is_chosen_only_for_the_label_its_listeners_fit(listeners, fitting):
    candidate = a_candidate(listeners=listeners)

    for label in ("Popular", "Moderate", "Niche"):
        expected = candidate if label == fitting else None
        assert set(choices(candidate, label=label, times=1)) == {expected}


def test_no_candidates_means_no_choice():
    assert choices(times=1) == [None]


def test_a_used_song_is_not_chosen_as_another_recording():
    used = {matching_key("Take Five", "Artist")}

    live = a_candidate("Take Five (Live)", mbid="another")

    assert choices(live, used_keys=used, times=1) == [None]


def test_a_used_recording_is_not_chosen_under_a_new_title():
    renamed = a_candidate("A new title", mbid="used")

    assert choices(renamed, used_mbids={"used"}, times=1) == [None]


def test_the_recording_with_the_most_listeners_is_chosen():
    studio = a_candidate("Take Five", 20_000, "studio")
    live = a_candidate("Take Five (Live)", 6_000, "live")
    demo = a_candidate("Take Five (Demo)", 7_000, "demo")

    assert set(choices(live, studio, demo)) == {studio}


def test_songs_have_equal_chances_however_many_recordings_they_have():
    recordings = [
        a_candidate(f"Take Five (Live {year})", mbid=str(year))
        for year in range(1960, 1970)
    ]
    other = a_candidate("So What", mbid="other")

    chosen = choices(*recordings, other, times=2000)

    assert 900 < chosen.count(other) < 1100
