"""Decide when two Songs are the same: see "Song" in GLOSSARY.md."""

import re
import unicodedata

APOSTROPHES = "'’‘ʼ`´"
DASHES = "‐‑‒–—―−"
# Accented Latin letters that Unicode does not split into letter and accent.
WHOLE_LETTERS = {"ø": "o", "ł": "l", "đ": "d", "ı": "i", "æ": "ae", "œ": "oe"}

# These two run on folded text, so they need only lower case and plain dashes.
FEATURED = re.compile(
    r"""
    # A credit in brackets, which may hold more: "(feat. Someone (of Somewhere))"
    [(\[] (?:feat|ft|featuring) \b
        (?: [^()\[\]] | [(\[] [^()\[\]]* [)\]] )*
    (?: [)\]] | $ )
    |
    # A credit without brackets, up to a dash, another bracket or the end. It
    # needs the dot, because "ft" and "feat" are also ordinary words.
    (?<!\S) (?:feat\. | ft\. | featuring\s)
        (?: [^()\[\]] | [(\[] of\s [^()\[\]]* [)\]] )*?
    (?= \s-\s | [()\[\]] (?!of\s) | $ )
    """,
    re.VERBOSE,
)
BRACKETED = re.compile(r"\(([^()\[\]]*)\)|\[([^()\[\]]*)\]")

# The rest run on text already reduced to words, so it has no punctuation.
_VERSION_WORD = r"""(?:live | demos? | acoustic | radio\s(?:edit|mix|version)
    | re\s?master(?:s|ed|ing)? | re\s?mix(?:es|ed)?)"""
# Words that only add detail to a version word. Any other word beside one, such
# as "reprise", may name a different Song.
_DETAIL = rf"""(?:{_VERSION_WORD} | \d{{2,4}} | \d+(?:st|nd|rd|th)\sanniversary
    | version | edit | mix | take | recording | recorded | sessions? | performance
    | original | early | extended | digital | digitally | studio | home | single
    | album)"""
VERSION = re.compile(
    rf"""
    (?:{_DETAIL}\s)* {_VERSION_WORD} (?:\s{_DETAIL})*
    | (?:{_DETAIL}\s)* live\s(?:at|from|in|on)\s.+
    | .+\sre\s?mix (?:\s{_DETAIL})*      # named after whoever made it
    """,
    re.VERBOSE,
)
# "Part 2, Live" names a different Song from "Part 1, Live", so keep it whole.
SECTION = re.compile(
    r"\b(?:parts?|pts?|vol|volumes?|sides?|movements?|acts?|chapters?|books?"
    r"|variations?|nos?\s\d+|reprise)\b"
)


def matching_key(title, artist):
    """Return text that is equal for two Songs exactly when they are the same."""
    # Neither part can contain a line break, so the parts cannot run together.
    return f"{_title_key(title)}\n{_artist_key(artist)}"


def _title_key(title):
    folded = FEATURED.sub(" ", _fold(title))
    return _words(_without_versions(folded)) or _as_written(title)


def _artist_key(artist):
    return _words(FEATURED.sub(" ", _fold(artist))) or _as_written(artist)


def _as_written(original):
    """Return the key for a name the rules leave empty, like "???" or "(Live)"."""
    return " ".join(original.lower().split())


def _is_version(text):
    words = _words(text)
    return bool(VERSION.fullmatch(words)) and not SECTION.search(words)


def _without_versions(title):
    title = BRACKETED.sub(
        lambda match: " " if _is_version(match[1] or match[2] or "") else match[0],
        title,
    )
    # Check only the last piece after a dash, repeatedly, as there may be several
    # versions. An earlier one may be followed by the name of a movement.
    pieces = re.split(r"\s-\s", title)
    while len(pieces) > 1 and _is_version(pieces[-1]):
        pieces.pop()
    return " - ".join(pieces)


def _fold(text):
    """Remove differences in case, accents and styles of punctuation."""
    text = re.sub(f"[{APOSTROPHES}]", "", text)
    text = re.sub(f"[{DASHES}]", "-", text)
    # Emoji carry invisible characters that choose how they are drawn.
    text = re.sub("[\ufe00-\ufe0f]", "", text)
    # A sharp or flat makes a different key, unlike other symbols.
    text = re.sub("♯|(?<=\\b[A-Ga-g])#", " sharp ", text).replace("♭", " flat ")
    text = unicodedata.normalize("NFKD", text).casefold()

    folded = []
    letter = ""
    for character in unicodedata.normalize("NFKD", text):
        if not unicodedata.combining(character):
            letter = character
        # In other scripts these marks can make a different letter, as in か and が.
        elif unicodedata.name(letter, "").startswith(("LATIN", "GREEK")):
            continue
        folded.append(WHOLE_LETTERS.get(character, character))
    return unicodedata.normalize("NFC", "".join(folded))


def _words(folded):
    """Return only the words, separated by single spaces."""
    # Join initials, so that "R.E.M." matches "REM" and "J. S." matches "J.S."
    letter = r"[^\W\d_]"
    text = re.sub(
        rf"(?<=\b{letter})\.(?:\s*(?={letter}\.)|(?={letter}\b))", "", folded
    )
    # Categories L, M and N are letters, the marks that belong to them, and digits.
    return " ".join(
        "".join(
            character if unicodedata.category(character)[0] in "LMN" else " "
            for character in text
        ).split()
    )
