"""Keyless-ish Discogs lookup used only as a last-resort artist/title matcher.

The collection pipeline stays MusicBrainz-first (see
``docs/03-song-collection.md``); Discogs is used purely to work out what a
chart row *means* (spelling, main artist, eventual singles) when Deezer's own
search cannot find the song. It never provides the gameplay year and it is
skipped entirely when no personal access token is configured. Free accounts
allow ~60 requests/minute, so results are cached on disk and a conservative
rate limit (1.1 s) is used.

API used (token auth, ``User-Agent`` required):
``GET /database/search?type=release&q=...&per_page=...`` ->
``results[].id/title/format``, ``GET /releases/{id}`` -> ``artists[]``,
``tracklist[]`` (for releases such as ``The Model / Computer Love``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..config import Settings, get_settings
from .http import JsonHttpClient, NotFoundError, ProviderError

DISCOGS_BASE_URL = "https://api.discogs.com"


@dataclass
class DiscogsLookup:
    title: str
    artists: list[str] = field(default_factory=list)
    release_id: int | None = None
    formats: list[str] = field(default_factory=list)
    title_spellings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "artists": list(self.artists),
            "release_id": self.release_id,
            "formats": list(self.formats),
            "title_spellings": list(self.title_spellings),
        }


def _clean(value: str | None) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    # Discogs titles sometimes carry a disambiguation suffix "(2)".
    return re.sub(r"\s*\(\d+\)$", "", text).strip()


def _split_credit(title: str) -> tuple[list[str], str]:
    """Split a Discogs result title ``Artist - Title`` into artist parts/title."""
    text = _clean(title)
    if " - " in text:
        left, right = text.split(" - ", 1)
        artists = [part.strip() for part in re.split(r"\s*,\s*|\s+&\s+|\s+and\s+", left) if part.strip()]
        return artists, right.strip()
    return [], text


class DiscogsClient(JsonHttpClient):
    provider_name = "discogs"

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        token = self.settings.discogs_pat
        if not token:
            raise ValueError("No Discogs personal access token configured")
        super().__init__(
            base_url=DISCOGS_BASE_URL,
            user_agent=self.settings.user_agent,
            min_interval_s=self.settings.discogs_min_interval_s,
            timeout_s=self.settings.request_timeout_s,
            max_retries=max(1, min(3, self.settings.http_max_retries)),
            cache_dir=self.settings.data_dir / "cache" / "discogs",
            headers={
                "Authorization": f"Discogs token={token}",
                "Accept": "application/json",
            },
        )

    def search_releases(self, query: str, *, limit: int = 5) -> list[dict[str, Any]]:
        data = self.get_json(
            "/database/search",
            {"q": query, "type": "release", "per_page": min(10, max(1, limit))},
        )
        return list(data.get("results") or [])

    def release(self, release_id: int | str) -> dict[str, Any]:
        return dict(self.get_json(f"/releases/{release_id}"))

    def lookup(self, title: str, artist: str, *, limit: int = 5) -> DiscogsLookup | None:
        """Find the best release for a chart row and derive alternative spellings."""
        try:
            results = self.search_releases(f"{artist} {title}", limit=limit)
        except (ProviderError, NotFoundError):
            return None
        best: dict[str, Any] | None = None
        for result in results:
            result_artists, result_title = _split_credit(str(result.get("title") or ""))
            if not result_title:
                continue
            from .normalization import artist_similarity, title_similarity

            title_sim = title_similarity(title, result_title)
            artist_sim = artist_similarity(artist, result_artists) if result_artists else 0.5
            if title_sim >= 0.8 and artist_sim >= 0.5:
                best = result
                break
        if best is None:
            return None
        lookup = DiscogsLookup(
            title=_clean(str(best.get("title") or "")),
            artists=_split_credit(str(best.get("title") or ""))[0],
            release_id=int(best["id"]) if str(best.get("id") or "").isdigit() else None,
            formats=[
                str(item.get("name") if isinstance(item, dict) else item)
                for item in (best.get("format") or [])
            ],
        )
        lookup.title_spellings = [lookup.title, _split_credit(lookup.title)[1]]
        if lookup.release_id is not None:
            try:
                detail = self.release(lookup.release_id)
            except (ProviderError, NotFoundError):
                detail = None
            if detail:
                artists = [
                    _clean(item.get("name"))
                    for item in detail.get("artists") or []
                    if isinstance(item, dict) and item.get("name")
                ]
                tracks = [
                    _clean(item.get("title"))
                    for item in detail.get("tracklist") or []
                    if isinstance(item, dict) and item.get("type_") == "track" and item.get("title")
                ]
                if artists:
                    lookup.artists = artists
                lookup.title_spellings.extend(track for track in tracks if track)
        lookup.title_spellings = list(dict.fromkeys(spelling for spelling in lookup.title_spellings if spelling))
        return lookup


def has_token(settings: Settings | None = None) -> bool:
    current = settings or get_settings()
    return bool(current.discogs_pat)


def find(title: str, artist: str, settings: Settings | None = None) -> DiscogsLookup | None:
    """Best-effort Discogs lookup; ``None`` when unconfigured or no match."""
    current = settings or get_settings()
    if not current.discogs_pat:
        return None
    try:
        client = DiscogsClient(current)
    except ValueError:
        return None
    try:
        return client.lookup(title, artist)
    finally:
        client.close()


def _usable_title(candidate: str, original: str) -> bool:
    from .normalization import title_similarity

    if not candidate or len(candidate) > 120:
        return False
    return title_similarity(original, candidate) >= 0.6


def alternative_queries(title: str, artist: str, lookup: DiscogsLookup | None) -> list[str]:
    """Extra search strings suggested by a Discogs lookup.

    The title spellings that Discogs returned (``Artist - Title`` split, and a
    B-side/medley track such as ``Computer Love``) are combined with the main
    artist(s) from the release. Candidates that clearly are not the song are
    dropped, and ``Artist - Title`` style strings are cleaned to plain text.
    """
    if lookup is None:
        return []
    from .normalization import clean_for_search, strip_leading_article

    queries: list[str] = []
    persons = [strip_leading_article(clean_for_search(name)) for name in lookup.artists]
    persons = [name for name in persons if name]
    for spelling in lookup.title_spellings:
        variants = {
            _split_credit(spelling)[1],
            clean_for_search(spelling),
            clean_for_search(_split_credit(spelling)[1]),
        }
        for variant in variants:
            value = strip_leading_article(clean_for_search(variant))
            if not _usable_title(value, title):
                continue
            for person in (persons or [""]):
                query = f"{person} {value}".strip()
                if query.casefold() not in {existing.casefold() for existing in queries}:
                    queries.append(query)
    return queries
