"""Find Candidates on ListenBrainz."""

import math
import time

import requests

from songaday.sources import Candidate, MusicSourceError

API = "https://api.listenbrainz.org/1"
USER_AGENT = "SongADay/0.1 ( https://github.com/SkabaYay/song-a-day )"
TIMEOUT_SECONDS = 30
MATCHES_WANTED = 500
SECONDS_BETWEEN_CALLS = 1
LONGEST_WAIT_SECONDS = 60
ATTEMPTS = 3


class ListenBrainzClient:
    def __init__(self, token=None):
        self._next_call_at = 0
        self._headers = {"User-Agent": USER_AGENT}
        if token:
            # The error for an unusable header would quote the token.
            if not (token.isascii() and token.isprintable()):
                raise MusicSourceError(
                    "The ListenBrainz token contains characters that can't be sent."
                )
            self._headers["Authorization"] = f"Token {token}"

    def find_candidates(self, genre, pop_begin, pop_end):
        """Return every Candidate found for a Genre, in no particular order.

        Different recordings of one title are returned as separate Candidates.

        The popularity range is a percentage, where 0 is the MOST popular.

        Raises MusicSourceError if ListenBrainz can't be used. An empty list
        means that it has nothing suitable.
        """
        mbids = self._request(
            "GET",
            "/lb-radio/tags",
            _read_matches,
            params={
                "tag": genre,
                "operator": "OR",
                "pop_begin": pop_begin,
                "pop_end": pop_end,
                "count": MATCHES_WANTED,
            },
        )
        if not mbids:
            return []
        counts = self._request(
            "POST",
            "/popularity/recording",
            _read_listener_counts,
            json={"recording_mbids": mbids},
        )
        counts = {mbid: counts[mbid] for mbid in mbids if mbid in counts}
        if not counts:
            return []
        return self._request(
            "POST",
            "/metadata/recording/",
            lambda metadata: _read_candidates(metadata, counts),
            json={"recording_mbids": list(counts), "inc": "artist release"},
        )

    def _request(self, method, path, read, **kwargs):
        """Return what `read` makes of the reply, retrying brief problems."""
        name = f"ListenBrainz request {method} {path}"
        problem = None
        for attempt in range(1, ATTEMPTS + 1):
            self._wait_for_turn(name, problem)
            retry_wait = attempt  # 1 second, then 2
            try:
                reply = requests.request(
                    method,
                    API + path,
                    headers=self._headers,
                    timeout=TIMEOUT_SECONDS,
                    **kwargs,
                )
            except requests.Timeout:
                problem = f"no reply within {TIMEOUT_SECONDS} seconds"
            except requests.RequestException as error:
                problem = f"{type(error).__name__}: {error}"
            else:
                self._hold(SECONDS_BETWEEN_CALLS)
                reset_in = _reset_in(reply)
                if reset_in and reply.headers.get("X-RateLimit-Remaining") == "0":
                    self._hold(reset_in)

                if reply.status_code < 400:
                    try:
                        return read(reply.json())
                    except (AttributeError, KeyError, TypeError, ValueError):
                        problem = "the reply had an unexpected format"
                else:
                    problem = f"HTTP {reply.status_code}"
                    if reply.status_code < 500 and reply.status_code != 429:
                        raise MusicSourceError(f"{name} failed: {problem}.")
                    if reply.status_code == 429 and reset_in is not None:
                        retry_wait = reset_in
            self._hold(retry_wait)
        raise MusicSourceError(
            f"{name} failed {ATTEMPTS} times. Last problem: {problem}."
        )

    def _hold(self, seconds):
        """Make no call for this long, or longer if already told to."""
        self._next_call_at = max(self._next_call_at, time.monotonic() + seconds)

    def _wait_for_turn(self, name, problem):
        wait = self._next_call_at - time.monotonic()
        if wait > LONGEST_WAIT_SECONDS:
            after = f" after {problem}" if problem else ""
            raise MusicSourceError(
                f"{name} was given up{after}: ListenBrainz asked for a wait of "
                f"{math.ceil(wait)} seconds."
            )
        if wait > 0:
            time.sleep(wait)


def _reset_in(reply):
    """Return the seconds until the rate limit resets, or None if not given."""
    try:
        return int(reply.headers["X-RateLimit-Reset-In"])
    except (KeyError, ValueError):
        return None


def _read_matches(matches):
    """Return the MBID of each recording that itself has the tag, once."""
    _expect(isinstance(matches, list))
    # Other matches mean only that the artist or album has the tag.
    mbids = [
        match["recording_mbid"] for match in matches if match["source"] == "recording"
    ]
    return list(dict.fromkeys(mbids))


def _read_listener_counts(rows):
    """Return the known Listener Counts by MBID."""
    _expect(isinstance(rows, list))
    return {
        row["recording_mbid"]: row["total_user_count"]
        for row in rows
        if row["total_user_count"] is not None
    }


def _read_candidates(metadata, counts):
    """Return a Candidate for each recording with a title and artist."""
    _expect(isinstance(metadata, dict))
    known = [mbid for mbid in counts if mbid in metadata]
    # An error message is also a dict, but has none of the recordings.
    _expect(known or not metadata)
    candidates = [_candidate(mbid, counts[mbid], metadata[mbid]) for mbid in known]
    return [candidate for candidate in candidates if candidate]


def _expect(condition):
    if not condition:
        raise ValueError("Unexpected format")


def _candidate(mbid, listener_count, details):
    """Return a Candidate, or None if its title or artist is unknown."""
    recording = details.get("recording") or {}
    artist = details.get("artist") or {}
    release = details.get("release") or {}
    title, artist_name = recording.get("name"), artist.get("name")
    if not (title and title.strip() and artist_name and artist_name.strip()):
        return None
    return Candidate(
        recording_mbid=mbid,
        title=title,
        artist=artist_name,
        listener_count=listener_count,
        album=release.get("name"),
        year=release.get("year"),
        cover_release_mbid=release.get("caa_release_mbid"),
        length_ms=recording.get("length"),
    )
