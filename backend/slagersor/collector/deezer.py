from __future__ import annotations

from typing import Any

from .http import JsonHttpClient, NotFoundError, ProviderError


class DeezerClient(JsonHttpClient):
    provider_name = "deezer"
    cache_ttl_s = 7 * 24 * 3600
    # Preview URLs are short-lived signed CDN links (~1 hour). Track payloads
    # cached with a 7-day TTL would keep handing out expired previews, so
    # track lookups use a much shorter cache lifetime.
    track_cache_ttl_s = 10 * 60

    def _get(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        refresh: bool = False,
        cache_ttl_s: int | None = None,
    ) -> Any:
        data = self.get_json(path, params, use_cache=not refresh, cache_ttl_s=cache_ttl_s)
        if isinstance(data, dict) and data.get("error"):
            error = data["error"]
            code = error.get("code")
            message = error.get("message") or str(error)
            if code == 800:
                raise NotFoundError(message, status=800)
            raise ProviderError(f"Deezer error {code}: {message}")
        return data

    def search_tracks(self, query: str, *, limit: int = 25, index: int = 0) -> list[dict]:
        data = self._get("/search", {"q": query, "limit": limit, "index": index})
        return list(data.get("data") or [])

    def search_playlists(self, query: str, *, limit: int = 5) -> list[dict]:
        data = self._get("/search/playlist", {"q": query, "limit": limit})
        return list(data.get("data") or [])

    def playlist(self, playlist_id: str | int, *, refresh: bool = False) -> dict:
        return dict(self._get(f"/playlist/{playlist_id}", refresh=refresh))

    def playlist_tracks(
        self, playlist_id: str | int, *, limit: int = 25, refresh: bool = False
    ) -> list[dict]:
        tracks: list[dict] = []
        remaining = max(0, limit)
        index = 0
        while remaining > 0:
            page_size = min(100, remaining)
            data = self._get(
                f"/playlist/{playlist_id}/tracks",
                {"limit": page_size, "index": index},
                refresh=refresh,
            )
            page = list(data.get("data") or [])
            tracks.extend(page)
            if len(page) < page_size:
                break
            index += len(page)
            remaining -= len(page)
        return tracks[:limit]

    def search_artists(self, query: str, *, limit: int = 5) -> list[dict]:
        data = self._get("/search/artist", {"q": query, "limit": limit})
        return list(data.get("data") or [])

    def artist_top_tracks(self, artist_id: str | int, *, limit: int = 25) -> list[dict]:
        data = self._get(f"/artist/{artist_id}/top", {"limit": min(100, limit)})
        return list(data.get("data") or [])

    def track(
        self,
        track_id: str | int,
        *,
        refresh: bool = False,
        fresh_preview: bool = False,
    ) -> dict:
        """Fetch a track and return it in SlágerSor's normalized dictionary shape.

        Audiovisual-track/album lookups commonly embed no ``preview`` field even
        though the track has one; when ``fresh_preview`` is set (playback
        refresh, preview checks) a candidate without a preview is re-fetched
        without the cache, using the same cache key/hash as the API route.
        """
        path = f"/track/{track_id}"
        detail = self._get(path, refresh=refresh, cache_ttl_s=self.track_cache_ttl_s)
        if (
            fresh_preview
            and isinstance(detail, dict)
            and not detail.get("preview")
        ):
            try:
                uncached = self._get(path, refresh=True)
            except ProviderError:
                uncached = None
            if isinstance(uncached, dict) and uncached.get("preview"):
                return map_deezer_track(uncached)
        return map_deezer_track(detail)


def _year_from_date(date_str: str | None) -> int | None:
    if not date_str or len(date_str) < 4 or not date_str[:4].isdigit():
        return None
    return int(date_str[:4])


def map_deezer_track(detail: dict) -> dict:
    artist = detail.get("artist") or {}
    album = detail.get("album") or {}
    duration_s = detail.get("duration")
    duration_ms = int(duration_s) * 1000 if isinstance(duration_s, (int, float)) else None
    release_date = detail.get("release_date") or album.get("release_date")
    raw = {
        "id": detail.get("id"),
        "title": detail.get("title"),
        "title_version": detail.get("title_version"),
        "duration": duration_s,
        "rank": detail.get("rank"),
        "release_date": release_date,
        "bpm": detail.get("bpm"),
        "isrc": detail.get("isrc"),
        "preview": detail.get("preview"),
        "artist": {"id": artist.get("id"), "name": artist.get("name")},
        "album": {"id": album.get("id"), "title": album.get("title")},
    }
    return {
        "deezer_id": str(detail.get("id")),
        "title": str(detail.get("title") or "").strip(),
        "artist": str(artist.get("name") or "").strip(),
        "album": album.get("title"),
        "release_date": release_date,
        "hint_year": _year_from_date(release_date),
        "duration_ms": duration_ms,
        "bpm": detail.get("bpm"),
        "preview_url": detail.get("preview") or None,
        "isrc": detail.get("isrc"),
        "raw": raw,
    }
