"""Which Songs Postgres treats as the same, whatever they are called."""

import pytest
from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError

from songaday.models import Song


def save_songs(session, *songs):
    for number, (title, artist) in enumerate(songs, start=1):
        # Different recordings, so only the title and artist can clash.
        mbid = f"00000000-0000-4000-8000-{number:012}"
        session.add(Song(recording_mbid=mbid, title=title, artist=artist))
        session.commit()


def assert_same(session, first, second):
    with pytest.raises(IntegrityError, match="uq_songs_matching_key"):
        save_songs(session, first, second)
    session.rollback()
    assert session.scalar(select(func.count()).select_from(Song)) == 1


def assert_different(session, first, second):
    save_songs(session, first, second)
    assert session.scalar(select(func.count()).select_from(Song)) == 2


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Take Five", "take five!"),
        ("Take Five", "  Take   Five "),
        ("Déjà Vu", "Deja Vu"),
        ("Don't Stop", "Don’t Stop"),
        ("Don't Stop", "Dont Stop"),
        ("Twenty-One", "Twenty One"),
        ("Born in the U.S.A.", "Born in the USA"),
    ],
)
def test_case_accents_punctuation_and_spacing_are_ignored(session, first, second):
    assert_same(session, (first, "Artist"), (second, "Artist"))


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Beyoncé", "BEYONCE"),
        ("Røyksopp", "Royksopp"),
        ("AC/DC", "ac dc"),
        ("J.S. Bach", "J. S. Bach"),
        ("R.E.M.", "R.E.M"),
    ],
)
def test_artists_are_compared_the_same_way(session, first, second):
    assert_same(session, ("Title", first), ("Title", second))


def test_same_title_by_another_artist_is_different(session):
    assert_different(session, ("Hurt", "Nine Inch Nails"), ("Hurt", "Johnny Cash"))


def test_another_title_by_the_same_artist_is_different(session):
    assert_different(session, ("Help!", "The Beatles"), ("Yesterday", "The Beatles"))


def test_title_and_artist_are_not_run_together(session):
    assert_different(session, ("One Two", "Three"), ("One", "Two Three"))


@pytest.mark.parametrize(
    "version",
    [
        "Take Five (Live)",
        "Take Five - Live",
        "Take Five – Live",
        "Take Five [Live]",
        "Take Five (Live at Carnegie Hall, 1963)",
        "Take Five - Live at Carnegie Hall, New York",
        "Take Five - 2011 Remaster",
        "Take Five (Remastered 2011)",
        "Take Five (2011 Digital Remaster)",
        "Take Five (Remix)",
        "Take Five (Some DJ Remix)",
        "Take Five (Demo)",
        "Take Five (Original Demo Version)",
        "Take Five (Acoustic)",
        "Take Five (Live Acoustic Version)",
        "Take Five - Radio Edit",
        "Take Five (Live) [2011 Remaster]",
        "Take Five - Live - 2011 Remaster",
        "Take Five (feat. Someone) [Live]",
        "Take Five (Remix feat. Someone)",
        "Take Five (feat Someone)",
        "Take Five (Re-mastered)",
        "Take Five (50th Anniversary Remaster)",
        "Take Five (Extended Radio Edit)",
    ],
)
def test_versions_of_a_title_are_the_same_song(session, version):
    assert_same(session, ("Take Five", "Artist"), (version, "Artist"))


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Echoes (Part 1)", "Echoes (Part 2)"),
        ("Echoes (Part 1) [Live]", "Echoes (Part 2) [Live]"),
        ("Echoes (Part 1, 2011 Remaster)", "Echoes (Part 2, 2011 Remaster)"),
        ("Echoes (feat. Someone) (Part 1)", "Echoes (feat. Someone) (Part 2)"),
        ("Echoes feat. Someone (Part 1)", "Echoes feat. Someone (Part 2)"),
        # Version words that are part of the title itself.
        ("Live and Let Die", "And Let Die"),
        ("Live Forever", "Forever"),
        ("Acoustic", "Demo"),
        ("Rock (I Live for You)", "Rock"),
        ("Half-Live", "Half"),
        # Other words beside a version word may name a different Song.
        ("Sgt. Pepper - Remastered 2009", "Sgt. Pepper - Reprise / Remastered 2009"),
        ("Bells (Side One, 2009 Remaster)", "Bells (Side Two, 2009 Remaster)"),
        ("Suite (Movement 1 Remix)", "Suite (Movement 2 Remix)"),
        ("Goldberg (Variation 1 Remix)", "Goldberg (Variation 2 Remix)"),
        ("Theme (No. 1 Remix)", "Theme (No. 2 Remix)"),
        ("Tale (Book 1 Remix)", "Tale (Book 2 Remix)"),
        # Only the last piece after a dash can be a version.
        ("Symphony - Live in Berlin - I. Allegro", "Symphony - Live in Berlin - II. Andante"),
        ("Suite - 2011 Remaster - Allegro", "Suite - 2011 Remaster - Andante"),
        # "Ft" and "feat" are also ordinary words.
        ("Six Ft Under", "Six Ft Deep"),
        ("A Feat of Strength", "A Feat of Love"),
        ("Nocturne in E♭ major", "Nocturne in E major"),
        ("Nocturne in C# minor", "Nocturne in C minor"),
        ("Love 2.0", "Love 20"),
        # Punctuation is ignored, but the words around it are not joined.
        ("Now Here", "Nowhere"),
    ],
)
def test_different_titles_are_different_songs(session, first, second):
    assert_different(session, (first, "Artist"), (second, "Artist"))


@pytest.mark.parametrize("word", ["feat.", "Feat.", "ft.", "featuring"])
def test_featured_artists_are_ignored(session, word):
    assert_same(session, ("Smooth", "Santana"), ("Smooth", f"Santana {word} Rob Thomas"))


@pytest.mark.parametrize("word", ["feat.", "ft.", "featuring"])
def test_featured_artists_are_ignored_after_a_number(session, word):
    assert_same(
        session, ("Sugar", "Maroon 5"), ("Sugar", f"Maroon 5 {word} Nicki Minaj")
    )


@pytest.mark.parametrize("word", ["feat.", "ft.", "featuring"])
def test_featured_artists_in_a_title_are_ignored_after_a_number(session, word):
    assert_same(session, ("1999", "Artist"), (f"1999 {word} Someone", "Artist"))


@pytest.mark.parametrize(
    "title",
    [
        "Song (feat. SUGA (of BTS))",
        "Song (feat. SUGA [of BTS])",
        "Song feat. SUGA (of BTS)",
        "Song (feat. Jay - Z)",
        "Song (feat. SUGA (of BTS)) [Live]",
    ],
)
def test_the_whole_featured_credit_is_ignored(session, title):
    assert_same(session, ("Song", "Artist"), (title, "Artist"))


@pytest.mark.parametrize("title", ["Smooth (ft. Rob Thomas)", "Smooth feat. Rob Thomas"])
def test_featured_artists_in_a_title_are_ignored(session, title):
    assert_same(session, ("Smooth", "Santana"), (title, "Santana"))


@pytest.mark.parametrize("joiner", ["&", "and"])
def test_joint_artists_are_not_split(session, joiner):
    assert_different(
        session, ("America", "Simon"), ("America", f"Simon {joiner} Garfunkel")
    )


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Кино", "Мир"),
        ("東京", "大阪"),
        # These differ only by marks, which make them different letters.
        ("かき", "がき"),
        ("мои", "мой"),
        ("की", "कु"),
    ],
)
def test_letters_from_other_scripts_are_kept(session, first, second):
    assert_different(session, (first, "Artist"), (second, "Artist"))


@pytest.mark.parametrize(
    ("first", "second"), [("???", "!!!"), ("(Live)", "(Demo)"), ("+", "="), ("❤️", "☀️")]
)
def test_titles_left_empty_are_compared_as_written(session, first, second):
    assert_different(session, (first, "Artist"), (second, "Artist"))


def test_titles_compared_as_written_ignore_outer_spaces(session):
    assert_same(session, ("???", "Artist"), (" ??? ", "Artist"))


def test_original_title_and_artist_are_stored_unchanged(session):
    title, artist = "Déjà Vu (Live) – 2011 Remaster", "Beyoncé feat. JAY‐Z"

    save_songs(session, (title, artist))
    session.expunge_all()

    song = session.scalars(select(Song)).one()
    assert (song.title, song.artist) == (title, artist)


def test_a_key_set_by_the_caller_is_replaced(session):
    save_songs(session, ("Take Five", "Artist"))
    mbid = "99999999-9999-4999-8999-999999999999"
    session.add(
        Song(
            recording_mbid=mbid,
            title="Take Five (Live)",
            artist="Artist",
            matching_key="something unique",
        )
    )

    with pytest.raises(IntegrityError, match="uq_songs_matching_key"):
        session.commit()


def test_correcting_a_title_updates_what_it_matches(session):
    save_songs(session, ("Tkae Five", "Artist"), ("Blue Rondo", "Artist"))
    typo = session.scalars(select(Song).where(Song.title == "Tkae Five")).one()

    typo.title = "Blue Rondo (Live)"

    with pytest.raises(IntegrityError, match="uq_songs_matching_key"):
        session.commit()


def test_a_bulk_update_cannot_skip_the_matching_key(session):
    save_songs(session, ("Take Five", "Artist"), ("Blue Rondo", "Artist"))

    with pytest.raises(RuntimeError, match="matching key"):
        session.execute(
            update(Song)
            .where(Song.title == "Blue Rondo")
            .values(title="Take Five (Live)")
        )


def test_a_bulk_insert_cannot_set_its_own_matching_key(session):
    with pytest.raises(RuntimeError, match="matching key"):
        session.execute(
            insert(Song).values(
                recording_mbid="99999999-9999-4999-8999-999999999999",
                title="Take Five",
                artist="Artist",
                matching_key="something unique",
            )
        )
