import json
import logging
import traceback
from pathlib import Path

import pytest
import requests

from songaday.sources import Candidate, MusicSourceError
from songaday.sources import listenbrainz
from songaday.sources.listenbrainz import ListenBrainzClient

RECORDED = Path(__file__).parent / "recorded" / "listenbrainz"
TAGS = "https://api.listenbrainz.org/1/lb-radio/tags"
POPULARITY = "https://api.listenbrainz.org/1/popularity/recording"
METADATA = "https://api.listenbrainz.org/1/metadata/recording/"

PETITS_MACHINS = "004f4875-ef73-4587-ac06-2317ca868a69"
ECHOES_OF_SPAIN = "a0363b0d-f3e0-433e-bfdc-e308f62ca9e3"
CAMEL = "06404222-bfcb-48a1-8728-1dcd4458533b"
NO_METADATA = "ccee4502-83b6-4243-ad3b-7c964e5b2b92"


class Replies:
    """Real replies for moderately popular jazz, which a test may alter."""

    def __init__(self):
        self.tags = self._read("tags")
        self.popularity = self._read("popularity")
        self.metadata = self._read("metadata")

    @staticmethod
    def _read(name):
        return json.loads((RECORDED / f"{name}.json").read_text(encoding="utf-8"))


class FakeClock:
    """Stands in for the time module, noting each wait instead of waiting."""

    def __init__(self):
        self.now = 1000.0
        self.waits = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(listenbrainz, "time", clock)
    return clock


@pytest.fixture
def replies():
    return Replies()


@pytest.fixture
def find(http, replies):
    """Find Candidates, with ListenBrainz giving the test's replies."""

    def find(genre="jazz", pop_begin=10, pop_end=50, token=None):
        # Given json=None, `responses` would send nothing instead of a null.
        http.get(TAGS, body=json.dumps(replies.tags))
        http.post(POPULARITY, body=json.dumps(replies.popularity))
        http.post(METADATA, body=json.dumps(replies.metadata))
        client = ListenBrainzClient(token)
        return client.find_candidates(genre, pop_begin, pop_end)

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
    assert body(http.calls[1]) == {
        "recording_mbids": [PETITS_MACHINS, NO_METADATA, ECHOES_OF_SPAIN, CAMEL]
    }
    # Nothing more is asked about a recording already dropped.
    assert body(http.calls[2]) == {
        "recording_mbids": [PETITS_MACHINS, NO_METADATA, ECHOES_OF_SPAIN],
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


def test_a_token_is_sent_with_every_request(find, http):
    find(token="secret-token")

    assert [call.request.headers["Authorization"] for call in http.calls] == [
        "Token secret-token"
    ] * 3


def test_no_authorization_is_sent_without_a_token(find, http):
    find()

    assert len(http.calls) == 3
    assert not any("Authorization" in call.request.headers for call in http.calls)


@pytest.mark.parametrize("token", ["secret\ntoken", "secret-t\u00f6ken"])
def test_a_token_that_cannot_be_sent_is_refused_without_showing_it(token):
    # Otherwise the error about the header would quote it.
    with pytest.raises(MusicSourceError, match="token") as error:
        ListenBrainzClient(token)

    assert "secret" not in str(error.value)


def limit(remaining, reset_in):
    return {
        "X-RateLimit-Remaining": str(remaining),
        "X-RateLimit-Reset-In": str(reset_in),
    }


def test_calls_are_at_least_a_second_apart(find, clock):
    find()

    assert clock.waits == [1, 1]


def test_spacing_also_applies_between_searches(http, clock):
    http.get(TAGS, json=[])
    client = ListenBrainzClient()

    client.find_candidates("jazz", 0, 10)
    clock.now += 0.25
    client.find_candidates("soul", 0, 10)
    clock.now += 5
    client.find_candidates("funk", 0, 10)

    assert clock.waits == [0.75]


@pytest.mark.parametrize(
    "remaining, reset_in, wait", [(0, 8, 8), (0, 60, 60), (0, 0, 1), (1, 8, 1)]
)
def test_waits_for_the_limit_to_reset_when_no_calls_remain(
    find, http, replies, clock, remaining, reset_in, wait
):
    http.get(TAGS, json=replies.tags, headers=limit(remaining, reset_in))

    assert len(find()) == 3
    assert clock.waits == [wait, 1]


@pytest.mark.parametrize("reset_in", [None, "soon"])
def test_an_unreadable_reset_time_is_ignored(find, http, replies, clock, reset_in):
    headers = limit(0, reset_in)
    if reset_in is None:
        del headers["X-RateLimit-Reset-In"]
    http.get(TAGS, json=replies.tags, headers=headers)

    assert len(find()) == 3
    assert clock.waits == [1, 1]


def test_a_wait_of_over_a_minute_is_refused(find, http, replies, clock):
    http.get(TAGS, json=replies.tags, headers=limit(0, 61))

    with pytest.raises(MusicSourceError, match="61 seconds"):
        find()

    assert clock.waits == []
    assert urls(http) == [TAGS]


def test_a_long_wait_does_not_spoil_a_search_that_needs_no_more_calls(
    find, http, replies, clock
):
    http.get(TAGS, json=replies.tags)
    http.post(POPULARITY, json=replies.popularity)
    http.post(METADATA, json=replies.metadata, headers=limit(0, 3600))

    assert len(find()) == 3


BRIEF_PROBLEMS = {
    "timeout": {"body": requests.Timeout("too slow")},
    "connection error": {"body": requests.ConnectionError("no route")},
    "reply cut short": {"body": requests.exceptions.ChunkedEncodingError("cut")},
    "429": {"status": 429},
    "500": {"status": 500},
    "503": {"status": 503},
    "not JSON": {"body": "<html>Sorry</html>"},
}


@pytest.fixture(params=BRIEF_PROBLEMS.values(), ids=BRIEF_PROBLEMS.keys())
def problem(request):
    return request.param


def test_a_brief_problem_is_retried_after_1_and_then_2_seconds(
    find, http, clock, problem
):
    http.get(TAGS, **problem)
    http.get(TAGS, **problem)

    assert len(find()) == 3
    assert clock.waits == [1, 2, 1, 1]


def test_a_lasting_problem_is_reported_after_3_attempts(find, http, clock, problem):
    for _ in range(3):
        http.get(TAGS, **problem)

    with pytest.raises(MusicSourceError, match="GET /lb-radio/tags"):
        find()

    assert urls(http) == [TAGS] * 3
    assert clock.waits == [1, 2]


@pytest.mark.parametrize(
    "method, url, path",
    [
        ("GET", TAGS, "/lb-radio/tags"),
        ("POST", POPULARITY, "/popularity/recording"),
        ("POST", METADATA, "/metadata/recording/"),
    ],
)
def test_the_error_says_which_request_failed_and_why(find, http, method, url, path):
    for _ in range(3):
        http.add(method, url, status=503)

    with pytest.raises(MusicSourceError, match=f"{method} {path}.*HTTP 503"):
        find()


@pytest.mark.parametrize("status", [400, 401, 404])
def test_other_client_errors_are_not_retried(find, http, clock, status):
    http.get(TAGS, status=status)

    with pytest.raises(MusicSourceError, match=f"GET /lb-radio/tags.*HTTP {status}"):
        find()

    assert urls(http) == [TAGS]
    assert clock.waits == []


def test_after_a_429_the_reset_time_replaces_the_usual_wait(find, http, clock):
    http.get(TAGS, status=429, headers={"X-RateLimit-Reset-In": "7"})
    http.get(TAGS, status=429, headers={"X-RateLimit-Reset-In": "1"})

    assert len(find()) == 3
    assert clock.waits == [7, 1, 1, 1]


def test_a_429_asking_for_over_a_minute_is_not_retried(find, http, clock):
    http.get(TAGS, status=429, headers={"X-RateLimit-Reset-In": "3600"})

    with pytest.raises(MusicSourceError, match="GET /lb-radio/tags.*3600 seconds"):
        find()

    assert urls(http) == [TAGS]
    assert clock.waits == []


def test_a_retry_also_waits_for_the_limit_to_reset(find, http, clock):
    http.get(TAGS, status=503, headers=limit(0, 9))

    assert len(find()) == 3
    assert clock.waits == [9, 1, 1]


ERROR_REPLY = {"code": 500, "error": "Something went wrong"}


@pytest.mark.parametrize(
    "part, reply",
    [
        ("tags", {}),
        ("tags", None),
        ("tags", ERROR_REPLY),
        ("tags", ["text"]),
        ("tags", [{"mbid": CAMEL, "source": "recording"}]),
        ("tags", [{"recording_mbid": CAMEL}]),
        ("tags", [{"recording_mbid": CAMEL, "source": "track"}]),
        (
            "tags",
            [
                {"recording_mbid": CAMEL, "source": "track"},
                {"recording_mbid": ECHOES_OF_SPAIN, "source": "artist"},
            ],
        ),
        ("popularity", {}),
        ("popularity", []),
        ("popularity", [{"recording_mbid": "another", "total_user_count": 5}]),
        ("popularity", ERROR_REPLY),
        ("popularity", [{"recording_mbid": CAMEL}]),
        ("metadata", []),
        ("metadata", None),
        ("metadata", ERROR_REPLY),
        ("metadata", {"payload": {CAMEL: {}}}),
        ("metadata", {CAMEL: {}}),
        ("metadata", {CAMEL: {"recording": {"title": "Camel"}, "artist": {}}}),
        ("metadata", {CAMEL: {"recording": {"name": "Camel"}, "artist": {}}}),
        ("metadata", {CAMEL: "text"}),
        ("metadata", {CAMEL: {"recording": "text"}}),
    ],
)
def test_a_wrongly_shaped_reply_is_an_error_and_not_an_empty_list(
    find, http, replies, part, reply
):
    setattr(replies, part, reply)
    url = {"tags": TAGS, "popularity": POPULARITY, "metadata": METADATA}[part]

    with pytest.raises(MusicSourceError, match="unexpected format"):
        find()

    assert urls(http).count(url) == 3


def test_the_token_never_appears_in_an_error_or_log(find, http, problem, caplog):
    caplog.set_level(logging.DEBUG)
    # Named here because a traceback quotes the line that makes the call.
    token = "secret-token"
    for _ in range(3):
        http.get(TAGS, **problem)

    with pytest.raises(MusicSourceError) as error:
        find(token=token)

    shown = "".join(traceback.format_exception(error.value))
    assert token not in shown + caplog.text


@pytest.mark.parametrize("token", [None, "secret-token"])
def test_a_netrc_file_does_not_change_the_authorization(
    find, http, monkeypatch, tmp_path, token
):
    netrc = tmp_path / "netrc"
    netrc.write_text("default login someone password hidden")
    monkeypatch.setenv("NETRC", str(netrc))

    find(token=token)

    expected = f"Token {token}" if token else None
    assert [call.request.headers.get("Authorization") for call in http.calls] == [
        expected
    ] * 3


def test_a_redirect_is_reported_and_not_followed(find, http):
    # Following it would make a second call without waiting.
    http.get(TAGS, status=302, headers={"Location": POPULARITY})

    with pytest.raises(MusicSourceError, match="GET /lb-radio/tags.*HTTP 302"):
        find()

    assert urls(http) == [TAGS]


def test_an_absurd_reset_time_is_refused(find, http):
    http.get(TAGS, status=429, headers=limit(0, "9" * 400))

    with pytest.raises(MusicSourceError, match="GET /lb-radio/tags"):
        find()


@pytest.mark.parametrize("location", ["http://[bad", "http://caf\xe9/"])
def test_a_redirect_to_an_unreadable_address_is_still_a_music_source_error(
    find, http, location
):
    for _ in range(3):
        http.get(TAGS, status=302, headers={"Location": location})

    with pytest.raises(MusicSourceError, match="GET /lb-radio/tags"):
        find()


def test_absurdly_nested_json_is_still_a_music_source_error(find, http):
    for _ in range(3):
        http.get(TAGS, body="[" * 200_000)

    with pytest.raises(MusicSourceError, match="unexpected format"):
        find()


@pytest.mark.parametrize("details", [None, {}])
def test_a_recording_with_empty_metadata_is_dropped(find, replies, details):
    replies.metadata[CAMEL] = details

    assert mbids(find()) == [PETITS_MACHINS, ECHOES_OF_SPAIN]


def test_only_artist_and_album_matches_gives_no_candidates(find, replies):
    replies.tags = [match for match in replies.tags if match["source"] != "recording"]

    assert find() == []
