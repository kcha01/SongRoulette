from fastapi.testclient import TestClient

from app.main import app
from app.routers import songs
from app.schemas.recommendation import SongResponse

client = TestClient(app)


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_daily_song_rejects_invalid_anonymous_id():
    response = client.post(
        "/songs/daily",
        json={"mode": "random", "anonymousId": "bad id!"},
    )

    assert response.status_code == 422


def test_daily_song_endpoint_returns_song(monkeypatch):
    def fake_get_daily_song(db, request):
        return SongResponse(
            id="abc",
            title="Song",
            artist="Artist",
            album="Album",
            spotifyUrl="https://open.spotify.com/track/abc",
            tags=["Surprise me"],
            isNew=True,
        )

    monkeypatch.setattr(songs, "get_daily_song", fake_get_daily_song)
    app.dependency_overrides[songs.get_db] = lambda: None

    try:
        response = client.post(
            "/songs/daily",
            json={"mode": "random", "anonymousId": "valid-visitor-1"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["id"] == "abc"
