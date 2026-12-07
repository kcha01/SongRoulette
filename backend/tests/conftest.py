import pytest

from app.core import rate_limit
from app.services import spotify_service


@pytest.fixture(autouse=True)
def reset_in_memory_state():
    # Rate limit buckets and the Spotify token cache are module-level state.
    rate_limit.minute_requests.clear()
    rate_limit.hour_requests.clear()
    spotify_service.clear_spotify_token_cache()

    yield

    rate_limit.minute_requests.clear()
    rate_limit.hour_requests.clear()
    spotify_service.clear_spotify_token_cache()
