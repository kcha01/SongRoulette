import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core.config import settings
from app.core.rate_limit import enforce_daily_song_rate_limit, get_client_ip


def make_request(headers: dict[str, str] | None = None, client_host: str = "10.0.0.1") -> Request:
    raw_headers = [
        (name.lower().encode(), value.encode())
        for name, value in (headers or {}).items()
    ]

    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/songs/daily",
            "headers": raw_headers,
            "client": (client_host, 12345),
        }
    )


def test_cloudflare_header_wins_over_spoofed_forwarded_for():
    request = make_request(
        {
            "X-Forwarded-For": "1.2.3.4, 203.0.113.7",
            "CF-Connecting-IP": "203.0.113.7",
        }
    )

    assert get_client_ip(request) == "203.0.113.7"


def test_forwarded_for_is_used_without_proxy_headers():
    request = make_request({"X-Forwarded-For": "198.51.100.2, 10.0.0.5"})

    assert get_client_ip(request) == "198.51.100.2"


def test_socket_address_is_last_fallback():
    assert get_client_ip(make_request(client_host="192.0.2.10")) == "192.0.2.10"


def test_requests_over_minute_limit_are_rejected(monkeypatch):
    monkeypatch.setattr(settings, "SONGS_DAILY_RATE_LIMIT_PER_MINUTE", 2)
    request = make_request({"CF-Connecting-IP": "203.0.113.50"})

    enforce_daily_song_rate_limit(request)
    enforce_daily_song_rate_limit(request)

    with pytest.raises(HTTPException) as error:
        enforce_daily_song_rate_limit(request)

    assert error.value.status_code == 429
    assert error.value.detail["code"] == "RATE_LIMIT_EXCEEDED"


def test_limits_are_counted_per_client(monkeypatch):
    monkeypatch.setattr(settings, "SONGS_DAILY_RATE_LIMIT_PER_MINUTE", 1)

    enforce_daily_song_rate_limit(make_request({"CF-Connecting-IP": "203.0.113.1"}))
    enforce_daily_song_rate_limit(make_request({"CF-Connecting-IP": "203.0.113.2"}))
