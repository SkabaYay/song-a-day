"""Decide what each Daily Pick may be. Nothing here uses a network or database."""

from datetime import timedelta
from typing import NamedTuple

from songaday.matching import matching_key

# Shown to Visitors, and lower-cased to search. The groups are only for reading.
GENRES = (
    # Rock
    "Rock", "Alternative Rock", "Art Rock", "Blues Rock", "Britpop", "Classic Rock",
    "Country Rock", "Emo", "Folk Rock", "Garage Rock", "Grunge", "Hard Rock",
    "Hardcore Punk", "Indie Rock", "Math Rock", "Pop Punk", "Pop Rock", "Post-Punk",
    "Post-Rock", "Power Pop", "Progressive Rock", "Psychedelic Rock", "Punk",
    "Shoegaze", "Soft Rock", "Southern Rock", "Stoner Rock", "Surf Rock",
    # Metal
    "Metal", "Black Metal", "Death Metal", "Doom Metal", "Metalcore", "Nu Metal",
    "Power Metal", "Progressive Metal", "Thrash Metal",
    # Electronic
    "Electronic", "Ambient", "Big Beat", "Breakbeat", "Chillout", "Downtempo",
    "Drum and Bass", "Dubstep", "Electro", "Electroclash", "Eurodance", "House",
    "IDM", "Industrial", "Lounge", "Progressive House", "Psytrance", "Synth-Pop",
    "Techno", "Trance", "Trip Hop", "UK Garage", "Disco", "New Wave",
    # Pop, hip hop and soul
    "Pop", "Baroque Pop", "Dream Pop", "Indie Pop", "Hip Hop", "Gangsta Rap",
    "Jazz Rap", "R&B", "Soul", "Neo Soul", "Motown", "Funk", "Gospel",
    "Singer-Songwriter",
    # Jazz, blues and classical
    "Jazz", "Acid Jazz", "Bebop", "Jazz Fusion", "Smooth Jazz", "Swing", "Blues",
    "Rockabilly", "Classical", "Opera",
    # Folk and country
    "Folk", "Americana", "Bluegrass", "Celtic", "Country",
    # Caribbean, Latin and African
    "Reggae", "Dancehall", "Dub", "Rocksteady", "Ska", "Latin", "Bossa Nova",
    "Flamenco", "Salsa", "Tango", "Afrobeat",
)
GENRE_GAP = timedelta(days=7)


class LabelRanges(NamedTuple):
    # The part of ListenBrainz's popularity scale to search, where 0 is the MOST
    # popular. It only narrows the search, so many Candidates don't fit.
    pop_begin: int
    pop_end: int
    # The Listener Counts that fit, from `fewest` up to but not including `limit`.
    fewest: int
    limit: float


LABELS = {
    "Popular": LabelRanges(0, 10, 40_000, float("inf")),
    "Moderate": LabelRanges(10, 50, 5_000, 40_000),
    "Niche": LabelRanges(50, 90, 300, 5_000),
}

# Pairs whose Candidates are mostly wrong for the Genre. Pairs with none needn't be
# listed, as another is tried instead.
BLOCKED = {
    ("Classical", "Popular"),
    ("Opera", "Popular"),
    ("Gospel", "Popular"),
    ("Afrobeat", "Popular"),
    ("UK Garage", "Popular"),
}


def draw(day, genres_by_date, tried, rng):
    """Return a random Genre and Popularity Label to try for a date."""
    nearby = {
        genre
        for other, genre in genres_by_date.items()
        if other != day and abs(other - day) <= GENRE_GAP
    }
    labels_by_genre = {
        genre: [
            label
            for label in LABELS
            if (genre, label) not in BLOCKED and (genre, label) not in tried
        ]
        for genre in GENRES
        if genre not in nearby
    }
    # Choosing the Genre first keeps its chance equal when a label is blocked.
    genre = rng.choice([genre for genre, labels in labels_by_genre.items() if labels])
    return genre, rng.choice(labels_by_genre[genre])


def choose(candidates, label, used_keys, used_mbids, rng):
    """Return a random unused Candidate that fits the label, or None."""
    recordings_by_song = {}
    for candidate in candidates:
        key = matching_key(candidate.title, candidate.artist)
        used = key in used_keys or candidate.recording_mbid in used_mbids
        fits = LABELS[label].fewest <= candidate.listener_count < LABELS[label].limit
        if fits and not used:
            recordings_by_song.setdefault(key, []).append(candidate)
    if not recordings_by_song:
        return None
    recordings = rng.choice(list(recordings_by_song.values()))
    return max(recordings, key=lambda recording: recording.listener_count)
