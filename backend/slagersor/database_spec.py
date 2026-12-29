"""Per-database chart metadata and song-database format documentation.

``database_meta`` (id = 1) names the single chart a catalog database is built
on (or none). The specification is served by the admin page so scraper scripts
running outside the admin page know exactly which tables/columns to write.
"""

from __future__ import annotations

from typing import Any

CHART_RANK_TYPES = ("ranked", "duration_order", "unranked")

NORMALIZATION_NOTES = [
    "Titles/artists are stored exactly as written on the chart; matching to "
    "Deezer/MusicBrainz/Discogs runs on normalized forms (accents folded, "
    "'&' = 'and', apostrophes removed, punctuation stripped).",
    "Search fallbacks are tried in this order: full credit, cleaned credit "
    "(brackets/!? removed), punctuation removed (',' '.' ':' ';' etc.), "
    "accents folded, fully normalized, title+artist without a leading 'The', "
    "title first, title only, folded title only, and finally Discogs-suggested "
    "spellings when a Discogs token is configured.",
]

SPEC_TABLES: list[dict[str, Any]] = [
    {
        "table": "database_meta",
        "required": False,
        "purpose": "The one chart this database is based on (id must be 1). Optional: a database can contain no chart.",
        "columns": [
            {"name": "id", "type": "INTEGER", "notes": "always 1"},
            {"name": "chart_name", "type": "TEXT", "notes": "display name, e.g. 'Billboard Year-End Hot 100'"},
            {"name": "chart_source", "type": "TEXT", "notes": "short key/URL slug, e.g. 'billboard_year_end' (auto-slugged from the name)"},
            {"name": "source_url", "type": "TEXT", "notes": "where the chart data comes from"},
            {"name": "chart_date", "type": "TEXT", "notes": "chart edition/publication date: YYYY, YYYY-MM or YYYY-MM-DD"},
            {"name": "rank_type", "type": "TEXT", "notes": "ranked | duration_order | unranked"},
            {"name": "notes", "type": "TEXT", "notes": "free text"},
        ],
    },
    {
        "table": "songs",
        "required": True,
        "purpose": "One row per song (recording). The year is the song's appearance year, independent of the chart years.",
        "columns": [
            {"name": "id", "type": "INTEGER PRIMARY KEY", "notes": "auto"},
            {"name": "title", "type": "TEXT NOT NULL", "notes": "song title as credited"},
            {"name": "artist", "type": "TEXT NOT NULL", "notes": "artist as credited"},
            {"name": "year", "type": "INTEGER NULL", "notes": "song's year (release/first performance)"},
            {"name": "year_date", "type": "TEXT NULL", "notes": "YYYY-MM-DD, YYYY-MM or YYYY"},
            {"name": "year_precision", "type": "TEXT NULL", "notes": "day | month | year"},
            {"name": "year_status", "type": "TEXT NOT NULL", "notes": "unverified | verified | corroborated | disputed | rejected (default unverified)"},
            {"name": "year_locked", "type": "INTEGER NOT NULL", "notes": "0/1: a human locked the year"},
            {"name": "scope", "type": "TEXT NOT NULL", "notes": "hu | intl (default hu)"},
            {"name": "active", "type": "INTEGER NOT NULL", "notes": "1 keeps the song in play, 0 archives it"},
            {"name": "mb_recording_id", "type": "TEXT NULL", "notes": "MusicBrainz recording MBID, when known"},
            {"name": "discogs_release_id", "type": "TEXT NULL", "notes": "Discogs release id, when known"},
        ],
    },
    {
        "table": "chart_entries",
        "required": True,
        "purpose": "Chart placements. Several rows per song; chart years/dates/ranks are independent of the song year.",
        "columns": [
            {"name": "id", "type": "INTEGER PRIMARY KEY", "notes": "auto"},
            {"name": "song_id", "type": "INTEGER NOT NULL REFERENCES songs(id)", "notes": "owner song"},
            {"name": "chart_source", "type": "TEXT NOT NULL", "notes": "usually the database chart_source (one chart per database)"},
            {"name": "chart_name", "type": "TEXT NOT NULL", "notes": "chart display name"},
            {"name": "chart_year", "type": "INTEGER NOT NULL", "notes": "chart year (e.g. 1975)"},
            {"name": "chart_date", "type": "TEXT NULL", "notes": "exact chart date/week, if the source has it"},
            {"name": "rank", "type": "INTEGER NULL", "notes": "real rank (1 = best); NULL for unordered lists"},
            {"name": "placement_label", "type": "TEXT NULL", "notes": "display label such as '1.'"},
            {"name": "weeks_on_chart", "type": "INTEGER NULL", "notes": "optional"},
            {"name": "peak_rank", "type": "INTEGER NULL", "notes": "optional"},
            {"name": "source_url", "type": "TEXT NULL", "notes": "link to the chart row"},
            {"name": "external_key", "type": "TEXT NOT NULL", "notes": "unique per chart_source; reruns update in place"},
            {"name": "raw", "type": "JSON NULL", "notes": "original row, e.g. {\"list_position\": 3}"},
        ],
    },
    {
        "table": "external_tracks",
        "required": True,
        "purpose": "Streaming links (Deezer) and any other provider tracks. Songs may exist without one; 'Find missing links' fills them.",
        "columns": [
            {"name": "song_id", "type": "INTEGER NOT NULL", "notes": "owner song"},
            {"name": "provider", "type": "TEXT NOT NULL", "notes": "'deezer' for previews"},
            {"name": "external_id", "type": "TEXT NOT NULL", "notes": "Deezer track id"},
            {"name": "is_preferred", "type": "INTEGER NOT NULL", "notes": "exactly one preferred track per song"},
            {"name": "preview_url", "type": "TEXT NULL", "notes": "short-lived signed URL; may be empty and is refreshed on playback"},
        ],
    },
    {
        "table": "year_evidence",
        "required": True,
        "purpose": "Year claims and identifications (musicbrainz, wikidata, discogs, deezer_hint, second:<source>, llm). Kind 'identification' never sets the year.",
        "columns": [
            {"name": "song_id", "type": "INTEGER NOT NULL", "notes": "owner song"},
            {"name": "source", "type": "TEXT NOT NULL", "notes": "provider key"},
            {"name": "external_id", "type": "TEXT NOT NULL", "notes": "provider id (empty allowed)"},
            {"name": "proposed_year", "type": "INTEGER NULL", "notes": "the year the source claims"},
            {"name": "match_score", "type": "REAL NULL", "notes": "0..1 confidence"},
            {"name": "kind", "type": "TEXT NOT NULL", "notes": "year | identification"},
            {"name": "status", "type": "TEXT NOT NULL", "notes": "active | dismissed"},
        ],
    },
    {
        "table": "genres / song_genres",
        "required": True,
        "purpose": "Genre catalogue and many-to-many link. Seed rows (pop, rock, …) are created automatically when the database is created.",
        "columns": [
            {"name": "genres.slug", "type": "TEXT UNIQUE", "notes": "e.g. pop"},
            {"name": "song_genres.song_id / genre_id", "type": "INTEGER", "notes": "link rows"},
        ],
    },
    {
        "table": "song_clips",
        "required": False,
        "purpose": "Server-side recorded audio clips (YouTube fallback for songs without a Deezer preview). The audio file lives in data/clips.",
        "columns": [
            {"name": "song_id / provider", "type": "INTEGER / TEXT", "notes": "unique together, provider 'youtube'"},
            {"name": "status", "type": "TEXT", "notes": "ready | running | error | candidate"},
            {"name": "path", "type": "TEXT", "notes": "file under data/clips; a ready clip with an existing file counts as a local preview"},
        ],
    },
]

RECIPE_EXAMPLE = """// External scraper → JSON lines (outside the admin page)
{"chart_year": 1975, "chart_date": "1975-12-27", "rank": 3,
 "artist": "Queen", "title": "Bohemian Rhapsody",
 "source_url": "https://example.org/1975"}

The converter writes the file data/databases/<name>.db:
  * database_meta (id=1): chart_name, chart_source, chart_date, rank_type
  * songs: one row per song (year = song year)
  * chart_entries: one row per placement (external_key must be unique per chart_source)
  * external_tracks / year_evidence / genres: optional, filled by the admin page
Database names: letters, digits, '.', '_' or '-' (no path, no .db needed).
Then reload the page: any <name>.db in data/databases is listed automatically.
"""


SPECIFICATION: dict[str, Any] = {
    "title": "Song database format",
    "version": 2,
    "summary": (
        "A catalog is an SQLite file in data/databases. One database = one chart "
        "(named or none); a song can appear on several chart rows across years "
        "and ranks, independent of the song's own year."
    ),
    "workflow": [
        "External tooling (scrapers/converters) produces the database file from any source.",
        "Drop the .db file into data/databases (or import it on the Databases panel).",
        "The admin page lists it automatically; select it to collect, verify and edit.",
        "Import/export copies the whole SQLite file; rename changes the file name.",
    ],
    "normalization": NORMALIZATION_NOTES,
    "chart": {
        "one_chart_per_database": True,
        "rank_types": list(CHART_RANK_TYPES),
        "date_format": "YYYY, YYYY-MM or YYYY-MM-DD",
        "note": (
            "chart_entries.chart_year/chart_date/rank belong to the chart row, not to "
            "songs.year. Filtering the catalog by chart year or top N uses the entries. "
            "When songs are copied into the global song database, every placement is kept, "
            "so a global song can carry several charts."
        ),
    },
    "tables": SPEC_TABLES,
    "example": RECIPE_EXAMPLE,
}


def chart_meta_dict(record: Any) -> dict[str, Any]:
    if record is None:
        return {}
    return {
        "chart_name": record.chart_name,
        "chart_source": record.chart_source,
        "source_url": record.source_url,
        "chart_date": record.chart_date,
        "rank_type": record.rank_type,
        "notes": record.notes,
    }
