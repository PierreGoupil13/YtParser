import pytest

from ytparser.core.plan_request import PlanUrlError, validate_no_redirected_url


@pytest.mark.parametrize(
    "url",
    [
        "http://www.youtube.com/watch?v=abc",
        "https://evil.example/watch?v=abc",
        "https://www.youtube.com:8443/watch?v=abc",
        "https://user:password@www.youtube.com/watch?v=abc",
        "https://www.youtube.com/watch",
    ],
)
def test_invalid_youtube_urls_are_rejected(url: str) -> None:
    with pytest.raises(PlanUrlError):
        validate_no_redirected_url(url, None)


def test_allowed_youtube_url_and_redirect_are_validated() -> None:
    url = "https://www.youtube.com/watch?v=abc123"
    assert validate_no_redirected_url(url, lambda _url: "https://youtu.be/abc123") == (
        "https://youtu.be/abc123"
    )


def test_unauthorized_redirect_is_rejected() -> None:
    with pytest.raises(PlanUrlError):
        validate_no_redirected_url(
            "https://youtu.be/abc123",
            lambda _url: "https://evil.example/download",
        )
