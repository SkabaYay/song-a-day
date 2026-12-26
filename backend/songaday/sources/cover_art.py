"""Addresses of album covers on the Cover Art Archive."""


def cover_url(cover_release_mbid, size=500):
    """Return the front cover's address, or None if the release is unknown.

    Nothing checks that the cover exists, so the address may lead to a 404.
    """
    if size not in (250, 500, 1200):
        raise ValueError(f"Cover size must be 250, 500 or 1200, not {size!r}.")
    if cover_release_mbid is None:
        return None
    return f"https://coverartarchive.org/release/{cover_release_mbid}/front-{size}"
