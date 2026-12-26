"""Find Candidates on ListenBrainz."""

import requests

from songaday.sources import Candidate

API = "https://api.listenbrainz.org/1"
USER_AGENT = "SongADay/0.1 ( https://github.com/SkabaYay/song-a-day )"
TIMEOUT_SECONDS = 30
MATCHES_WANTED = 500


class ListenBrainzClient:
    def find_candidates(self, genre, pop_begin, pop_end):
        """Return every Candidate found for a Genre, in no particular order.

        Different recordings of one title are returned as separate Candidates.

        The popularity range is a percentage, where 0 is the MOST popular.
        """
        mbids = self._matching_recordings(genre, pop_begin, pop_end)
        if not mbids:
            return []
        counts = self._listener_counts(mbids)
        if not counts:
            return []
        metadata = self._metadata(list(counts))
        candidates = [
            _candidate(mbid, count, metadata[mbid])
            for mbid, count in counts.items()
            if mbid in metadata
        ]
        return [candidate for candidate in candidates if candidate]

    def _matching_recordings(self, genre, pop_begin, pop_end):
        matches = self._request(
            "GET",
            "/lb-radio/tags",
            params={
                "tag": genre,
                "operator": "OR",
                "pop_begin": pop_begin,
                "pop_end": pop_end,
                "count": MATCHES_WANTED,
            },
        )
        # Other matches mean only that the artist or album has the tag.
        mbids = [
            match["recording_mbid"]
            for match in matches
            if match["source"] == "recording"
        ]
        return list(dict.fromkeys(mbids))

    def _listener_counts(self, mbids):
        rows = self._request(
            "POST", "/popularity/recording", json={"recording_mbids": mbids}
        )
        counts = {row["recording_mbid"]: row["total_user_count"] for row in rows}
        return {mbid: counts[mbid] for mbid in mbids if counts.get(mbid) is not None}

    def _metadata(self, mbids):
        return self._request(
            "POST",
            "/metadata/recording/",
            json={"recording_mbids": mbids, "inc": "artist release"},
        )

    def _request(self, method, path, **kwargs):
        reply = requests.request(
            method,
            API + path,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
            **kwargs,
        )
        return reply.json()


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
