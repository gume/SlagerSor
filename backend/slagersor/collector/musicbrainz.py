from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .http import JsonHttpClient, ProviderError

SKIPPED_STATUSES = {"bootleg", "promotion"}
SKIPPED_SECONDARY_TYPES = {
    "live",
    "remix",
    "dj-mix",
    "mixtape/street",
    "demo",
    "audiobook",
    "audio drama",
    "interview",
    "spokenword",
    "podcast",
}


def _escape_lucene(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def date_precision(date_str: str) -> tuple[int, str] | None:
    # MusicBrainz occasionally contains partial/placeholder dates such as
    # "1994-10-??"; only accept well-formed ISO prefixes, not a valid-looking
    # prefix followed by garbage.
    match = re.match(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$", date_str or "")
    if not match:
        return None
    year = int(match.group(1))
    if match.group(3):
        return year, "day"
    if match.group(2):
        return year, "month"
    return year, "year"


@dataclass
class EarliestRelease:
    year: int
    date: str
    precision: str
    release_id: str | None = None
    release_title: str | None = None
    release_group_id: str | None = None
    release_group_title: str | None = None
    primary_type: str | None = None
    secondary_types: list[str] = field(default_factory=list)
    date_source: str = "release-group first-release-date"
    compilation_only: bool = False


def _date_sort_key(release: EarliestRelease) -> tuple:
    parts: list[int] = []
    for raw in (release.date.split("-") + ["99", "99"])[:3]:
        try:
            parts.append(int(raw))
        except (TypeError, ValueError):
            parts.append(99)
    precision_rank = {"day": 0, "month": 1, "year": 2}.get(release.precision, 3)
    return (parts[0], precision_rank, parts[1], parts[2])


def extract_earliest_release(recording: dict) -> EarliestRelease | None:
    """Apply the gameplay-year rule to a MusicBrainz recording lookup payload."""
    candidates: list[tuple[EarliestRelease, bool]] = []

    for release in recording.get("releases") or []:
        status = str(release.get("status") or "").strip().lower()
        if status in SKIPPED_STATUSES:
            continue
        group = release.get("release-group") or {}
        secondary = [str(item) for item in (group.get("secondary-types") or [])]
        secondary_lower = {item.strip().lower() for item in secondary}
        if secondary_lower & SKIPPED_SECONDARY_TYPES:
            continue

        group_date = group.get("first-release-date")
        release_date = release.get("date")
        date_value = group_date or release_date
        parsed = date_precision(str(date_value or ""))
        if not parsed:
            continue
        year, precision = parsed

        candidate = EarliestRelease(
            year=year,
            date=str(date_value),
            precision=precision,
            release_id=release.get("id"),
            release_title=release.get("title"),
            release_group_id=group.get("id"),
            release_group_title=group.get("title"),
            primary_type=group.get("primary-type"),
            secondary_types=secondary,
            date_source=(
                "release-group first-release-date"
                if group_date
                else "release date"
            ),
        )
        is_compilation = "compilation" in secondary_lower
        candidates.append((candidate, is_compilation))

    if not candidates:
        entity_date = recording.get("first-release-date")
        parsed = date_precision(str(entity_date or ""))
        if parsed:
            year, precision = parsed
            return EarliestRelease(
                year=year,
                date=str(entity_date),
                precision=precision,
                date_source="recording first-release-date",
            )
        # No usable release date (live tracks, promos or a sparse catalogue
        # entry): the recording year is still a real year claim.
        parsed = date_precision(str(recording.get("first-release-date") or ""))
        if parsed:
            year, precision = parsed
            return EarliestRelease(
                year=year,
                date=str(recording.get("first-release-date")),
                precision=precision,
                date_source="recording year (no release date)",
            )
        return None

    # Earliest year wins; within a year prefer the most precise/earliest date.
    # Prefer non-compilation on the same year.
    candidates.sort(key=lambda item: (_date_sort_key(item[0]), item[1], item[0].release_id or ""))
    selected, selected_is_compilation = candidates[0]
    if selected_is_compilation:
        non_compilations = [item[0] for item in candidates if not item[1]]
        if non_compilations:
            selected = non_compilations[0]
            selected_is_compilation = False
        else:
            selected.compilation_only = True
    return selected


class MusicBrainzClient(JsonHttpClient):
    provider_name = "musicbrainz"
    cache_ttl_s = 30 * 24 * 3600

    def search_recordings(
        self,
        title: str,
        artist: str,
        *,
        limit: int = 15,
        refresh: bool = False,
        plain: bool = False,
    ) -> list[dict]:
        """Search recordings by quoted title+artist (``plain=True``: free text).

        The free-text variant tolerates accent/spelling differences (e.g.
        ``Szecsi Pal`` for ``Szécsi Pál``) that the quoted Lucene fields miss.
        """
        if plain:
            query = f"{title} {artist}".strip()
        else:
            query = f'recording:"{_escape_lucene(title)}" AND artist:"{_escape_lucene(artist)}"'
        data = self.get_json(
            "/recording",
            {"query": query, "fmt": "json", "limit": limit},
            use_cache=not refresh,
        )
        if not isinstance(data, dict):
            raise ProviderError("unexpected MusicBrainz search response")
        return list(data.get("recordings") or [])

    def search_by_isrc(
        self, isrc: str, *, limit: int = 5, refresh: bool = False
    ) -> list[dict]:
        cleaned = re.sub(r"[^A-Za-z0-9]", "", isrc).upper()
        if not cleaned:
            return []
        data = self.get_json(
            "/recording",
            {"query": f'isrc:"{cleaned}"', "fmt": "json", "limit": limit},
            use_cache=not refresh,
        )
        if not isinstance(data, dict):
            raise ProviderError("unexpected MusicBrainz ISRC response")
        return list(data.get("recordings") or [])

    def lookup_recording(self, mbid: str, *, refresh: bool = False) -> dict:
        data = self.get_json(
            f"/recording/{mbid}",
            {"inc": "releases release-groups artist-credits", "fmt": "json"},
            use_cache=not refresh,
        )
        if not isinstance(data, dict) or not data.get("id"):
            raise ProviderError(f"unexpected MusicBrainz lookup response for {mbid}")
        return dict(data)
