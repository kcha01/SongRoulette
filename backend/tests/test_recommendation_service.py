from datetime import date, datetime, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.daily_song import DailySong
from app.schemas.recommendation import DailySongRequest, SongResponse
from app.services import recommendation_service as service

ANONYMOUS_ID = "test-visitor-123"


def guided_request(**overrides) -> DailySongRequest:
    data = {
        "mode": "guided",
        "anonymousId": ANONYMOUS_ID,
        "mood": "chill",
        "genre": "indie",
        "era": "any",
    }
    data.update(overrides)
    return DailySongRequest(**data)


def make_track(**overrides) -> dict:
    track = {
        "id": "track-1",
        "title": "Good Song",
        "artist": "Some Artist",
        "album": "Some Album",
        "releaseDate": "2015-05-05",
    }
    track.update(overrides)
    return track


def saved_song() -> DailySong:
    return DailySong(
        anonymous_id=ANONYMOUS_ID,
        spotify_track_id="saved-track",
        title="Saved Song",
        artist="Saved Artist",
        album="Saved Album",
        spotify_url="https://open.spotify.com/track/saved-track",
        cover_url=None,
        mode="guided",
        criteria_json={"mood": "chill", "genre": "indie", "era": "any"},
        date=date(2026, 1, 1),
    )


def generated_song() -> SongResponse:
    return SongResponse(
        id="new-track",
        title="New Song",
        artist="New Artist",
        album="New Album",
        spotifyUrl="https://open.spotify.com/track/new-track",
        tags=["chill", "indie", "any"],
        isNew=True,
    )


def test_guided_queries_combine_mood_and_genre():
    candidates = service.build_query_candidates(guided_request(era="2010s"))

    assert candidates[0] == "chill indie year:2010-2019"
    assert "chill indie" in candidates
    assert len(candidates) <= 10
    assert len(candidates) == len(set(candidates))


def test_random_mode_uses_five_seed_queries():
    candidates = service.build_query_candidates(
        DailySongRequest(mode="random", anonymousId=ANONYMOUS_ID)
    )

    assert len(candidates) == 5
    assert set(candidates) <= set(service.RANDOM_SEARCH_SEEDS)


@pytest.mark.parametrize(
    ("era", "release_date", "expected"),
    [
        ("2010s", "2015-01-01", True),
        ("2010s", "2005-01-01", False),
        ("oldies", "1985", True),
        ("2000s", None, False),
        ("any", None, True),
    ],
)
def test_era_filter(era, release_date, expected):
    track = make_track(releaseDate=release_date)

    assert service.matches_selected_era(track, guided_request(era=era)) is expected


def test_low_quality_tracks_are_filtered_out():
    tracks = [
        make_track(id="good"),
        make_track(id="karaoke", title="Hit Song (Karaoke Version)"),
        make_track(id="sped-up", title="Hit Song - Sped Up"),
    ]

    filtered = service.filter_tracks_for_request(tracks, guided_request())

    assert [track["id"] for track in filtered] == ["good"]


def test_happy_mood_rejects_sad_titles():
    tracks = [make_track(id="ok"), make_track(id="sad", title="Tears In The Rain")]

    filtered = service.filter_tracks_for_request(tracks, guided_request(mood="happy"))

    assert [track["id"] for track in filtered] == ["ok"]


def test_duplicate_tracks_are_removed():
    tracks = [make_track(id="a"), make_track(id="b"), make_track(id="a"), make_track(id=None)]

    assert [track["id"] for track in service.remove_duplicate_tracks(tracks)] == ["a", "b"]


def test_today_uses_app_timezone(monkeypatch):
    # 23:30 UTC on 31 Dec is already 1 Jan in Warsaw.
    utc_moment = datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc)

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return utc_moment.astimezone(tz)

    monkeypatch.setattr(service, "datetime", FrozenDatetime)
    monkeypatch.setattr(service.settings, "APP_TIMEZONE", "Europe/Warsaw")

    assert service.get_today() == date(2027, 1, 1)


def test_existing_song_is_returned_without_calling_spotify(monkeypatch):
    monkeypatch.setattr(service, "get_existing_daily_song", lambda **kwargs: saved_song())
    monkeypatch.setattr(
        service,
        "generate_spotify_song",
        lambda request: pytest.fail("Spotify should not be called"),
    )

    song = service.get_daily_song(MagicMock(), guided_request())

    assert song.id == "saved-track"
    assert song.isNew is False
    assert song.tags == ["chill", "indie", "any"]


def test_parallel_request_returns_the_song_saved_first(monkeypatch):
    # First lookup: nothing saved yet. Second lookup (after the conflict): the
    # song saved by the parallel request.
    lookups = iter([None, saved_song()])
    monkeypatch.setattr(service, "get_existing_daily_song", lambda **kwargs: next(lookups))
    monkeypatch.setattr(service, "generate_spotify_song", lambda request: generated_song())

    def conflicting_save(**kwargs):
        raise IntegrityError("INSERT", {}, Exception("duplicate key"))

    monkeypatch.setattr(service, "save_daily_song", conflicting_save)
    db = MagicMock()

    song = service.get_daily_song(db, guided_request())

    db.rollback.assert_called_once()
    assert song.id == "saved-track"
    assert song.isNew is False


def test_new_song_is_saved_and_returned(monkeypatch):
    saved = []
    monkeypatch.setattr(service, "get_existing_daily_song", lambda **kwargs: None)
    monkeypatch.setattr(service, "generate_spotify_song", lambda request: generated_song())
    monkeypatch.setattr(service, "save_daily_song", lambda **kwargs: saved.append(kwargs))

    song = service.get_daily_song(MagicMock(), guided_request())

    assert song.id == "new-track"
    assert song.isNew is True
    assert len(saved) == 1
