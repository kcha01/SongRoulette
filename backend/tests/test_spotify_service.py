import httpx
import pytest

from app.core.config import settings
from app.services import spotify_service


def token_response(token: str = "token-1", expires_in: int = 3600) -> httpx.Response:
    return httpx.Response(200, json={"access_token": token, "expires_in": expires_in})


def search_response(items: list[dict] | None = None, status_code: int = 200) -> httpx.Response:
    return httpx.Response(status_code, json={"tracks": {"items": items or []}})


@pytest.fixture
def spotify_credentials(monkeypatch):
    monkeypatch.setattr(settings, "SPOTIFY_CLIENT_ID", "client-id")
    monkeypatch.setattr(settings, "SPOTIFY_CLIENT_SECRET", "client-secret")


def test_access_token_is_cached_between_searches(monkeypatch, spotify_credentials):
    token_calls = []
    search_tokens = []

    def fake_post(*args, **kwargs):
        token_calls.append(1)
        return token_response()

    def fake_get(*args, **kwargs):
        search_tokens.append(kwargs["headers"]["Authorization"])
        return search_response()

    monkeypatch.setattr(spotify_service.httpx, "post", fake_post)
    monkeypatch.setattr(spotify_service.httpx, "get", fake_get)

    for _ in range(5):
        spotify_service.search_spotify_tracks("chill")

    assert len(token_calls) == 1
    assert search_tokens == ["Bearer token-1"] * 5


def test_expired_token_is_refreshed(monkeypatch, spotify_credentials):
    tokens = iter(["token-1", "token-2"])

    # expires_in shorter than the safety margin means the token is stale at once.
    monkeypatch.setattr(
        spotify_service.httpx,
        "post",
        lambda *args, **kwargs: token_response(next(tokens), expires_in=10),
    )

    assert spotify_service.get_spotify_access_token() == "token-1"
    assert spotify_service.get_spotify_access_token() == "token-2"


def test_rejected_token_is_replaced_once(monkeypatch, spotify_credentials):
    tokens = iter(["old-token", "new-token"])
    search_statuses = iter([401, 200])
    used_tokens = []

    monkeypatch.setattr(
        spotify_service.httpx,
        "post",
        lambda *args, **kwargs: token_response(next(tokens)),
    )

    def fake_get(*args, **kwargs):
        used_tokens.append(kwargs["headers"]["Authorization"])
        return search_response(status_code=next(search_statuses))

    monkeypatch.setattr(spotify_service.httpx, "get", fake_get)

    assert spotify_service.search_spotify_tracks("rock") == []
    assert used_tokens == ["Bearer old-token", "Bearer new-token"]


def test_missing_credentials_raise_config_error(monkeypatch):
    monkeypatch.setattr(settings, "SPOTIFY_CLIENT_ID", None)
    monkeypatch.setattr(settings, "SPOTIFY_CLIENT_SECRET", None)

    with pytest.raises(Exception) as error:
        spotify_service.get_spotify_access_token()

    assert error.value.status_code == 500
    assert error.value.detail["code"] == "SPOTIFY_CONFIG_MISSING"


def test_spotify_rate_limit_is_reported_as_503(monkeypatch, spotify_credentials):
    monkeypatch.setattr(spotify_service.httpx, "post", lambda *a, **k: token_response())
    monkeypatch.setattr(
        spotify_service.httpx,
        "get",
        lambda *a, **k: httpx.Response(429, headers={"Retry-After": "12"}),
    )

    with pytest.raises(Exception) as error:
        spotify_service.search_spotify_tracks("pop")

    assert error.value.status_code == 503
    assert error.value.detail["retryAfterSeconds"] == 12


def test_map_spotify_track():
    track = spotify_service.map_spotify_track(
        {
            "id": "abc",
            "name": "Song",
            "artists": [{"name": "A"}, {"name": "B"}],
            "album": {
                "name": "Album",
                "images": [{"url": "https://img"}],
                "release_date": "2015-03-01",
            },
            "external_urls": {"spotify": "https://open.spotify.com/track/abc"},
            "explicit": True,
        }
    )

    assert track["artist"] == "A, B"
    assert track["coverUrl"] == "https://img"
    assert track["releaseDate"] == "2015-03-01"
    assert track["explicit"] is True
