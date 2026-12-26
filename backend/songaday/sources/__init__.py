"""Where music details come from. Each source has its own module."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    """A title that could be chosen for a Daily Pick. None means unknown."""

    recording_mbid: str
    title: str
    artist: str
    listener_count: int
    album: str | None = None
    # The album's year, which may be later than the song's.
    year: int | None = None
    cover_release_mbid: str | None = None
    length_ms: int | None = None
