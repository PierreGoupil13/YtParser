"""Validation rules for guided plan preparation requests."""

from urllib.parse import parse_qs, urlparse

ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
}


class PlanUrlError(ValueError):
    """A URL is not an allowed YouTube video address."""


def validate_youtube_url(url: str) -> str:
    """Validate scheme, host, credentials, port and YouTube video identifier."""
    if not isinstance(url, str) or not url.strip():
        raise PlanUrlError("L'URL YouTube est obligatoire.")
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https":
        raise PlanUrlError("Seules les URL YouTube HTTPS sont acceptées.")
    if parsed.username or parsed.password:
        raise PlanUrlError("Les identifiants ne sont pas autorisés dans l'URL.")
    if parsed.port is not None:
        raise PlanUrlError("Un port explicite n'est pas autorisé dans l'URL.")
    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in ALLOWED_YOUTUBE_HOSTS:
        raise PlanUrlError("L'adresse doit appartenir à YouTube.")

    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/", 1)[0]
    elif parsed.path in {"/watch", "/watch/"}:
        video_id = parse_qs(parsed.query).get("v", [""])[0]
    else:
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live"}:
            video_id = parts[1]
        else:
            video_id = ""
    if not video_id or len(video_id) > 64:
        raise PlanUrlError("L'identifiant de vidéo YouTube est invalide.")
    return url.strip()


def validate_no_redirected_url(url: str, resolver) -> str:
    """Validate an initial URL and an optional resolver result as a YouTube address."""
    validated = validate_youtube_url(url)
    if resolver is None:
        return validated
    redirected = resolver(validated)
    if redirected is None:
        return validated
    redirected = validate_youtube_url(redirected)
    return redirected
