import json
from pathlib import Path

import pytest

from songaday.sources import Candidate
from songaday.sources.listenbrainz import ListenBrainzClient

RECORDED = Path(__file__).parent / "recorded" / "listenbrainz"
TAGS = "https://api.listenbrainz.org/1/lb-radio/tags"
POPULARITY = "https://api.listenbrainz.org/1/popularity/recording"
METADATA = "https://api.listenbrainz.org/1/metadata/recording/"

PETITS_MACHINS = "004f4875-ef73-4587-ac06-2317ca868a69"
ECHOES_OF_SPAIN = "a0363b0d-f3e0-433e-bfdc-e308f62ca9e3"
CAMEL = "06404222-bfcb-48a1-8728-1dcd4458533b"


class Replies:
    """Real replies for moderately popular jazz, which a test may alter."""

    def __init__(self):
        self.tags = self._read("tags")
        self.popularity = self._read("popularity")
        self.metadata = self._read("metadata")

    @staticmethod
    def _read(name):
        return json.loads((RECORDED / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def replies():
    return Replies()


@pytest.fixture
def find(http, replies):
    """Find Candidates, with ListenBrainz giving the test's replies."""

    def find(genre="jazz", pop_begin=10, pop_end=50):
        http.get(TAGS, json=replies.tags)
        http.post(POPULARITY, json=replies.popularity)
        http.post(METADATA, json=replies.metadata)
        return ListenBrainzClient().find_candidates(genre, pop_begin, pop_end)

    return find


def mbids(candidates):
    return [candidate.recording_mbid for candidate in candidates]


def test_candidates_are_complete(find):
    assert find()[0] == Candidate(
        recording_mbid=PETITS_MACHINS,
        title="Petits Machins (Little Stuff)",
        artist="Miles Davis",
        listener_count=6323,
        album="Filles de Kilimanjaro",
        year=1990,
        cover_release_mbid="6b29fce8-b7b7-43cb-9300-ec6b90abd695",
        length_ms=487333,
    )


def test_a_release_without_a_cover_is_kept_with_its_cover_unknown(find):
    echoes_of_spain = find()[1]

    assert echoes_of_spain.recording_mbid == ECHOES_OF_SPAIN
    assert echoes_of_spain.album == "Naguine / Echoes of Spain"
    assert echoes_of_spain.cover_release_mbid is None


@pytest.mark.parametrize("release", [{}, None])
def test_a_recording_without_an_album_or_length_is_kept(find, replies, release):
    replies.metadata[CAMEL]["release"] = release
    del replies.metadata[CAMEL]["recording"]["length"]

    assert find()[2] == Candidate(
        recording_mbid=CAMEL,
        title="Camel",
        artist="BADBADNOTGOOD",
        listener_count=4919,
        album=None,
        year=None,
        cover_release_mbid=None,
        length_ms=None,
    )


def test_only_recording_matches_with_metadata_are_kept(find):
    # The replies also hold an artist match, an album match, and a recording
    # that ListenBrainz has no metadata for.
    assert mbids(find()) == [PETITS_MACHINS, ECHOES_OF_SPAIN, CAMEL]


@pytest.mark.parametrize("source", ["artist", "release-group"])
def test_other_matches_are_dropped_even_when_their_details_are_known(
    find, replies, source
):
    for match in replies.tags:
        if match["recording_mbid"] == CAMEL:
            match["source"] = source

    assert mbids(find()) == [PETITS_MACHINS, ECHOES_OF_SPAIN]


def test_a_recording_with_a_null_listener_count_is_dropped(find, replies):
    for row in replies.popularity:
        if row["recording_mbid"] == CAMEL:
            row["total_user_count"] = None

    assert mbids(find()) == [PETITS_MACHINS, ECHOES_OF_SPAIN]


@pytest.mark.parametrize("part", ["recording", "artist"])
@pytest.mark.parametrize("details", [{}, {"name": None}, {"name": ""}, {"name": " "}])
def test_a_recording_without_a_title_or_artist_is_dropped(
    find, replies, part, details
):
    replies.metadata[CAMEL][part] = details

    assert mbids(find()) == [PETITS_MACHINS, ECHOES_OF_SPAIN]


def test_a_repeated_recording_is_returned_once(find, replies):
    replies.tags += replies.tags

    assert mbids(find()) == [PETITS_MACHINS, ECHOES_OF_SPAIN, CAMEL]


def test_different_recordings_of_one_title_are_both_returned(find, replies):
    replies.metadata[CAMEL]["recording"]["name"] = "Echoes of Spain"
    replies.metadata[CAMEL]["artist"]["name"] = "Django Reinhardt"

    assert mbids(find()) == [PETITS_MACHINS, ECHOES_OF_SPAIN, CAMEL]


def urls(http):
    return [call.request.url.partition("?")[0] for call in http.calls]


def body(call):
    return json.loads(call.request.body)


def test_the_genre_and_popularity_range_are_sent_exactly_as_given(find, http):
    find("Drum & Bass/été", 0, 10)

    assert http.calls[0].request.params == {
        "tag": "Drum & Bass/été",
        "operator": "OR",
        "pop_begin": "0",
        "pop_end": "10",
        "count": "500",
    }


def test_listener_counts_and_metadata_are_each_fetched_as_one_batch(
    find, http, replies
):
    replies.popularity[-1]["total_user_count"] = None  # Camel

    find()

    assert urls(http) == [TAGS, POPULARITY, METADATA]
    no_metadata = "ccee4502-83b6-4243-ad3b-7c964e5b2b92"
    assert body(http.calls[1]) == {
        "recording_mbids": [PETITS_MACHINS, no_metadata, ECHOES_OF_SPAIN, CAMEL]
    }
    # Nothing more is asked about a recording already dropped.
    assert body(http.calls[2]) == {
        "recording_mbids": [PETITS_MACHINS, no_metadata, ECHOES_OF_SPAIN],
        "inc": "artist release",
    }


def test_no_matches_gives_no_candidates_and_no_further_requests(find, http, replies):
    replies.tags = []

    assert find() == []
    assert urls(http) == [TAGS]


def test_no_listener_counts_gives_no_candidates_and_no_further_requests(
    find, http, replies
):
    for row in replies.popularity:
        row["total_user_count"] = None

    assert find() == []
    assert urls(http) == [TAGS, POPULARITY]


def test_no_metadata_gives_no_candidates(find, replies):
    replies.metadata = {}

    assert find() == []


def test_every_request_names_the_site_and_times_out_after_30_seconds(find, http):
    find()

    assert len(http.calls) == 3
    for call in http.calls:
        assert call.request.headers["User-Agent"] == (
            "SongADay/0.1 ( https://github.com/SkabaYay/song-a-day )"
        )
        assert call.request.req_kwargs["timeout"] == 30
