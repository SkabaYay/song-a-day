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


class _BriefProblem(Exception):
    """A problem worth retrying, after `wait` seconds if that is known."""

    def __init__(self, message, wait=None):
        super().__init__(message)
        self.wait = wait


class ListenBrainzClient:
    """Finds Candidates. Share one client, as each spaces only its own calls."""

    def __init__(self, token=None):
        # The error for an unusable header would quote the token.
        if token and not (token.isascii() and token.isprintable()):
            raise MusicSourceError(
                "The ListenBrainz token contains characters that can't be sent."
            )
        self._token = token
        self._next_call_at = 0

    def find_candidates(self, genre, pop_begin, pop_end):
        """Return every Candidate found for a Genre, in no particular order.

        Different recordings of one title are returned as separate Candidates.
        Some may already have been used as Songs, which is not checked here.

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
            lambda rows: _read_listener_counts(rows, mbids),
            json={"recording_mbids": mbids},
        )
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
            try:
                return self._attempt(name, method, path, read, **kwargs)
            except _BriefProblem as error:
                problem = str(error)
                # Wait 1 second and then 2, unless told how long. After the last
                # attempt, this delays the client's next search instead.
                self._hold(attempt if error.wait is None else error.wait)
        raise MusicSourceError(
            f"{name} failed {ATTEMPTS} times. Last problem: {problem}."
        )

    def _attempt(self, name, method, path, read, **kwargs):
        try:
            reply = requests.request(
                method,
                API + path,
                headers={"User-Agent": USER_AGENT},
                auth=self._authorize,
                timeout=TIMEOUT_SECONDS,
                # Following a redirect would make another call without waiting.
                allow_redirects=False,
                **kwargs,
            )
        except requests.Timeout:
            raise _BriefProblem(f"no reply within {TIMEOUT_SECONDS} seconds") from None
        # An unreadable redirect address raises a plain ValueError.
        except (requests.RequestException, ValueError) as error:
            raise _BriefProblem(f"{type(error).__name__}: {error}") from None

        self._hold(SECONDS_BETWEEN_CALLS)
        reset_in = _reset_in(reply)
        if reset_in is not None and reply.headers.get("X-RateLimit-Remaining") == "0":
            self._hold(reset_in)

        status = reply.status_code
        if status == 429:
            raise _BriefProblem("HTTP 429", wait=reset_in)
        if status >= 500:
            raise _BriefProblem(f"HTTP {status}")
        if status >= 300:
            raise MusicSourceError(f"{name} failed: HTTP {status}.")
        try:
            return read(reply.json())
        except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
            raise _BriefProblem("the reply had an unexpected format") from None

    def _authorize(self, request):
        """Add the token, if any. Having this also makes requests ignore .netrc."""
        if self._token:
            request.headers["Authorization"] = f"Token {self._token}"
        return request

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
        # A day is already refused, and a huge number would break the arithmetic.
        return min(int(reply.headers["X-RateLimit-Reset-In"]), 24 * 60 * 60)
    except (KeyError, ValueError):
        return None


def _read_matches(matches):
    """Return the MBID of each recording that itself has the tag, once."""
    _expect(isinstance(matches, list))
    # Other matches mean only that the artist or album has the tag.
    mbids = [
        match["recording_mbid"] for match in matches if match["source"] == "recording"
    ]
    # With none left, an unknown source may be "recording" under a new name.
    sources = {match["source"] for match in matches}
    _expect(mbids or sources <= {"artist", "release-group"})
    return list(dict.fromkeys(mbids))


def _read_listener_counts(rows, mbids):
    """Return the known Listener Counts by MBID, in the order asked for."""
    _expect(isinstance(rows, list))
    counts = {row["recording_mbid"]: row["total_user_count"] for row in rows}
    # A recording nobody is known to have played still has a row, with a null.
    _expect(any(mbid in counts for mbid in mbids))
    return {mbid: counts[mbid] for mbid in mbids if counts.get(mbid) is not None}


def _read_candidates(metadata, counts):
    """Return a Candidate for each recording with a title and artist."""
    _expect(isinstance(metadata, dict))
    if not metadata:
        return []
    known = {mbid: metadata[mbid] or {} for mbid in counts if mbid in metadata}
    # One recording may lack a name, but if all do then the format has changed.
    # This also catches an error message, which has none of the recordings.
    for part in ("recording", "artist"):
        _expect(any("name" in (details.get(part) or {}) for details in known.values()))
    candidates = [
        _candidate(mbid, counts[mbid], details) for mbid, details in known.items()
    ]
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
