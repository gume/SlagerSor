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
    year: int | None = None
    released: str | None = None
    country: str | None = None

    def year_date(self) -> str | None:
        """``YYYY``, ``YYYY-MM`` or ``YYYY-MM-DD`` from the Discogs ``released``."""
        value = (self.released or "").strip()
        match = re.match(r"^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?$", value)
        if match:
            parts = [match.group(1)]
            if match.group(2):
                parts.append(match.group(2).zfill(2))
            if match.group(3):
                parts.append(match.group(3).zfill(2))
            return "-".join(parts)
        return str(self.year) if self.year else None

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "artists": list(self.artists),
            "release_id": self.release_id,
            "formats": list(self.formats),
            "title_spellings": list(self.title_spellings),
            "year": self.year,
            "released": self.released,
            "country": self.country,
        }


def _year(value: Any) -> int | None:
    try:
        year = int(str(value).strip()[:4])
    except (TypeError, ValueError):
        return None
    return year if 1850 <= year <= 2100 else None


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

    def lookup(
        self,
        title: str,
        artist: str,
        *,
        limit: int = 5,
        year_hint: int | None = None,
        fetch_details: bool = True,
    ) -> DiscogsLookup | None:
        """Find the best release for a chart row (and, optionally, derive spellings).

        With a ``year_hint`` a release whose year equals the hint wins over an
        otherwise equally good match. ``fetch_details=False`` skips the
        ``/releases/{id}`` call (the search result is enough for a year check).
        """
        try:
            results = self.search_releases(f"{artist} {title}", limit=limit)
        except (ProviderError, NotFoundError):
            return None
        from .normalization import artist_similarity, title_similarity

        best: tuple[float, dict[str, Any]] | None = None
        for result in results:
            result_artists, result_title = _split_credit(str(result.get("title") or ""))
            if not result_title:
                continue
            title_sim = title_similarity(title, result_title)
            artist_sim = artist_similarity(artist, result_artists) if result_artists else 0.5
            if title_sim < 0.8 or artist_sim < 0.5:
                continue
            score = 0.6 * title_sim + 0.4 * artist_sim
            result_year = _year(result.get("year"))
            if year_hint and result_year == int(year_hint):
                score += 0.5
            if best is None or score > best[0]:
                best = (score, result)
        if best is None:
            return None
        best = (best[0], best[1])
        result = best[1]
        lookup = DiscogsLookup(
            title=_clean(str(result.get("title") or "")),
            artists=_split_credit(str(result.get("title") or ""))[0],
            release_id=int(result["id"]) if str(result.get("id") or "").isdigit() else None,
            formats=[
                str(item.get("name") if isinstance(item, dict) else item)
                for item in (result.get("format") or [])
            ],
            year=_year(result.get("year")),
            released=str(result.get("released") or "") or None,
            country=str(result.get("country") or "") or None,
        )
        lookup.title_spellings = [lookup.title, _split_credit(lookup.title)[1]]
        if fetch_details and lookup.release_id is not None:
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


def find(
    title: str,
    artist: str,
    settings: Settings | None = None,
    *,
    year_hint: int | None = None,
    fetch_details: bool = True,
) -> DiscogsLookup | None:
    """Best-effort Discogs lookup; ``None`` when unconfigured or no match."""
    current = settings or get_settings()
    if not current.discogs_pat:
        return None
    try:
        client = DiscogsClient(current)
    except ValueError:
        return None
    try:
        return client.lookup(
            title, artist, year_hint=year_hint, fetch_details=fetch_details
        )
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
