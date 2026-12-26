import pytest

from songaday.sources.cover_art import cover_url

ILL_COMMUNICATION = "39a6464c-3131-41a7-b44e-cb19416678e0"


def test_cover_is_500_pixels_unless_told_otherwise():
    assert cover_url(ILL_COMMUNICATION) == (
        "https://coverartarchive.org/release/"
        "39a6464c-3131-41a7-b44e-cb19416678e0/front-500"
    )


@pytest.mark.parametrize("size", [250, 500, 1200])
def test_cover_comes_in_each_size_the_archive_offers(size):
    assert cover_url(ILL_COMMUNICATION, size=size).endswith(f"/front-{size}")


@pytest.mark.parametrize("size", [0, 499, 1000])
def test_any_other_size_is_refused(size):
    with pytest.raises(ValueError, match="250, 500 or 1200"):
        cover_url(ILL_COMMUNICATION, size=size)


def test_song_without_a_cover_release_has_no_cover():
    assert cover_url(None) is None
