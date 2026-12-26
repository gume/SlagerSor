"""Import local chart/list files into a catalog database.

Supported inputs:
  * billboard_top20_1959_2026.json (Wikipedia Billboard year-end top 20)
  * de_top20_1960_2026.json        (validated; malformed scrapes are rejected)
  * uk_top20_1960_2026.json        (cleaned titles, bad mixed/album years skipped)
  * hungarian.txt                  (year;artist;title lines, deduplicated)

Every import goes through ``chart_import.import_chart_rows`` so entries keep
their ranks, duplicate songs share one Song row, Deezer previews are attached
through the normal pipeline and enrichment uses the global song database.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import ROOT_DIR
from ..models import ChartEntry, Song
from . import chart_import, charts, service
from .charts import (
    BILLBOARD_SOURCE,
    DE_NUMBER_ONES_SOURCE,
    DE_SOURCE,
    HUNGARIAN_SOURCE,
    LOCAL_SOURCES,
    UK_TOP10_SOURCE,
    UK_YEAR_END_SOURCE,
    ChartRow,
)
from .normalization import normalize_text

LOCAL_FILE_SPECS: list[dict[str, str]] = [
    {
        "key": "billboard",
        "filename": "billboard_top20_1959_2026.json",
        "kind": "billboard",
        "label_en": "Billboard Year-End Hot 100 top 20 (1959–2026)",
        "label_hu": "Billboard év végi Hot 100 top 20 (1959–2026)",
        "default_scope": "intl",
    },
    {
        "key": "de",
        "filename": "de_top20_1960_2026.json",
        "kind": "de",
        "label_en": "German year-end singles top 20 (1960–2026)",
        "label_hu": "Német év végi kislemez top 20 (1960–2026)",
        "default_scope": "intl",
    },
    {
        "key": "uk",
        "filename": "uk_top20_1960_2026.json",
        "kind": "uk",
        "label_en": "UK year-end / top-ten singles top 20 (1960–2026)",
        "label_hu": "Brit év végi / top-10 kislemezek top 20 (1960–2026)",
        "default_scope": "intl",
    },
    {
        "key": "hungarian",
        "filename": "hungarian.txt",
        "kind": "hungarian",
        "label_en": "Hungarian songs list (hungarian.txt)",
        "label_hu": "Magyar dalok listája (hungarian.txt)",
        "default_scope": "hu",
    },
]

# These (year, source) blocks in the source JSON are known to be album charts
# or mixed album/single year-end tables, not valid single-song rankings.
UK_INVALID_YEAR_END_BLOCKS = {
    (1970, UK_YEAR_END_SOURCE): "album chart mixed into the scrape",
    (1971, UK_YEAR_END_SOURCE): "album chart mixed into the scrape",
    (2016, UK_YEAR_END_SOURCE): "album chart scraped instead of singles",
}


@dataclass
class LocalLoadResult:
    path: Path
    kind: str
    rows: list[ChartRow] = field(default_factory=list)
    report: dict[str, Any] = field(default_factory=dict)


def _as_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def clean_artist(value: Any) -> str:
    text = html.unescape(_as_text(value))
    text = re.sub(r"\[\w+\]", "", text)
    text = re.sub(r"\s+([,;])", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip().strip('"“”').strip()
    return text


def clean_title(value: Any) -> str:
    text = html.unescape(_as_text(value))
    text = re.sub(r"\[\w+\]", "", text)
    text = text.replace('"/"', " / ").replace('" / "', " / ")
    for _ in range(4):
        updated = text
        updated = re.sub(r"\s*\(#\s*\d+\)\s*$", "", updated)
        updated = re.sub(r"\s*[‡♦†*]+\s*$", "", updated)
        updated = updated.strip().strip('"“”').strip()
        if updated == text:
            break
        text = updated
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    match = re.search(r"-?\d+", str(value or ""))
    return int(match.group(0)) if match else None


def _looks_numeric(value: str) -> bool:
    return bool(re.fullmatch(r"[\d\s.,#=-]+", value or ""))


def _looks_like_date(value: str) -> bool:
    return bool(
        re.match(
            r"^(?:\d{1,2}\s+)?(?:January|February|March|April|May|June|July|August|"
            r"September|October|November|December)\s+\d{4}$",
            value or "",
            re.I,
        )
        or re.fullmatch(r"\d{4}-\d{1,2}(?:-\d{1,2})?", value or "")
    )


def _valid_artist(value: str, *, allow_numeric: bool = False) -> bool:
    if not value or len(value) > 300:
        return False
    if (not allow_numeric and _looks_numeric(value)) or _looks_like_date(value):
        return False
    if value.lower() in {"n.a.", "n/a", "unknown", "?", "-", "—"}:
        return False
    return True


def _valid_title(value: str) -> bool:
    if not value or len(value) > 500:
        return False
    if _looks_numeric(value) or _looks_like_date(value):
        return False
    return True


def _source_bounds(source: str) -> tuple[int, int]:
    meta = charts.SOURCE_META.get(source) or {}
    start = meta.get("start_year")
    end = meta.get("end_year")
    if isinstance(start, int) and isinstance(end, int):
        return start, end
    if isinstance(meta.get("nominal_years"), (tuple, list)) and len(meta["nominal_years"]) == 2:
        return int(meta["nominal_years"][0]), int(meta["nominal_years"][1])
    return charts.CHART_MIN_YEAR, charts.CHART_MAX_YEAR


def _missing_years(present: set[int], source: str) -> list[int]:
    start, end = _source_bounds(source)
    return [year for year in range(start, end + 1) if year not in present]


def build_coverage(
    rows: Iterable[ChartRow],
    *,
    expected_sources: Iterable[str] | None = None,
    errors: Iterable[str] = (),
    note: str = "",
) -> dict[str, Any]:
    rows = list(rows)
    sources = list(expected_sources or [])
    for row in rows:
        if row.chart_source not in sources:
            sources.append(row.chart_source)
    source_reports: dict[str, Any] = {}
    all_present: set[int] = set()
    for source in sources:
        source_rows = [row for row in rows if row.chart_source == source]
        present = sorted({int(row.chart_year) for row in source_rows})
        all_present.update(present)
        meta = charts.SOURCE_META.get(source) or {}
        source_reports[source] = {
            "label_en": meta.get("label_en", source),
            "label_hu": meta.get("label_hu", source),
            "fetched_years": present,
            "missing_years": _missing_years(set(present), source),
            "entry_count": len(source_rows),
        }
    output: dict[str, Any] = {
        "sources": source_reports,
        "years_with_data": sorted(all_present),
        "entry_count": len(rows),
        "errors": list(errors),
    }
    if "billboard" in sources or BILLBOARD_SOURCE in sources:
        # Global missing-year union is useful even with multiple sources.
        pass
    # Missing years are the intersection of the nominal ranges: a year counts
    # as present when at least one source in the file covers it (e.g. the
    # German file mixes a real 1971 year-end list with Wikipedia number-one
    # hits for the other years).
    nominal_years: set[int] | None = None
    for source in sources:
        start, end = _source_bounds(source)
        years = set(range(start, end + 1))
        nominal_years = years if nominal_years is None else nominal_years & years
    if nominal_years:
        output["missing_years"] = sorted(nominal_years - all_present)
    else:
        output["missing_years"] = []
    output["note"] = note
    return output


def _load_json_items(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        for key in ("items", "rows", "songs", "data"):
            if isinstance(payload.get(key), list):
                payload = payload[key]
                break
    if not isinstance(payload, list):
        raise ValueError("expected a JSON list of chart rows")
    return [item for item in payload if isinstance(item, dict)]


def _dedupe_rows(rows: list[ChartRow]) -> tuple[list[ChartRow], int]:
    """Merge duplicate (source, year, artist, title) rows, keeping best rank."""
    chosen: dict[tuple[str, int, str, str], ChartRow] = {}
    order: list[tuple[str, int, str, str]] = []
    removed = 0
    for row in rows:
        key = (
            row.chart_source,
            int(row.chart_year),
            normalize_text(row.artist),
            normalize_text(row.title),
        )
        current = chosen.get(key)
        if current is None:
            chosen[key] = row
            order.append(key)
            continue
        removed += 1
        current_rank = current.rank if current.rank is not None else 10**9
        new_rank = row.rank if row.rank is not None else 10**9
        if new_rank < current_rank:
            chosen[key] = row
    return [chosen[key] for key in order], removed


def _make_local_row(
    *,
    source: str,
    chart_name: str,
    year: int,
    rank: int | None,
    artist: str,
    title: str,
    scope_meta: dict[str, Any],
    raw: dict[str, Any] | None = None,
    source_url: str | None = None,
    chart_rank: int | None = None,
) -> ChartRow:
    norm_artist = normalize_text(artist)
    norm_title = normalize_text(title)
    key = f"{source}:{year}:{norm_artist}:{norm_title}"
    return ChartRow(
        chart_source=source,
        chart_name=chart_name,
        chart_year=year,
        artist=artist,
        title=title,
        external_key=key,
        rank=rank,
        placement_label=f"{rank}." if rank is not None else None,
        source_url=source_url,
        chart_rank=chart_rank,
        raw={
            **(raw or {}),
            "local_file": scope_meta.get("filename"),
            "local_kind": scope_meta.get("kind"),
        },
    )


def load_billboard(path: Path, spec: dict[str, str] | None = None) -> LocalLoadResult:
    spec = spec or {}
    items = _load_json_items(path)
    rows: list[ChartRow] = []
    invalid = 0
    examples: list[str] = []
    for index, item in enumerate(items, start=1):
        year = _int_value(item.get("year"))
        rank = _int_value(item.get("rank"))
        artist = clean_artist(item.get("artist"))
        title = clean_title(item.get("title"))
        if (
            year is None
            or not (1850 <= year <= 2100)
            or rank is None
            or rank < 1
            or not _valid_artist(artist, allow_numeric=True)
            or not _valid_title(title)
        ):
            invalid += 1
            if len(examples) < 10:
                examples.append(f"row {index}: {item!r}")
            continue
        rows.append(
            _make_local_row(
                source=BILLBOARD_SOURCE,
                chart_name="Billboard Year-End Hot 100 (top 20)",
                year=year,
                rank=rank,
                artist=artist,
                title=title,
                scope_meta=spec,
                raw={
                    "file_row": index,
                    "original_artist": item.get("artist"),
                    "original_title": item.get("title"),
                    "original_source": item.get("source"),
                },
                source_url=(
                    f"https://en.wikipedia.org/wiki/"
                    f"Billboard_Year-End_Hot_100_singles_of_{year}"
                ),
                chart_rank=rank,
            )
        )
    deduped, duplicates = _dedupe_rows(rows)
    report = {
        "file": str(path),
        "kind": "billboard",
        "rows_read": len(items),
        "valid_rows": len(deduped),
        "invalid_rows": invalid,
        "duplicates_removed": duplicates,
        "invalid_examples": examples,
        "coverage": build_coverage(
            deduped,
            expected_sources=[BILLBOARD_SOURCE],
            errors=[f"skipped invalid rows: {invalid}"] if invalid else [],
            note="Billboard year-end top 20 from the supplied local JSON; ranks kept.",
        ),
    }
    return LocalLoadResult(path=path, kind="billboard", rows=deduped, report=report)


# German Wikipedia yearly "number-one hits" lists are sorted by how long a
# song stayed at number one (longest first). The rank inside the file is that
# duration order, not a year-end singles position.
DE_DURATION_RANKS = "de_number_ones"
DE_YEAR_END_RANKS = "de_year_end"


def _de_rank_kind(items: list[dict[str, Any]]) -> str:
    """Decide whether DE file ranks are year-end positions or duration order.

    ``de_number_ones`` (Wikipedia number-one hits per year) ranks by weeks at
    number one. The filename in ``source`` names the list; the current file
    mixes ``de_year_end_old`` (a real top-20 year-end list for a few years) and
    ``de_number_ones``.
    """
    hints = {str(item.get("source") or "").strip().lower() for item in items}
    hints.discard("")
    duration_hints = hints & {"de_number_ones", "de_number_ones_old"}
    year_end_hints = hints & {"de_year_end", "de_year_end_old"}
    if duration_hints and not year_end_hints:
        return DE_DURATION_RANKS
    if year_end_hints and duration_hints:
        # Mixed file: decide per row (see ``load_de``).
        return DE_DURATION_RANKS
    return DE_YEAR_END_RANKS


def load_de(path: Path, spec: dict[str, str] | None = None) -> LocalLoadResult:
    spec = spec or {}
    items = _load_json_items(path)
    numeric_artists = sum(
        1 for item in items if _looks_numeric(_as_text(item.get("artist")))
    )
    duplicate_ranks = len(items) - len(
        {(str(item.get("year")), str(item.get("rank"))) for item in items}
    )
    # The supplied DE scrape mixes album charts and stores chart positions in
    # the artist column, with title fields like "In Rock Deep Purple" (album +
    # artist) or only an artist name.  Detect that pattern and refuse to write
    # thousands of false songs into the catalog.
    corrupted = bool(
        items
        and (
            numeric_artists / max(1, len(items)) >= 0.25
            or duplicate_ranks > len(items) * 0.35
        )
    )
    if corrupted:
        report = {
            "file": str(path),
            "kind": "de",
            "rows_read": len(items),
            "valid_rows": 0,
            "invalid_rows": len(items),
            "duplicates_removed": 0,
            "rejected": True,
            "reason": (
                "The supplied DE JSON is not a usable singles chart: "
                f"{numeric_artists}/{len(items)} artist values are numeric chart "
                "positions and title values merge album/single titles with artists "
                "or contain only an artist name. Re-scrape from a valid source."
            ),
            "invalid_examples": [
                f"{item.get('year')} #{item.get('rank')}: artist={item.get('artist')!r} "
                f"title={item.get('title')!r}"
                for item in items[:5]
            ],
            "coverage": build_coverage(
                [],
                expected_sources=[DE_SOURCE],
                errors=["corrupted input file rejected; no rows imported"],
                note="No synthetic/manual replacement rows were invented for the corrupt DE file.",
            ),
        }
        return LocalLoadResult(path=path, kind="de", rows=[], report=report)

    rank_kind = _de_rank_kind(items)
    duration_order = rank_kind == DE_DURATION_RANKS
    rows: list[ChartRow] = []
    invalid = 0
    invalid_examples: list[str] = []
    year_end_years: set[int] = set()
    duration_years: set[int] = set()
    for index, item in enumerate(items, start=1):
        year = _int_value(item.get("year"))
        rank = _int_value(item.get("rank"))
        artist = clean_artist(item.get("artist"))
        title = clean_title(item.get("title"))
        original_source = str(item.get("source") or "").strip()
        if (
            year is None
            or not (1850 <= year <= 2100)
            or rank is None
            or rank < 1
            or not _valid_artist(artist)
        ):
            invalid += 1
            if len(invalid_examples) < 10:
                invalid_examples.append(
                    f"row {index}: {item.get('year')!r} #{item.get('rank')!r} "
                    f"{item.get('artist')!r} / {item.get('title')!r}"
                )
            continue
        if not _valid_title(title):
            # German song titles can legitimately be numeric ("19", "90-60-111").
            if not title or len(title) > 500 or _looks_like_date(title):
                invalid += 1
                if len(invalid_examples) < 10:
                    invalid_examples.append(
                        f"row {index}: {item.get('year')!r} #{item.get('rank')!r} "
                        f"{item.get('artist')!r} / {item.get('title')!r}"
                    )
                continue
        # The old DE fill script used ``de_year_end_old`` for real year-end
        # top-20 rows even inside a duration-ordered file.
        row_is_year_end = original_source in {
            "de_year_end_old",
            "de_year_end",
        } or not duration_order
        if row_is_year_end:
            source = DE_SOURCE
            chart_name = "German year-end singles (top 20)"
            chart_rank = rank
            year_end_years.add(year)
            source_url = f"https://de.wikipedia.org/wiki/Liste_der_Nummer-eins-Hits_in_Deutschland_({year})"
            rank_note = "official year-end position from the supplied list"
        else:
            source = DE_NUMBER_ONES_SOURCE
            chart_name = "German number-one hits by chart duration"
            # Weeks at #1 come from the list order such as "4 Wochen" -> 4.
            weeks = _int_value(item.get("weeks"))
            chart_rank = None
            duration_years.add(year)
            source_url = f"https://de.wikipedia.org/wiki/Liste_der_Nummer-eins-Hits_in_Deutschland_({year})"
            rank_note = (
                "ordered by weeks at number one in the yearly Wikipedia list; "
                "not a year-end top-20 ranking"
            )
            if weeks is not None:
                rank_note += f" ({weeks} weeks at #1)"
        rows.append(
            _make_local_row(
                source=source,
                chart_name=chart_name,
                year=year,
                rank=rank,
                artist=artist,
                title=title,
                scope_meta=spec,
                raw={
                    "file_row": index,
                    "original_source": original_source or None,
                    "rank_note": rank_note,
                },
                source_url=source_url,
                chart_rank=chart_rank,
            )
        )
    deduped, duplicates = _dedupe_rows(rows)
    report = {
        "file": str(path),
        "kind": "de",
        "rank_kind": rank_kind,
        "rows_read": len(items),
        "valid_rows": len(deduped),
        "invalid_rows": invalid,
        "duplicates_removed": duplicates,
        "invalid_examples": invalid_examples,
        "rejected": False,
        "coverage": build_coverage(
            deduped,
            expected_sources=[DE_SOURCE, DE_NUMBER_ONES_SOURCE],
            errors=[f"skipped invalid rows: {invalid}"] if invalid else [],
            note=(
                "German number-one hits from Wikipedia, ordered by weeks at #1 "
                "(duration order, not a year-end top list). Real year-end rows keep "
                "their official positions."
            ),
        ),
    }
    return LocalLoadResult(path=path, kind="de", rows=deduped, report=report)


def load_uk(path: Path, spec: dict[str, str] | None = None) -> LocalLoadResult:
    spec = spec or {}
    items = _load_json_items(path)
    rows: list[ChartRow] = []
    invalid = 0
    skipped_blocks: dict[str, int] = {}
    invalid_examples: list[str] = []
    for index, item in enumerate(items, start=1):
        year = _int_value(item.get("year"))
        rank = _int_value(item.get("rank"))
        source_raw = str(item.get("source") or UK_YEAR_END_SOURCE).strip()
        source = UK_TOP10_SOURCE if source_raw == UK_TOP10_SOURCE else UK_YEAR_END_SOURCE
        if year is not None:
            bad = UK_INVALID_YEAR_END_BLOCKS.get((year, source))
            if bad:
                invalid += 1
                skipped_blocks[f"{year}:{source}"] = skipped_blocks.get(f"{year}:{source}", 0) + 1
                if len(invalid_examples) < 10:
                    invalid_examples.append(
                        f"{year} #{rank}: {item.get('artist')!r} / {item.get('title')!r} ({bad})"
                    )
                continue
        artist = clean_artist(item.get("artist"))
        title = clean_title(item.get("title"))
        if (
            year is None
            or not (1850 <= year <= 2100)
            or rank is None
            or rank < 1
            or not _valid_artist(artist)
            or not _valid_title(title)
        ):
            invalid += 1
            if len(invalid_examples) < 10:
                invalid_examples.append(
                    f"row {index}: {item.get('year')!r} #{item.get('rank')!r} "
                    f"{item.get('artist')!r} / {item.get('title')!r}"
                )
            continue
        list_order = source == UK_TOP10_SOURCE
        rows.append(
            _make_local_row(
                source=source,
                chart_name=(
                    "UK top-ten singles (ranked list table)"
                    if list_order
                    else "UK year-end singles (top 20)"
                ),
                year=year,
                rank=rank,
                artist=artist,
                title=title,
                scope_meta=spec,
                raw={
                    "file_row": index,
                    "original_artist": item.get("artist"),
                    "original_title": item.get("title"),
                    "original_source": item.get("source"),
                    "rank_note": (
                        "row order from the UK top-ten list table; not an official "
                        "year-end rank"
                        if list_order
                        else None
                    ),
                },
                source_url=(
                    f"https://en.wikipedia.org/wiki/List_of_UK_top-ten_singles_in_{year}"
                    if list_order
                    else f"https://en.wikipedia.org/wiki/{year}_in_British_music"
                ),
                # uk_top10_ranked "ranks" are row order in an alphabetical
                # list table, so only year-end rows carry a real chart rank.
                chart_rank=None if list_order else rank,
            )
        )
    deduped, duplicates = _dedupe_rows(rows)
    errors = []
    if skipped_blocks:
        errors.append(
            "skipped invalid blocks: "
            + ", ".join(f"{key} ({count} rows)" for key, count in sorted(skipped_blocks.items()))
        )
    if invalid:
        errors.append(f"skipped invalid rows: {invalid}")
    expected = sorted({row.chart_source for row in deduped} | {UK_YEAR_END_SOURCE, UK_TOP10_SOURCE})
    report = {
        "file": str(path),
        "kind": "uk",
        "rows_read": len(items),
        "valid_rows": len(deduped),
        "invalid_rows": invalid,
        "duplicates_removed": duplicates,
        "skipped_blocks": skipped_blocks,
        "invalid_examples": invalid_examples,
        "coverage": build_coverage(
            deduped,
            expected_sources=expected,
            errors=errors,
            note=(
                "Cleaned UK list; malformed numeric/date rows dropped, known album-chart "
                "years skipped and duplicate entries merged. Top-ten list-table ranks are "
                "row order, not official year-end positions."
            ),
        ),
    }
    return LocalLoadResult(path=path, kind="uk", rows=deduped, report=report)


def load_hungarian(path: Path, spec: dict[str, str] | None = None) -> LocalLoadResult:
    spec = spec or {}
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    rows: list[ChartRow] = []
    invalid = 0
    invalid_examples: list[str] = []
    years_by_song: dict[tuple[str, str], set[int]] = {}
    labels_by_song: dict[tuple[str, str], tuple[str, str]] = {}
    for line_no, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(";", 2)
        if len(parts) < 3:
            invalid += 1
            if len(invalid_examples) < 10:
                invalid_examples.append(f"line {line_no}: {raw_line!r}")
            continue
        year = _int_value(parts[0])
        artist = clean_artist(parts[1])
        title = clean_title(parts[2])
        if (
            year is None
            or not (1850 <= year <= 2100)
            or not _valid_artist(artist)
            or not _valid_title(title)
        ):
            invalid += 1
            if len(invalid_examples) < 10:
                invalid_examples.append(f"line {line_no}: {raw_line!r}")
            continue
        pair = (normalize_text(artist), normalize_text(title))
        years_by_song.setdefault(pair, set()).add(year)
        labels_by_song[pair] = (artist, title)
        rows.append(
            _make_local_row(
                source=HUNGARIAN_SOURCE,
                chart_name="Hungarian song list (hungarian.txt)",
                year=year,
                rank=None,
                artist=artist,
                title=title,
                scope_meta=spec,
                raw={"line": line_no, "original_line": raw_line},
            )
        )
    deduped, duplicates = _dedupe_rows(rows)
    conflicts = [
        {
            "artist": labels_by_song[pair][0],
            "title": labels_by_song[pair][1],
            "years": sorted(years),
        }
        for pair, years in sorted(years_by_song.items())
        if len(years) > 1
    ]
    errors = []
    if invalid:
        errors.append(f"skipped invalid rows: {invalid}")
    if conflicts:
        errors.append(f"{len(conflicts)} songs appear with conflicting years; all years kept as chart entries")
    report = {
        "file": str(path),
        "kind": "hungarian",
        "rows_read": sum(1 for line in lines if line.strip() and not line.strip().startswith("#")),
        "valid_rows": len(deduped),
        "invalid_rows": invalid,
        "duplicates_removed": duplicates,
        "conflicting_songs": len(conflicts),
        "conflicts": conflicts[:40],
        "invalid_examples": invalid_examples,
        "coverage": build_coverage(
            deduped,
            expected_sources=[HUNGARIAN_SOURCE],
            errors=errors,
            note=(
                "No ranks were present in hungarian.txt. Duplicate lines were merged, "
                "while songs with conflicting years keep one Song row and separate chart "
                "entries per year."
            ),
        ),
    }
    return LocalLoadResult(path=path, kind="hungarian", rows=deduped, report=report)


_LOADERS = {
    "billboard": load_billboard,
    "de": load_de,
    "uk": load_uk,
    "hungarian": load_hungarian,
}


def infer_kind(path: Path, requested: str | None = None) -> str:
    if requested:
        value = requested.strip().lower()
        if value in _LOADERS:
            return value
        raise ValueError(f"Unknown local list kind: {requested}")
    name = path.name.lower()
    for spec in LOCAL_FILE_SPECS:
        if name == spec["filename"].lower():
            return spec["kind"]
    if "billboard" in name:
        return "billboard"
    if name.startswith("de_") or "german" in name or "_de_" in name:
        return "de"
    if name.startswith("uk_") or "_uk_" in name or "british" in name:
        return "uk"
    if path.suffix.lower() in {".txt", ".tsv", ".csv"} or "hungarian" in name or name == "hu.txt":
        return "hungarian"
    raise ValueError(f"Cannot infer local list format for {path.name}")


def spec_for_kind(kind: str) -> dict[str, str]:
    for spec in LOCAL_FILE_SPECS:
        if spec["kind"] == kind:
            return dict(spec)
    return {"kind": kind, "filename": "", "default_scope": "hu" if kind == "hungarian" else "intl"}


def load_local_file(path: str | Path, kind: str | None = None) -> LocalLoadResult:
    file_path = Path(path).expanduser()
    if not file_path.is_absolute():
        file_path = (Path.cwd() / file_path).resolve()
    if not file_path.exists():
        raise FileNotFoundError(file_path)
    resolved_kind = infer_kind(file_path, kind)
    spec = spec_for_kind(resolved_kind)
    spec["filename"] = file_path.name
    return _LOADERS[resolved_kind](file_path, spec)


def available_local_files(root: Path | None = None) -> list[dict[str, Any]]:
    base = root or ROOT_DIR
    result = []
    for spec in LOCAL_FILE_SPECS:
        path = base / spec["filename"]
        result.append(
            {
                **spec,
                "path": str(path),
                "exists": path.exists(),
                "size_bytes": path.stat().st_size if path.exists() else 0,
            }
        )
    return result


def resolve_local_file(value: str, *, root: Path | None = None, allow_path: bool = False) -> Path:
    base = root or ROOT_DIR
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("File name is required")
    for spec in LOCAL_FILE_SPECS:
        if raw in (spec["key"], spec["filename"]):
            return base / spec["filename"]
    if allow_path:
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute() and not candidate.exists():
            candidate = base / candidate
        return candidate.resolve()
    raise ValueError(f"Unknown local list file: {raw}")


def import_local_lists(
    session: Session,
    collector: Any,
    files: Iterable[Path | str],
    *,
    scope: str | None = None,
    genres: Iterable[str] = chart_import.DEFAULT_CHART_GENRES,
    refresh: bool = False,
    retry_missing: bool = True,
    enrich: bool = False,
    database_name: str | None = None,
    progress: charts.ProgressFn | None = None,
) -> dict[str, Any]:
    """Load local list files, import them idempotently and optionally enrich."""
    paths = [Path(item) for item in files]
    if not paths:
        raise ValueError("Choose at least one local list file")
    genre_list = [str(slug).strip() for slug in (genres or []) if str(slug).strip()]
    file_reports: list[dict[str, Any]] = []
    all_rows = 0
    aggregate = {
        "entries_created": 0,
        "entries_updated": 0,
        "songs_created": 0,
        "tracks_added": 0,
        "deezer_matched": 0,
        "global_cache_hits": 0,
        "local_duplicates_reused": 0,
        "unmatched_entries": 0,
        "warnings": [],
    }
    imported_sources: set[str] = set()
    total_files = len(paths)
    for file_index, path in enumerate(paths, start=1):
        loaded = load_local_file(path)
        spec = spec_for_kind(loaded.kind)
        file_scope = scope or str(spec.get("default_scope") or "intl")
        if loaded.rows:
            def file_progress(done: int, total: int, message: str) -> None:
                if progress:
                    progress(
                        file_index - 1,
                        total_files,
                        f"{path.name}: {message}",
                    )

            summary = chart_import.import_chart_rows(
                session,
                collector,
                loaded.rows,
                scope=file_scope,
                genres=genre_list,
                retry_missing=retry_missing,
                refresh=refresh,
                database_name=database_name,
                progress=file_progress,
            )
            imported_sources.update({row.chart_source for row in loaded.rows})
        else:
            summary = {
                "entries_total": 0,
                "entries_created": 0,
                "entries_updated": 0,
                "songs_created": 0,
                "tracks_added": 0,
                "deezer_matched": 0,
                "global_cache_hits": 0,
                "local_duplicates_reused": 0,
                "unmatched_entries": 0,
                "warnings": [],
                "message": "No valid rows imported.",
            }
        for key in (
            "entries_created",
            "entries_updated",
            "songs_created",
            "tracks_added",
            "deezer_matched",
            "global_cache_hits",
            "local_duplicates_reused",
            "unmatched_entries",
        ):
            aggregate[key] += int(summary.get(key) or 0)
        aggregate["warnings"].extend(summary.get("warnings") or [])
        all_rows += int(summary.get("entries_total") or 0)
        file_reports.append(
            {
                "file": str(path),
                "filename": path.name,
                "kind": loaded.kind,
                "scope": file_scope,
                "report": loaded.report,
                "import": summary,
            }
        )
        if progress:
            report = loaded.report
            detail = (
                f"{path.name}: {report.get('valid_rows', 0)} valid, "
                f"{report.get('invalid_rows', 0)} invalid, "
                f"{report.get('duplicates_removed', 0)} duplicates merged"
            )
            if report.get("rejected"):
                detail += f" — {report.get('reason')}"
            progress(
                file_index,
                total_files,
                detail
                + (
                    f"; chart import: {summary.get('message')}"
                    if loaded.rows
                    else ""
                ),
            )

    enrichment_summary: dict[str, Any] | None = None
    if enrich and imported_sources:
        stmt = (
            select(Song)
            .where(
                Song.year_locked.is_(False),
                Song.year_status.in_(("unverified", "disputed")),
                Song.chart_entries.any(ChartEntry.chart_source.in_(imported_sources)),
            )
            .order_by(Song.id)
        )
        songs = list(session.scalars(stmt).all())
        counts: dict[str, int] = {}
        warnings: list[str] = []
        for index, song in enumerate(songs, start=1):
            try:
                result = service.enrich_song(
                    session, collector, song, refresh=refresh
                )
                status = str(result.get("skipped") or result.get("status") or "unknown")
                counts[status] = counts.get(status, 0) + 1
                for warning in result.get("warnings") or []:
                    warnings.append(f"{song.artist} — {song.title}: {warning}")
            except Exception as exc:  # noqa: BLE001 - keep batch resilient
                counts["error"] = counts.get("error", 0) + 1
                warnings.append(f"{song.artist} — {song.title}: {exc}")
            if progress and (index == len(songs) or index % 10 == 0):
                progress(
                    total_files,
                    total_files,
                    f"Enriching [{index}/{len(songs)}] {song.artist} — {song.title}",
                )
        enrichment_summary = {
            "processed": len(songs),
            "summary": counts,
            "warnings": warnings[:100],
        }

    aggregate["entries_total"] = all_rows
    aggregate["files"] = len(file_reports)
    aggregate["message"] = (
        f"Local lists: {aggregate['entries_created']} new / "
        f"{aggregate['entries_updated']} updated entries, "
        f"{aggregate['songs_created']} new songs, "
        f"{aggregate['deezer_matched']} Deezer matches"
        + (
            f", {aggregate['global_cache_hits']} global cache hits"
            if aggregate["global_cache_hits"]
            else ""
        )
        + (
            f", {len(aggregate['warnings'])} warnings"
            if aggregate["warnings"]
            else ""
        )
    )
    if enrichment_summary is not None:
        aggregate["message"] += (
            f"; enriched {enrichment_summary['processed']} songs ("
            + ", ".join(
                f"{key}={value}" for key, value in sorted(enrichment_summary["summary"].items())
            )
            + ")"
        )
    return {
        "files": file_reports,
        "import": aggregate,
        "enrich": enrichment_summary,
        "message": aggregate["message"],
    }
