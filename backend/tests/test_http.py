from __future__ import annotations

import os as os_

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


def test_deezer_track_cache_is_short_lived(tmp_path, no_sleep):
    import time as time_module

    from slagersor.collector.deezer import DeezerClient

    payload = {
        "id": 1,
        "title": "Song",
        "duration": 200,
        "preview": "https://preview.example/1.mp3?exp=old",
        "artist": {"name": "Artist"},
        "album": {"title": "Album"},
    }
    client = DeezerClient(
        base_url="https://api.example.test",
        user_agent="SlagerSor/test",
        min_interval_s=0,
        max_retries=0,
        cache_dir=tmp_path / "cache",
    )
    try:
        with respx.mock(assert_all_called=False) as mock:
            route = mock.get("https://api.example.test/track/1").mock(
                return_value=httpx.Response(200, json=payload)
            )
            assert client.track("1")["preview_url"] == payload["preview"]
            # Immediately reusable from cache.
            client.track("1")
            assert route.call_count == 1

            # Simulate an entry cached long ago: the preview inside it is expired.
            cache_files = list((tmp_path / "cache").glob("*.json"))
            assert cache_files
            old = time_module.time() - 3600
            for path in cache_files:
                os_.utime(path, (old, old))
            payload["preview"] = "https://preview.example/1.mp3?exp=fresh"
            route.mock(return_value=httpx.Response(200, json=payload))
            assert client.track("1")["preview_url"] == payload["preview"]
            assert route.call_count == 2

            # fresh_preview bypasses a cached payload that lacks a preview
            # (Deezer omits preview for some track payloads).
            with_preview = dict(payload, id=2, preview="https://preview.example/2.mp3")
            route2 = mock.get("https://api.example.test/track/2").mock(
                return_value=httpx.Response(200, json=dict(payload, id=2, preview=""))
            )
            stale = client.track("2")
            assert stale["preview_url"] is None
            assert route2.call_count == 1
            route2.mock(return_value=httpx.Response(200, json=with_preview))
            assert client.track("2", fresh_preview=True)["preview_url"] == "https://preview.example/2.mp3"
            # The fresh payload replaced the preview-less cache entry;
            # without fresh_preview it is served from cache as-is.
            assert client.track("2")["preview_url"] == "https://preview.example/2.mp3"
            assert route2.call_count == 2
    finally:
        client.close()
