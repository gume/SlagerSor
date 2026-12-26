from __future__ import annotations

import httpx
import pytest
import respx

from slagersor.collector.http import (
    JsonHttpClient,
    NotFoundError,
    ProviderError,
)


@pytest.fixture()
def no_sleep(monkeypatch):
    import slagersor.collector.http as http_module

    monkeypatch.setattr(http_module.time, "sleep", lambda _s: None)


def _client(tmp_path, *, retries=2):
    return JsonHttpClient(
        base_url="https://api.example.test",
        user_agent="SlagerSor/test",
        min_interval_s=0,
        max_retries=retries,
        cache_dir=tmp_path / "cache",
    )


def test_retries_transient_503_and_caches_success(tmp_path, no_sleep):
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get("https://api.example.test/search").mock(
            side_effect=[
                httpx.Response(503, text="busy"),
                httpx.Response(503, text="busy"),
                httpx.Response(200, json={"data": [{"id": 1}]}),
            ]
        )
        client = _client(tmp_path)
        try:
            result = client.get_json("/search", {"q": "x"})
            assert result == {"data": [{"id": 1}]}
            assert route.call_count == 3

            # Cached response is served without another HTTP call.
            again = client.get_json("/search", {"q": "x"})
            assert again == {"data": [{"id": 1}]}
            assert route.call_count == 3

            # Explicit bypass (use_cache=False) hits the network again.
            mock.get("https://api.example.test/search").mock(
                return_value=httpx.Response(200, json={"data": [{"id": 2}]})
            )
            fresh = client.get_json("/search", {"q": "x"}, use_cache=False)
            assert fresh == {"data": [{"id": 2}]}
        finally:
            client.close()


def test_failed_requests_are_not_cached(tmp_path, no_sleep):
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get("https://api.example.test/search").mock(
            return_value=httpx.Response(503, text="busy")
        )
        client = _client(tmp_path, retries=1)
        try:
            with pytest.raises(ProviderError):
                client.get_json("/search", {"q": "x"})
            assert route.call_count == 2  # initial try + 1 retry
            files = list((tmp_path / "cache").glob("*.json")) if (tmp_path / "cache").exists() else []
            assert files == []
        finally:
            client.close()


def test_404_raises_not_found_without_retry(tmp_path, no_sleep):
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get("https://api.example.test/track/1").mock(
            return_value=httpx.Response(404, text="missing")
        )
        client = _client(tmp_path, retries=3)
        try:
            with pytest.raises(NotFoundError):
                client.get_json("/track/1")
            assert route.call_count == 1
        finally:
            client.close()


def test_backoff_caps_at_eight_seconds(monkeypatch):
    import slagersor.collector.http as http_module

    client = JsonHttpClient(base_url="https://api.example.test", user_agent="t")
    sleeps: list[float] = []
    monkeypatch.setattr(http_module.time, "sleep", sleeps.append)
    try:
        client._sleep_backoff(0)
        client._sleep_backoff(3)
        client._sleep_backoff(10)
        assert sleeps == [1.2, 8.0, 8.0]
        sleeps.clear()
        client._sleep_backoff(0, override_s=0.5)
        assert sleeps == [0.5]
    finally:
        client.close()


def test_cached_bytes_client_checks_audio(no_sleep):
    from slagersor.collector.http import CachedBytesClient

    with respx.mock(assert_all_called=False) as mock:
        mock.get("https://cdn.example.test/clip.mp3").mock(
            return_value=httpx.Response(
                200,
                headers={"content-type": "audio/mpeg"},
                content=b"ID3" + b"\x00" * 100,
            )
        )
        mock.get("https://cdn.example.test/notaudio").mock(
            return_value=httpx.Response(200, headers={"content-type": "text/html"}, content=b"<html>")
        )
        mock.get("https://cdn.example.test/missing").mock(return_value=httpx.Response(404))
        client = CachedBytesClient(user_agent="t")
        try:
            assert client.check_audio("https://cdn.example.test/clip.mp3") == (True, "audio/mpeg")
            ok, detail = client.check_audio("https://cdn.example.test/notaudio")
            assert ok is False and "unexpected content type" in detail
            ok, detail = client.check_audio("https://cdn.example.test/missing")
            assert ok is False and "404" in detail
        finally:
            client.close()
