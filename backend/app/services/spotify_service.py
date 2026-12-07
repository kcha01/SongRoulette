import threading
import time

import httpx
from fastapi import HTTPException

from app.core.config import settings


SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_SEARCH_URL = "https://api.spotify.com/v1/search"

# Refresh the token a bit before Spotify says it expires.
TOKEN_EXPIRY_MARGIN_SECONDS = 60

# Client Credentials tokens are valid for about an hour, so one token is shared
# by all requests instead of asking Spotify for a new one before every search.
_token_lock = threading.Lock()
_cached_token: str | None = None
_cached_token_expires_at: float = 0.0


def get_spotify_access_token() -> str:
    global _cached_token, _cached_token_expires_at

    with _token_lock:
        if _cached_token and time.monotonic() < _cached_token_expires_at:
            return _cached_token

        token, expires_in = request_spotify_access_token()

        _cached_token = token
        _cached_token_expires_at = (
            time.monotonic() + max(expires_in - TOKEN_EXPIRY_MARGIN_SECONDS, 0)
        )

        return token


def clear_spotify_token_cache() -> None:
    global _cached_token, _cached_token_expires_at

    with _token_lock:
        _cached_token = None
        _cached_token_expires_at = 0.0


def request_spotify_access_token() -> tuple[str, int]:
    # Client Credentials Flow: used for backend-to-Spotify communication.
    if not settings.SPOTIFY_CLIENT_ID or not settings.SPOTIFY_CLIENT_SECRET:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "SPOTIFY_CONFIG_MISSING",
                "message": "Spotify credentials are not configured.",
            },
        )

    response = httpx.post(
        SPOTIFY_TOKEN_URL,
        data={"grant_type": "client_credentials"},
        auth=(settings.SPOTIFY_CLIENT_ID, settings.SPOTIFY_CLIENT_SECRET),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=10,
    )

    if response.status_code == 429:
        raise spotify_rate_limit_exception(response)

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail={
                "code": "SPOTIFY_TOKEN_FAILED",
                "message": "Failed to get Spotify access token.",
                "spotify_status_code": response.status_code,
            },
        )

    data = response.json()

    return data["access_token"], int(data.get("expires_in", 3600))


def test_spotify_connection() -> dict:
    # We only check whether token generation works.
    # The access token is intentionally not returned to the frontend.
    get_spotify_access_token()

    return {
        "spotify": "ok",
        "message": "Spotify access token generated successfully.",
    }


def search_spotify_tracks(
    query: str,
    limit: int = 10,
    offset: int = 0,
) -> list[dict]:
    # Search Spotify catalog for tracks matching a query.
    response = send_spotify_search_request(query, limit, offset)

    if response.status_code == 401:
        # The cached token was rejected (e.g. revoked early), so get a fresh one once.
        clear_spotify_token_cache()
        response = send_spotify_search_request(query, limit, offset)

    if response.status_code == 429:
        raise spotify_rate_limit_exception(response)

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail={
                "code": "SPOTIFY_SEARCH_FAILED",
                "message": "Failed to search Spotify tracks.",
                "spotify_status_code": response.status_code,
                "query": query,
            },
        )

    data = response.json()
    items = data.get("tracks", {}).get("items", [])

    return [map_spotify_track(item) for item in items]


def send_spotify_search_request(
    query: str,
    limit: int,
    offset: int,
) -> httpx.Response:
    access_token = get_spotify_access_token()

    return httpx.get(
        SPOTIFY_SEARCH_URL,
        params={
            "q": query,
            "type": "track",
            "market": "PL",
            "limit": limit,
            "offset": offset,
        },
        headers={
            "Authorization": f"Bearer {access_token}",
        },
        timeout=10,
    )


def spotify_rate_limit_exception(response: httpx.Response) -> HTTPException:
    retry_after = response.headers.get("Retry-After")

    try:
        retry_after_seconds = int(retry_after) if retry_after else 60
    except ValueError:
        retry_after_seconds = 60

    return HTTPException(
        status_code=503,
        detail={
            "code": "SPOTIFY_RATE_LIMITED",
            "message": "Spotify is temporarily rate limited. Please try again later.",
            "retryAfterSeconds": retry_after_seconds,
        },
    )


def map_spotify_track(track: dict) -> dict:
    # Convert raw Spotify track data into a simplified shape used by our app.
    album = track.get("album", {})
    images = album.get("images", [])
    artists = track.get("artists", [])

    return {
        "id": track.get("id"),
        "title": track.get("name"),
        "artist": ", ".join(artist.get("name", "") for artist in artists),
        "album": album.get("name"),
        "spotifyUrl": track.get("external_urls", {}).get("spotify"),
        "coverUrl": images[0].get("url") if images else None,
        "explicit": track.get("explicit", False),
        "popularity": track.get("popularity", 0),
        "releaseDate": album.get("release_date"),
    }