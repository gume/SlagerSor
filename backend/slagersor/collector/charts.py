from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote, urlencode

import httpx

from ..config import Settings, get_settings
from .http import ProviderError, provider_limiter
from .normalization import fold_accents, normalize_text

ProgressFn = Callable[[int, int, str], None]

CHART_MIN_YEAR = 1965
CHART_MAX_YEAR = 2026
SLAGERLISTAK_FIRST_YEAR = 1994
SLAGERLISTAK_LAST_YEAR = CHART_MAX_YEAR

SLAGERLISTAK_SOURCE = "slagerlistak_radio"
TANCDAL_SOURCE = "tancdalfesztival"
CHART_SOURCES = (SLAGERLISTAK_SOURCE, TANCDAL_SOURCE)

BILLBOARD_SOURCE = "billboard_year_end"
DE_SOURCE = "de_year_end"
DE_NUMBER_ONES_SOURCE = "de_number_ones"
UK_YEAR_END_SOURCE = "uk_year_end"
UK_TOP10_SOURCE = "uk_top10_ranked"
HUNGARIAN_SOURCE = "hungarian_song_list"
LOCAL_SOURCES = (
    BILLBOARD_SOURCE,
    DE_SOURCE,
    UK_YEAR_END_SOURCE,
    UK_TOP10_SOURCE,
    HUNGARIAN_SOURCE,
    DE_NUMBER_ONES_SOURCE,
)

SOURCE_META: dict[str, dict[str, Any]] = {
    SLAGERLISTAK_SOURCE: {
        "label_en": "MAHASZ / Rádiós Top 100 year-end chart (slagerlistak.hu)",
        "label_hu": "MAHASZ / Rádiós Top 100 éves lista (slagerlistak.hu)",
        "nominal_years": f"{SLAGERLISTAK_FIRST_YEAR}-{SLAGERLISTAK_LAST_YEAR}",
        "start_year": SLAGERLISTAK_FIRST_YEAR,
        "end_year": SLAGERLISTAK_LAST_YEAR,
        "kind": "scraped",
    },
    TANCDAL_SOURCE: {
        "label_en": "Táncdalfesztivál finalists (Hungarian Wikipedia)",
        "label_hu": "Táncdalfesztivál döntősök (magyar Wikipédia)",
        "start_year": 1965,
        "end_year": 2003,
        "kind": "scraped",
    },
    BILLBOARD_SOURCE: {
        "label_en": "Billboard Year-End Hot 100 (Top 20)",
        "label_hu": "Billboard év végi Hot 100 (Top 20)",
        "nominal_years": "1959-2026",
        "start_year": 1959,
        "end_year": 2026,
        "kind": "local",
    },
    DE_SOURCE: {
        "label_en": "German year-end singles (Top 20)",
        "label_hu": "Német év végi kislemezlista (Top 20)",
        "nominal_years": "1960-2026",
        "start_year": 1960,
        "end_year": 2026,
        "kind": "local",
    },
    UK_YEAR_END_SOURCE: {
        "label_en": "UK year-end singles (Top 20)",
        "label_hu": "Brit év végi kislemezlista (Top 20)",
        "nominal_years": "1960-2026",
        "start_year": 1960,
        "end_year": 2026,
        "kind": "local",
    },
    DE_NUMBER_ONES_SOURCE: {
        "label_en": "German number-one hits by chart duration (Wikipedia)",
        "label_hu": "Német listavezető dalok listás időtartam szerint (Wikipédia)",
        "nominal_years": "1960-2026",
        "start_year": 1960,
        "end_year": 2026,
        "kind": "local",
    },
    UK_TOP10_SOURCE: {
        "label_en": "UK top-ten singles (ranked list table)",
        "label_hu": "Brit top-10 kislemezek (rangsorolt táblázat)",
        "nominal_years": "1960-2026",
        "start_year": 1960,
        "end_year": 2026,
        "kind": "local",
    },
    HUNGARIAN_SOURCE: {
        "label_en": "Hungarian song list (hungarian.txt)",
        "label_hu": "Magyar dalok listája (hungarian.txt)",
        "nominal_years": "1960-2026",
        "start_year": 1960,
        "end_year": 2026,
        "kind": "local",
    },
}

# Hungarian Wikipedia pages containing finalist ("Döntő") tables. A page may
# document more than one edition (Interpop '86 and '88).
TANCDALFESZTIVAL_PAGES: list[dict[str, Any]] = [
    {"page": "Táncdalfesztivál ’66", "years": [1966]},
    {"page": "Táncdalfesztivál ’67", "years": [1967]},
    {"page": "Táncdalfesztivál ’68", "years": [1968]},
    {"page": "Táncdalfesztivál ’69", "years": [1969]},
    {"page": "Táncdalfesztivál ’71", "years": [1971]},
    {"page": "Táncdalfesztivál ’72", "years": [1972]},
    {"page": "Metronóm ’77", "years": [1977]},
    {"page": "A Magyar Televízió Tánc- és Popdalfesztiválja 1981", "years": [1981]},
    {"page": "Interpop Fesztivál", "years": [1986, 1988]},
    {"page": "Popfesztivál ’91", "years": [1991]},
    {"page": "Egri Táncdalfesztivál", "years": [1992]},
    {"page": "Pop-Rock Fesztivál ’93", "years": [1993]},
    {"page": "Fesztivál ’94", "years": [1994]},
]
TANCDAL_YEARS = sorted({year for spec in TANCDALFESZTIVAL_PAGES for year in spec["years"]})
TANCDAL_FIRST_YEAR = 1965
TANCDAL_LAST_YEAR = 2003


@dataclass
class ChartRow:
    chart_source: str
    chart_name: str
    chart_year: int
    artist: str
    title: str
    external_key: str
    chart_date: str | None = None
    category: str | None = None
    rank: int | None = None
    placement_label: str | None = None
    weeks_on_chart: int | None = None
    peak_rank: int | None = None
    source_url: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    # Numeric chart position when it is a real chart rank (year-end singles
    # lists). ``rank`` stays the display order within the provided list.
    chart_rank: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# HTTP fetching with polite rate limiting + disk cache


class WebFetcher:
    """Small text/JSON fetcher for chart sources (cache, rate limit, retries)."""

    def __init__(
        self,
        *,
        user_agent: str,
        cache_dir: Path,
        timeout_s: float = 20.0,
        min_interval_s: float = 0.5,
        max_retries: int = 4,
        cache_ttl_s: int = 7 * 24 * 3600,
        client: httpx.Client | None = None,
    ):
        self.cache_dir = cache_dir
        self.cache_ttl_s = cache_ttl_s
        self.max_retries = max(0, max_retries)
        self.limiter = provider_limiter("charts", min_interval_s)
        self._client = client or httpx.Client(
            headers={"User-Agent": user_agent, "Accept": "*/*"},
            timeout=timeout_s,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "WebFetcher":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _cache_path(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.txt"

    def _cache_get(self, url: str) -> str | None:
        path = self._cache_path(url)
        if not path.exists():
            return None
        if time.time() - path.stat().st_mtime > self.cache_ttl_s:
            return None
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return None

    def _cache_put(self, url: str, text: str) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path = self._cache_path(url)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass

    def get_text(self, url: str, *, refresh: bool = False) -> str | None:
        if not refresh:
            cached = self._cache_get(url)
            if cached is not None:
                return cached
        last_error: ProviderError | None = None
        for attempt in range(self.max_retries + 1):
            self.limiter.wait()
            try:
                response = self._client.get(url)
            except httpx.TimeoutException as exc:
                last_error = ProviderError(f"timeout: {exc}", retryable=True)
            except httpx.HTTPError as exc:
                last_error = ProviderError(f"network error: {exc}", retryable=True)
            else:
                status = response.status_code
                if status == 404:
                    return None
                if status in {429, 500, 502, 503, 504}:
                    last_error = ProviderError(
                        f"HTTP {status} for {url}: {response.text[:200]}",
                        status=status,
                        retryable=True,
                    )
                    if attempt < self.max_retries:
                        retry_after = response.headers.get("Retry-After")
                        try:
                            wait_s = min(float(retry_after), 30.0) if retry_after else None
                        except ValueError:
                            wait_s = None
                        delay = wait_s if wait_s is not None else min(8.0, 1.2 * (2**attempt))
                        if delay > 0:
                            time.sleep(delay)
                        continue
                elif status >= 400:
                    raise ProviderError(
                        f"HTTP {status} for {url}: {response.text[:200]}", status=status
                    )
                else:
                    text = response.text
                    self._cache_put(url, text)
                    return text
            if attempt < self.max_retries:
                delay = min(8.0, 1.2 * (2**attempt))
                if delay > 0:
                    time.sleep(delay)
        raise last_error or ProviderError(f"request failed for {url}", retryable=True)


class ChartSourceClient:
    """Fetches charts from slagerlistak.hu (MAHASZ archive) and Hungarian Wikipedia."""

    def __init__(self, settings: Settings | None = None, *, fetcher: WebFetcher | None = None):
        self.settings = settings or get_settings()
        self._owns_fetcher = fetcher is None
        cache_root = Path(self.settings.data_dir) / "cache" / "charts"
        self.fetcher = fetcher or WebFetcher(
            user_agent=self.settings.user_agent,
            cache_dir=cache_root,
            timeout_s=self.settings.request_timeout_s,
            min_interval_s=self.settings.chart_min_interval_s,
            max_retries=self.settings.http_max_retries,
        )

    def close(self) -> None:
        if self._owns_fetcher:
            self.fetcher.close()

    def __enter__(self) -> "ChartSourceClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def radio_chart_url(self, year: int) -> str:
        base = self.settings.slagerlistak_base_url.rstrip("/")
        return f"{base}/archivum/eves-osszesitett-slagerlistak/radios/{year}"

    def radio_chart_html(self, year: int, *, refresh: bool = False) -> str | None:
        return self.fetcher.get_text(self.radio_chart_url(year), refresh=refresh)

    def wikipedia_url(self, page: str) -> str:
        return f"https://hu.wikipedia.org/wiki/{quote(page.replace(' ', '_'))}"

    def wikipedia_wikitext(self, page: str, *, refresh: bool = False) -> str | None:
        base = self.settings.wikipedia_api_url
        separator = "&" if "?" in base else "?"
        query = urlencode(
            {
                "action": "parse",
                "page": page,
                "prop": "wikitext",
                "format": "json",
                "formatversion": "2",
                "redirects": "1",
            }
        )
        text = self.fetcher.get_text(f"{base}{separator}{query}", refresh=refresh)
        if text is None:
            return None
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ProviderError(f"Invalid Wikipedia JSON for {page}: {exc}") from exc
        if not isinstance(payload, dict) or "parse" not in payload:
            return None
        wikitext = (payload.get("parse") or {}).get("wikitext")
        return str(wikitext) if wikitext is not None else None


# ---------------------------------------------------------------------------
# slagerlistak.hu HTML parser


class _MiniTableParser(HTMLParser):
    """Extract table rows/cells (tag, classes, text) from simple HTML tables."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, Any]] = []
        self._row: dict[str, Any] | None = None
        self._cell: dict[str, Any] | None = None
        self._table_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key.lower(): (value or "") for key, value in attrs}
        if tag == "table":
            self._table_depth += 1
            return
        if self._table_depth != 1:
            return
        if tag == "tr":
            self._row = {"attrs": attr, "cells": []}
        elif tag in ("td", "th") and self._row is not None:
            classes = {item for item in attr.get("class", "").split() if item}
            self._cell = {
                "tag": tag,
                "attrs": attr,
                "classes": classes,
                "parts": [],
            }
        elif tag == "br" and self._cell is not None:
            self._cell["parts"].append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "table":
            self._table_depth = max(0, self._table_depth - 1)
        elif self._table_depth != 1:
            return
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._cell["text"] = "".join(self._cell.pop("parts"))
            self._row["cells"].append(self._cell)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None and self._table_depth == 1:
            self._cell["parts"].append(data)


def _clean_lines(text: str) -> list[str]:
    return [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]


def _int_or_none(text: str | None) -> int | None:
    match = re.search(r"\d+", text or "")
    return int(match.group(0)) if match else None


def parse_slagerlistak_radio_html(
    html: str, year: int, *, source_url: str | None = None
) -> list[ChartRow]:
    parser = _MiniTableParser()
    parser.feed(html)
    rows: list[ChartRow] = []
    chart_name = f"Rádiós Top 100 - hallgatottsági adatok alapján - {year}"
    for row in parser.rows:
        by_class: dict[str, dict[str, Any]] = {}
        for cell in row["cells"]:
            for cls in cell["classes"]:
                by_class.setdefault(cls, cell)
        rank_cell = by_class.get("no_sor")
        song_cell = by_class.get("lemez_sor2")
        if not rank_cell or not song_cell:
            continue
        rank = _int_or_none(rank_cell["text"].replace("\ufeff", ""))
        lines = _clean_lines(song_cell["text"])
        if rank is None or len(lines) < 2:
            continue
        artist = lines[0]
        label = None
        rest = lines[1:]
        if rest and rest[-1].startswith("(") and rest[-1].endswith(")"):
            label = rest[-1].strip("() ")
            rest = rest[:-1]
        title = " ".join(rest).strip()
        if not artist or not title:
            continue
        weeks = _int_or_none(by_class.get("hetek_szama_sor", {}).get("text", ""))
        peak = _int_or_none(by_class.get("csucs_sor", {}).get("text", ""))
        rows.append(
            ChartRow(
                chart_source=SLAGERLISTAK_SOURCE,
                chart_name=chart_name,
                chart_year=year,
                artist=artist,
                title=title,
                external_key=f"{SLAGERLISTAK_SOURCE}:{year}:{rank}",
                rank=rank,
                placement_label=f"{rank}.",
                weeks_on_chart=weeks,
                peak_rank=peak,
                source_url=source_url,
                raw={"label": label, "weeks_on_chart": weeks, "peak_rank": peak},
            )
        )
    return rows


# ---------------------------------------------------------------------------
# Wikipedia wikitext parser


_HEADING_RE = re.compile(r"^(={2,6})\s*(.*?)\s*\1\s*$")
_REF_RE = re.compile(r"<ref\b[^>]*?/>|<ref\b[^>]*?>.*?</ref>", re.I | re.S)
_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_wiki_text(value: str) -> str:
    text = _COMMENT_RE.sub(" ", value or "")
    text = _REF_RE.sub("", text)
    # Drop simple templates such as {{jegyzet*|...}} / {{zászló|...}} to their text.
    for _ in range(4):
        updated = re.sub(r"\{\{[^{}]*\}\}", "", text)
        if updated == text:
            break
        text = updated
    # [[target|label]] -> label, [[target]] -> target
    for _ in range(4):
        updated = re.sub(r"\[\[[^\[\]]*?\|([^\[\]]*?)\]\]", r"\1", text)
        updated = re.sub(r"\[\[([^\[\]]*?)\]\]", r"\1", updated)
        if updated == text:
            break
        text = updated
    text = re.sub(r"''+", "", text)
    text = _TAG_RE.sub(" ", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    text = re.sub(r"\s+", " ", text)
    return text.strip(" \t\n–-|")


def _parse_attrs(prefix: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for match in re.finditer(r"([A-Za-z_-]+)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s]+)", prefix):
        attrs[match.group(1).lower()] = match.group(2).strip("\"'")
    return attrs


def _split_cell_line(line: str, marker: str) -> list[tuple[str, str]]:
    """Return (cell_attrs_string, cell_text) pieces from a wikitext cell line."""
    body = line[1:]  # strip leading | or !
    pieces = re.split(r"\|\|", body)
    result: list[tuple[str, str]] = []
    for piece in pieces:
        attr_prefix = ""
        value = piece
        # Cell attributes are `attr="value" |content`; avoid wiki links/templates.
        if "|" in piece:
            prefix, rest = piece.split("|", 1)
            prefix_lower = prefix.lower()
            looks_like_attrs = (
                "=" in prefix
                and "[[" not in prefix
                and "{{" not in prefix
                and (
                    "rowspan" in prefix_lower
                    or "colspan" in prefix_lower
                    or "bgcolor" in prefix_lower
                    or "align" in prefix_lower
                    or "style" in prefix_lower
                    or "class" in prefix_lower
                    or "width" in prefix_lower
                    or "scope" in prefix_lower
                )
            ) or re.match(r"^\s*(?:rowspan|colspan|bgcolor|align|style|class|width)\b", prefix_lower)
            if looks_like_attrs:
                attr_prefix = prefix
                value = rest
        result.append((attr_prefix.strip(), value.strip()))
    return result


@dataclass
class _WikiCell:
    text: str
    header: bool = False
    bgcolor: str | None = None
    rowspan: int = 1
    colspan: int = 1


def _parse_wiki_table(lines: list[str]) -> list[list[_WikiCell]]:
    """Parse rows of a single wikitext table, expanding rowspan/colspan."""
    raw_rows: list[tuple[str | None, list[_WikiCell]]] = []
    current_cells: list[_WikiCell] = []
    current_bg: str | None = None
    row_active = False
    header_done = False

    def flush() -> None:
        nonlocal current_cells, current_bg, row_active
        if row_active or current_cells:
            raw_rows.append((current_bg, current_cells))
        current_cells = []
        current_bg = None
        row_active = False

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("|+") or line.startswith("|-") is False and not line.startswith(("|", "!")):
            continue
        if line.startswith("|-"):
            flush()
            attrs = _parse_attrs(line[2:])
            current_bg = attrs.get("bgcolor")
            continue
        if line.startswith("|}"):
            break
        if not line.startswith(("|", "!")):
            continue
        marker = line[0]
        # Rows may have cells separated by || on one line.
        for attr_text, text in _split_cell_line(line, marker):
            attrs = _parse_attrs(attr_text)
            rowspan = max(1, int(attrs.get("rowspan", "1") or 1)) if attrs.get("rowspan", "1").isdigit() else 1
            colspan = max(1, int(attrs.get("colspan", "1") or 1)) if attrs.get("colspan", "1").isdigit() else 1
            cell = _WikiCell(
                text=_clean_wiki_text(text),
                header=(marker == "!"),
                bgcolor=attrs.get("bgcolor") or current_bg,
                rowspan=rowspan,
                colspan=colspan,
            )
            current_cells.append(cell)
            row_active = True

    flush()
    if not raw_rows:
        return []

    # Identify the header row: first row whose cells are all header cells.
    header_index = None
    for index, (_bg, cells) in enumerate(raw_rows):
        if cells and all(cell.header for cell in cells):
            header_index = index
            break
    if header_index is None:
        header_index = 0

    header_cells = raw_rows[header_index][1]
    data_raw_rows = raw_rows[header_index + 1 :]

    def expand(rows: list[tuple[str | None, list[_WikiCell]]]) -> list[list[_WikiCell]]:
        pending: dict[int, tuple[int, _WikiCell]] = {}
        expanded: list[list[_WikiCell]] = []
        for _bg, cells in rows:
            grid: list[_WikiCell] = []
            new_pending: dict[int, tuple[int, _WikiCell]] = {}
            queue = list(cells)
            col = 0
            # Ensure we continue while cells remain or pending spans cover col.
            while queue or col in pending:
                if col in pending:
                    remaining, span_cell = pending[col]
                    grid.append(span_cell)
                    if remaining > 1:
                        new_pending[col] = (remaining - 1, span_cell)
                    col += 1
                    continue
                cell = queue.pop(0)
                for _ in range(cell.colspan):
                    grid.append(cell)
                    if cell.rowspan > 1:
                        new_pending[col] = (cell.rowspan - 1, cell)
                    col += 1
            # Fill any pending columns that came after consumed cells.
            while col in pending:
                remaining, span_cell = pending[col]
                grid.append(span_cell)
                if remaining > 1:
                    new_pending[col] = (remaining - 1, span_cell)
                col += 1
            pending = new_pending
            expanded.append(grid)
        return expanded

    header_grid = expand([raw_rows[header_index]])[0] if header_cells else []
    data_grid = expand(data_raw_rows)

    def header_key(text: str) -> str:
        folded = fold_accents(text.lower())
        return re.sub(r"\s+", " ", folded).strip()

    headers = [header_key(_clean_wiki_text(cell.text)) for cell in header_grid]
    column_map: dict[str, int] = {}

    def find_col(predicate) -> int | None:
        for idx, label in enumerate(headers):
            if predicate(label):
                return idx
        return None

    col_rank = find_col(lambda h: h in ("#", "no", "no.", "sorszam") or h.startswith("#"))
    col_artist = find_col(lambda h: "eloado" in h)
    col_title = find_col(lambda h: "dal" in h and "zene" not in h and "szerzo" not in h)
    col_category = find_col(lambda h: "kategoria" in h)
    col_placement = find_col(lambda h: "helyezes" in h)
    if col_rank is not None:
        column_map["rank"] = col_rank
    if col_artist is not None:
        column_map["artist"] = col_artist
    if col_title is not None:
        column_map["title"] = col_title
    if col_category is not None:
        column_map["category"] = col_category
    if col_placement is not None:
        column_map["placement"] = col_placement

    rows_out: list[list[_WikiCell]] = []
    for grid in data_grid:
        # attach header metadata to a dict-like wrapper; caller needs map + cells
        rows_out.append(grid)
    # Store column map on the list via a small attribute holder (tuple).
    return [header_grid, *rows_out]  # type: ignore[list-item]


def _wiki_table_with_columns(
    table_lines: list[str],
) -> tuple[list[str], list[list[_WikiCell]], dict[str, int | None]]:
    # Reuse parser but recover headers/column mapping.
    parsed = _parse_wiki_table(table_lines)
    headers = [cell.text for cell in parsed[0]] if parsed else []
    rows = [row for row in parsed[1:]]

    def norm(text: str) -> str:
        return re.sub(r"\s+", " ", fold_accents(text.lower())).strip()

    keys = [norm(h) for h in headers]
    cols: dict[str, int | None] = {"rank": None, "artist": None, "title": None, "category": None, "placement": None}
    for idx, key in enumerate(keys):
        if cols["rank"] is None and (key in ("#", "no", "no.", "sorszam") or key.startswith("#")):
            cols["rank"] = idx
        if cols["artist"] is None and "eloado" in key:
            cols["artist"] = idx
        if cols["title"] is None and "dal" in key and "zene" not in key and "szerzo" not in key:
            cols["title"] = idx
        if cols["category"] is None and "kategoria" in key:
            cols["category"] = idx
        if cols["placement"] is None and "helyezes" in key:
            cols["placement"] = idx
    return headers, rows, cols


def _year_from_heading_stack(stack: list[tuple[int, str]]) -> int | None:
    for _level, heading in reversed(stack):
        match = re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", heading)
        if match:
            return int(match.group(0))
        match = re.search(r"[’'](\d{2})(?!\d)", heading)
        if match:
            return 1900 + int(match.group(1))
    return None


def parse_tancdalfesztival_wikitext(
    wikitext: str,
    *,
    page: str,
    expected_year: int | None = None,
    source_url: str | None = None,
) -> list[ChartRow]:
    lines = wikitext.splitlines()
    rows: list[ChartRow] = []
    heading_stack: list[tuple[int, str]] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        heading = _HEADING_RE.match(line.strip())
        if not heading:
            index += 1
            continue
        level = len(heading.group(1))
        section_title = heading.group(2).strip()
        while heading_stack and heading_stack[-1][0] >= level:
            heading_stack.pop()
        heading_stack.append((level, section_title))
        index += 1
        folded_title = fold_accents(section_title.lower())
        if "donto" not in folded_title or "elodonto" in folded_title:
            continue
        # Collect this final section's lines until the next heading of same/higher rank.
        section_lines: list[str] = []
        while index < len(lines):
            nxt = lines[index].strip()
            nxt_heading = _HEADING_RE.match(nxt)
            if nxt_heading and len(nxt_heading.group(1)) <= level:
                break
            section_lines.append(lines[index])
            index += 1
        # Find the first table in the section.
        table_lines: list[str] = []
        in_table = False
        for sec_line in section_lines:
            stripped = sec_line.strip()
            if not in_table and stripped.startswith("{|"):
                in_table = True
                table_lines = [sec_line]
            elif in_table:
                table_lines.append(sec_line)
                if stripped.startswith("|}"):
                    break
        if not table_lines:
            continue
        year = _year_from_heading_stack(heading_stack) or expected_year
        if year is None:
            continue
        headers, data_rows, cols = _wiki_table_with_columns(table_lines)
        if cols["artist"] is None or cols["title"] is None:
            continue
        for row_index, row in enumerate(data_rows, start=1):
            def cell_at(key: str) -> _WikiCell | None:
                idx = cols.get(key)
                if idx is None or idx >= len(row):
                    return None
                return row[idx]

            artist = _clean_wiki_text(cell_at("artist").text if cell_at("artist") else "")
            title = _clean_wiki_text(cell_at("title").text if cell_at("title") else "")
            if not artist or not title:
                continue
            if fold_accents(title.lower()).strip(". ") in {"n.a", "n a", "na", "-", "—", "?"}:
                continue
            rank_cell = cell_at("rank")
            rank_text = rank_cell.text if rank_cell else ""
            rank = _int_or_none(rank_text)
            placement_cell = cell_at("placement")
            placement_text = placement_cell.text.strip() if placement_cell else ""
            category_cell = cell_at("category")
            category = _clean_wiki_text(category_cell.text) if category_cell else None
            bgcolor = next((c.bgcolor for c in (row) if c and c.bgcolor), None)
            if not rank and placement_text:
                rank = _int_or_none(placement_text)
            placement_label = placement_text or (f"{rank}." if rank else None)
            key = (
                f"{TANCDAL_SOURCE}:{page}:{year}:{row_index}:"
                f"{normalize_text(artist)}:{normalize_text(title)}"
            )
            rows.append(
                ChartRow(
                    chart_source=TANCDAL_SOURCE,
                    chart_name=page,
                    chart_year=year,
                    artist=artist,
                    title=title,
                    external_key=key,
                    category=category or None,
                    rank=rank,
                    placement_label=placement_label,
                    source_url=source_url or f"https://hu.wikipedia.org/wiki/{quote(page.replace(' ', '_'))}",
                    raw={
                        "section": section_title,
                        "bgcolor": bgcolor,
                        "headers": headers,
                        "rank_text": rank_text,
                        "placement_text": placement_text,
                    },
                )
            )
    return rows


# ---------------------------------------------------------------------------
# Scrape orchestration + coverage report


def _missing_years(requested: list[int], present: set[int], nominal: list[int]) -> list[int]:
    wanted = set(requested) & set(nominal)
    return sorted(year for year in wanted if year not in present)


def scrape_charts(
    client: ChartSourceClient,
    *,
    sources: list[str] | None = None,
    years: list[int] | None = None,
    refresh: bool = False,
    progress: ProgressFn | None = None,
) -> dict[str, Any]:
    selected_sources = [source for source in (sources or list(CHART_SOURCES)) if source]
    unknown = [source for source in selected_sources if source not in CHART_SOURCES]
    if unknown:
        raise ValueError(f"Unknown chart source(s): {', '.join(unknown)}")
    selected_sources = list(dict.fromkeys(selected_sources))
    requested_years = sorted(
        {
            int(year)
            for year in (years or range(CHART_MIN_YEAR, CHART_MAX_YEAR + 1))
            if int(year) > 0
        }
    )
    rows_by_source: dict[str, list[ChartRow]] = {source: [] for source in selected_sources}
    errors: dict[str, list[str]] = {source: [] for source in selected_sources}
    fetched_by_source: dict[str, set[int]] = {source: set() for source in selected_sources}

    radio_years = (
        [y for y in requested_years if SLAGERLISTAK_FIRST_YEAR <= y <= SLAGERLISTAK_LAST_YEAR]
        if SLAGERLISTAK_SOURCE in selected_sources
        else []
    )
    wiki_pages: list[tuple[dict[str, Any], list[int]]] = []
    if TANCDAL_SOURCE in selected_sources:
        for spec in TANCDALFESZTIVAL_PAGES:
            needed = [y for y in spec["years"] if y in requested_years]
            if needed:
                wiki_pages.append((spec, needed))

    total_tasks = len(radio_years) + len(wiki_pages)
    done = 0

    def report(message: str) -> None:
        if progress:
            progress(done, total_tasks, message)

    for year in radio_years:
        url = client.radio_chart_url(year)
        try:
            html = client.radio_chart_html(year, refresh=refresh)
        except Exception as exc:  # noqa: BLE001 - keep scraping other years
            errors[SLAGERLISTAK_SOURCE].append(f"{year}: {exc}")
            html = None
        parsed: list[ChartRow] = []
        if html:
            try:
                parsed = parse_slagerlistak_radio_html(html, year, source_url=url)
            except Exception as exc:  # noqa: BLE001
                errors[SLAGERLISTAK_SOURCE].append(f"{year}: parse error: {exc}")
        if parsed:
            rows_by_source[SLAGERLISTAK_SOURCE].extend(parsed)
            fetched_by_source[SLAGERLISTAK_SOURCE].add(year)
        done += 1
        report(f"slagerlistak.hu radio {year}: {len(parsed)} rows")

    for spec, needed_years in wiki_pages:
        page = spec["page"]
        default_year = needed_years[0] if len(spec["years"]) == 1 else None
        url = client.wikipedia_url(page)
        try:
            wikitext = client.wikipedia_wikitext(page, refresh=refresh)
        except Exception as exc:  # noqa: BLE001
            errors[TANCDAL_SOURCE].append(f"{page}: {exc}")
            wikitext = None
        parsed = []
        if wikitext:
            try:
                all_rows = parse_tancdalfesztival_wikitext(
                    wikitext, page=page, expected_year=default_year, source_url=url
                )
                wanted = set(needed_years)
                parsed = [row for row in all_rows if row.chart_year in wanted]
            except Exception as exc:  # noqa: BLE001
                errors[TANCDAL_SOURCE].append(f"{page}: parse error: {exc}")
        if parsed:
            rows_by_source[TANCDAL_SOURCE].extend(parsed)
            fetched_by_source[TANCDAL_SOURCE].update({row.chart_year for row in parsed})
        done += 1
        report(f"Wikipedia {page}: {len(parsed)} rows")

    source_reports: dict[str, Any] = {}
    for source in selected_sources:
        present = fetched_by_source[source]
        if source == SLAGERLISTAK_SOURCE:
            nominal = list(range(SLAGERLISTAK_FIRST_YEAR, SLAGERLISTAK_LAST_YEAR + 1))
            note = (
                "Annual Rádiós Top 100 lists exist on slagerlistak.hu from 2004 onward; "
                "no annual MAHASZ radio chart list is available for 1994–2003 (or 2026 yet)."
            )
        else:
            nominal = list(range(TANCDAL_FIRST_YEAR, TANCDAL_LAST_YEAR + 1))
            note = (
                "Only finalist/placed tables (Döntő sections) on Hungarian Wikipedia are "
                "imported; years without an event or published finalist table stay missing."
            )
        source_reports[source] = {
            "label_en": SOURCE_META[source]["label_en"],
            "label_hu": SOURCE_META[source]["label_hu"],
            "nominal_years": nominal,
            "fetched_years": sorted(present),
            "missing_years": _missing_years(requested_years, present, nominal),
            "entry_count": len(rows_by_source[source]),
            "errors": errors[source],
            "note": note,
        }

    all_rows = [row for source in selected_sources for row in rows_by_source[source]]
    years_with_data = sorted({row.chart_year for row in all_rows})
    coverage = {
        "requested_years": requested_years,
        "sources": source_reports,
        "years_with_data": years_with_data,
        "missing_years": sorted(set(requested_years) - set(years_with_data)),
        "entry_count": len(all_rows),
        "note": (
            "Missing years are reported, not filled with synthetic/manual placeholders. "
            "2004–2025 radio charts come from slagerlistak.hu; 1966–1994 finalists come "
            "from Hungarian Wikipedia. No annual MAHASZ radio Top list was found for "
            "1994–2003, and 2026 is not published yet."
        ),
    }
    return {"rows": all_rows, "coverage": coverage}
