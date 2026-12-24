"""Decide when two Songs are the same: see "Song" in GLOSSARY.md."""

import re
import unicodedata

APOSTROPHES = "'’‘ʼ`´"
DASHES = "‐‑‒–—―−"
# Accented Latin letters that Unicode does not split into letter and accent.
WHOLE_LETTERS = {"ø": "o", "ł": "l", "đ": "d", "ı": "i", "æ": "ae", "œ": "oe"}

# These run on folded text, so they need only lower case and plain dashes.
FEATURED = re.compile(
    r"""
    (?<![^\s(\[]) (?:feat|ft|featuring) \b \.? \s
    [^()\[\]]*?                       # the credit runs up to...
    (?= \s-\s | [()\[\]] | $ )        # ...a dash, a bracket or the end
    """,
    re.VERBOSE,
)
BRACKETED = re.compile(r"\(([^()\[\]]*)\)|\[([^()\[\]]*)\]")

# These describe a version when the words around them only add detail.
_DETAIL = r"""(?:\d{2,4} | version | edit | mix | take | recording | recorded
    | session | sessions | performance | original | studio | home | single
    | album | live | demo | demos | acoustic)"""
VERSION = re.compile(
    rf"""
    (?:.*\s)? (?:remaster(?:s|ed|ing)? | remix(?:es|ed)?) (?:\s.*)?
    | (?:{_DETAIL}\s)* (?:live | demos? | acoustic | radio\s(?:edit|mix|version))
      (?:\s{_DETAIL})*
    | (?:{_DETAIL}\s)* live\s(?:at|from|in|on)\s.+
    """,
    re.VERBOSE,
)
# "Part 2, Live" names a different Song from "Part 1, Live", so keep it whole.
PART = re.compile(r"\b(?:parts?|pts?|vol|volumes?)\b")


def matching_key(title, artist):
    """Return text that is equal for two Songs exactly when they are the same."""
    # Neither part can contain a line break, so the parts cannot run together.
    return f"{_title(title)}\n{_artist(artist)}"


def _title(title):
    folded = FEATURED.sub(" ", _fold(title))
    return _words(_without_versions(folded)) or _as_written(title)


def _artist(artist):
    return _words(FEATURED.sub(" ", _fold(artist))) or _as_written(artist)


def _as_written(original):
    """Compare a name with no words left, such as "???", by its symbols."""
    return " ".join(original.lower().split())


def _is_version(text):
    words = _words(text)
    return bool(VERSION.fullmatch(words)) and not PART.search(words)


def _without_versions(title):
    title = BRACKETED.sub(
        lambda match: " " if _is_version(match[1] or match[2] or "") else match[0],
        title,
    )
    # Try the shortest ending first, so that "Echoes - Part 2 - Live" loses
    # only its last piece. Start again after each cut, as there may be several.
    dashes = [match.start() for match in re.finditer(r"\s-\s", title)]
    for position in reversed(dashes):
        if _is_version(title[position:]):
            return _without_versions(title[:position])
    return title


def _fold(text):
    """Remove differences in case, accents and styles of punctuation."""
    text = re.sub(f"[{APOSTROPHES}]", "", text)
    text = re.sub(f"[{DASHES}]", "-", text)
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
    # Join initials, so that "R.E.M." matches "REM".
    text = re.sub(r"(?<=\b\w)\.", "", folded)
    # Categories L, M and N are letters, the marks that belong to them, and digits.
    return " ".join(
        "".join(
            character if unicodedata.category(character)[0] in "LMN" else " "
            for character in text
        ).split()
    )
