from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import typer
import yaml
from rich.console import Console
from rich.table import Table
from sqlalchemy import select

from .. import databases, global_store
from ..config import ROOT_DIR, get_settings
from ..db import configure_engine, default_database_url, get_session_factory, run_migrations, session_scope
from ..models import SCOPES, YEAR_STATUSES, Song
from . import chart_import, charts, local_lists, service
from .charts import ChartSourceClient
from .service import Collector

app = typer.Typer(no_args_is_help=True, add_completion=False)
db_app = typer.Typer(no_args_is_help=True)
charts_app = typer.Typer(no_args_is_help=True)
lists_app = typer.Typer(no_args_is_help=True)
global_app = typer.Typer(no_args_is_help=True)
app.add_typer(db_app, name="db")
app.add_typer(charts_app, name="charts")
app.add_typer(lists_app, name="lists")
app.add_typer(global_app, name="global")
console = Console()

PRESETS_PATH = Path(__file__).with_name("presets.yaml")


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _load_presets() -> dict[str, Any]:
    data = yaml.safe_load(PRESETS_PATH.read_text(encoding="utf-8")) or {}
    return dict(data.get("presets") or {})


def _run_migrations(url: str | None = None) -> None:
    run_migrations(url)


def _resolve_cli_database(ctx: typer.Context | None, value: str | None = None) -> str:
    """Resolve --database from the command or global callback option."""
    raw = value
    if raw is None and ctx is not None and isinstance(ctx.obj, dict):
        raw = ctx.obj.get("database")
    if raw is None:
        return default_database_url()
    try:
        return databases.resolve_database(raw)
    except ValueError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc


def _prepare_database(ctx: typer.Context | None, value: str | None = None) -> str:
    url = _resolve_cli_database(ctx, value)
    path = url[len("sqlite:///") :] if url.startswith("sqlite:///") else None
    if path and path != ":memory:":
        Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
    run_migrations(url)
    configure_engine(url)
    with session_scope() as session:
        service.seed_genres(session)
    if ctx is not None:
        ctx.ensure_object(dict)
        ctx.obj["database"] = url
    return url


@app.callback()
def main_callback(
    ctx: typer.Context,
    database: str | None = typer.Option(
        None,
        "--database",
        "-d",
        envvar="SLAGERSOR_DATABASE",
        help="Database name under data/databases/, SQLite path, or URL",
    ),
) -> None:
    """SlágerSor catalog collector CLI."""
    from ..logging_setup import configure_logging

    configure_logging()
    ctx.ensure_object(dict)
    ctx.obj["database"] = database
    if database:
        url = _resolve_cli_database(ctx, database)
        ctx.obj["database"] = url
        configure_engine(url)


@db_app.command("upgrade")
def db_upgrade(
    ctx: typer.Context,
    database: str | None = typer.Option(None, "--database", "-d", help="Override database name/path/URL"),
) -> None:
    """Create/upgrade the SQLite schema with Alembic, then seed genres."""
    url = _prepare_database(ctx, database)
    console.print(f"[green]Database ready:[/] {url}")


@db_app.command("list")
def db_list() -> None:
    """List known databases and show the active selection."""
    payload = databases.databases_payload()
    table = Table(title=f"Databases ({payload['directory']})")
    table.add_column("Active")
    table.add_column("Name")
    table.add_column("Songs", justify="right")
    table.add_column("Charts", justify="right")
    table.add_column("Path")
    for item in payload["items"]:
        table.add_row(
            "*" if item.get("active") else "",
            item["name"],
            str(item.get("song_count") if item.get("song_count") is not None else "—"),
            str(item.get("chart_entry_count") if item.get("chart_entry_count") is not None else "—"),
            item.get("path") or item["url"],
        )
    console.print(table)


@db_app.command("use")
def db_use(
    name: str = typer.Argument(..., help="Database name, path or URL"),
    migrate: bool = typer.Option(True, help="Run migrations on the selected database"),
) -> None:
    """Select the active database for the web console and CLI."""
    try:
        info = databases.activate_database(name, migrate=migrate)
    except ValueError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc
    console.print(f"[green]Active database:[/] {info['name']} ({info['url']})")


CHART_SOURCE_ALIASES = {
    "all": list(charts.CHART_SOURCES),
    "radio": [charts.SLAGERLISTAK_SOURCE],
    "slagerlistak": [charts.SLAGERLISTAK_SOURCE],
    "tancdal": [charts.TANCDAL_SOURCE],
    "tanckdal": [charts.TANCDAL_SOURCE],
    "wikipedia": [charts.TANCDAL_SOURCE],
}


def _parse_chart_sources(value: str | None) -> list[str]:
    if not value or not value.strip() or value.strip().lower() == "all":
        return list(charts.CHART_SOURCES)
    selected: list[str] = []
    for part in value.split(","):
        token = part.strip().lower()
        if not token:
            continue
        if token in CHART_SOURCE_ALIASES:
            selected.extend(CHART_SOURCE_ALIASES[token])
        elif token in charts.CHART_SOURCES:
            selected.append(token)
        else:
            console.print(f"[red]Unknown chart source:[/] {part}")
            raise typer.Exit(1)
    if not selected:
        console.print("[red]No chart sources selected.[/]")
        raise typer.Exit(1)
    return list(dict.fromkeys(selected))


def _parse_years(value: str | None) -> list[int]:
    if not value or not value.strip():
        return list(range(charts.CHART_MIN_YEAR, charts.CHART_MAX_YEAR + 1))
    years: set[int] = set()
    for part in value.split(","):
        token = part.strip()
        if not token:
            continue
        try:
            if "-" in token:
                start_text, end_text = token.split("-", 1)
                start, end = int(start_text), int(end_text)
                if start > end:
                    start, end = end, start
                for year in range(start, end + 1):
                    if year < charts.CHART_MIN_YEAR or year > charts.CHART_MAX_YEAR:
                        raise ValueError
                    years.add(year)
            else:
                year = int(token)
                if year < charts.CHART_MIN_YEAR or year > charts.CHART_MAX_YEAR:
                    raise ValueError
                years.add(year)
        except ValueError as exc:
            console.print(
                f"[red]Invalid year/range:[/] {token} (use {charts.CHART_MIN_YEAR}–{charts.CHART_MAX_YEAR})"
            )
            raise typer.Exit(1) from exc
    if not years:
        console.print("[red]No years selected.[/]")
        raise typer.Exit(1)
    return sorted(years)


def _print_coverage(coverage: dict[str, Any]) -> None:
    table = Table(title="Chart coverage")
    table.add_column("Source")
    table.add_column("Fetched years")
    table.add_column("Missing years")
    table.add_column("Entries", justify="right")
    for source, info in coverage["sources"].items():
        fetched = _compact_years(info.get("fetched_years") or [])
        missing = _compact_years(info.get("missing_years") or [])
        table.add_row(source, fetched or "—", missing or "—", str(info.get("entry_count", 0)))
        for error in info.get("errors") or []:
            console.print(f"  [yellow]{source} error:[/] {error}")
    console.print(table)
    missing_all = coverage.get("missing_years") or []
    console.print(
        f"[yellow]Missing years:[/] {_compact_years(missing_all) or 'none'}\n"
        f"{coverage.get('note', '')}"
    )


def _compact_years(years: list[int]) -> str:
    years = sorted({int(year) for year in years})
    if not years:
        return ""
    ranges: list[str] = []
    start = prev = years[0]
    for year in years[1:]:
        if year == prev + 1:
            prev = year
            continue
        ranges.append(f"{start}-{prev}" if start != prev else str(start))
        start = prev = year
    ranges.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(ranges)


@charts_app.command("scrape")
def charts_scrape_cmd(
    source: str = typer.Option("all", "--source", "-s", help="all, radio, tancdal or comma-separated"),
    years: str | None = typer.Option(None, "--years", "-y", help="e.g. 2004-2025 or 1966,1977,2024"),
    refresh: bool = typer.Option(False, help="Bypass HTTP cache"),
    json_out: bool = typer.Option(False, "--json", help="Print JSON result instead of tables"),
) -> None:
    """Scrape chart sources and report coverage/missing years (no database writes)."""
    sources = _parse_chart_sources(source)
    selected_years = _parse_years(years)
    with ChartSourceClient() as client:
        result = charts.scrape_charts(
            client,
            sources=sources,
            years=selected_years,
            refresh=refresh,
            progress=lambda done, total, message: console.print(
                f"  [{done}/{total}] {message}", highlight=False
            ),
        )
    if json_out:
        payload = {
            "coverage": result["coverage"],
            "entry_count": len(result["rows"]),
            "rows": [row.as_dict() for row in result["rows"]],
        }
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    else:
        _print_coverage(result["coverage"])
        console.print(f"[green]Scraped rows:[/] {len(result['rows'])} (dry run, not imported)")


@charts_app.command("import")
def charts_import_cmd(
    ctx: typer.Context,
    source: str = typer.Option("all", "--source", "-s", help="all, radio, tancdal or comma-separated"),
    years: str | None = typer.Option(None, "--years", "-y", help="e.g. 2004-2025 or 1966,1977,2024"),
    scope: str = typer.Option("hu", help="Scope for new songs: hu or intl"),
    genres: str = typer.Option(
        ",".join(chart_import.DEFAULT_CHART_GENRES),
        help="Comma-separated default genres for new songs",
    ),
    refresh: bool = typer.Option(False, help="Bypass HTTP cache"),
    retry_missing: bool = typer.Option(
        True,
        "--retry-missing/--no-retry-missing",
        help="Retry Deezer matching for entries that still lack a preview track",
    ),
    database: str | None = typer.Option(None, "--database", "-d", help="Override database name/path/URL"),
) -> None:
    """Scrape charts and import them idempotently through the catalog pipeline."""
    url = _prepare_database(ctx, database)
    sources = _parse_chart_sources(source)
    selected_years = _parse_years(years)
    console.print(f"Database: [bold]{url}[/]")
    with ChartSourceClient() as source_client:
        try:
            scraped = charts.scrape_charts(
                source_client,
                sources=sources,
                years=selected_years,
                refresh=refresh,
                progress=lambda done, total, message: console.print(
                    f"  scrape [{done}/{total}] {message}", highlight=False
                ),
            )
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]Chart scrape failed:[/] {exc}")
            raise typer.Exit(1) from exc
    coverage = scraped["coverage"]
    _print_coverage(coverage)
    rows = scraped["rows"]
    if not rows:
        console.print("[yellow]No chart rows scraped; nothing imported.[/]")
        return
    summary: dict[str, Any]
    with Collector() as collector, session_scope() as session:
        summary = chart_import.import_chart_rows(
            session,
            collector,
            rows,
            scope=scope,
            genres=_split_list(genres),
            retry_missing=retry_missing,
            refresh=refresh,
            database_name=databases._default_name(url, get_settings()),
            progress=lambda done, total, message: (
                console.print(f"  import {message}", highlight=False)
                if done == total or done % 25 == 0
                else None
            ),
        )
    console.print(f"[green]{summary['message']}[/]")
    for warning in summary.get("warnings") or []:
        console.print(f"  [yellow]warning:[/] {warning}")
    console.print(
        "Next: run `slagersor-collect enrich` (or the console Verify card) to resolve years "
        "via MusicBrainz/Wikidata from the attached Deezer tracks."
    )


# ---------------------------------------------------------------------------
# Local list files + global song database


def _database_label(url: str) -> str:
    return databases._default_name(url, get_settings())


def _render_local_file_report(file_report: dict[str, Any]) -> None:
    report = file_report.get("report") or {}
    summary = file_report.get("import") or {}
    console.print(
        f"[bold]{file_report.get('filename')}[/] ({file_report.get('kind')}, "
        f"scope={file_report.get('scope')}): "
        f"read {report.get('rows_read', 0)}, valid {report.get('valid_rows', 0)}, "
        f"invalid {report.get('invalid_rows', 0)}, "
        f"duplicates merged {report.get('duplicates_removed', 0)}"
    )
    if report.get("rejected"):
        console.print(f"  [red]Rejected:[/] {report.get('reason')}")
    if report.get("conflicting_songs"):
        console.print(
            f"  [yellow]Conflicting years:[/] {report['conflicting_songs']} songs "
            "(all years kept as chart entries)"
        )
    coverage = report.get("coverage") or {}
    for source, info in (coverage.get("sources") or {}).items():
        missing = _compact_years(info.get("missing_years") or [])
        console.print(
            f"  {source}: {info.get('entry_count', 0)} entries, "
            f"years {_compact_years(info.get('fetched_years') or []) or '—'}, "
            f"missing {missing or 'none'}"
        )
    for error in coverage.get("errors") or []:
        console.print(f"  [yellow]{error}[/]")
    for example in (report.get("invalid_examples") or [])[:3]:
        console.print(f"  [dim]invalid example: {example}[/]")
    if summary.get("entries_total"):
        console.print(f"  import: {summary.get('message')}")
    for warning in (summary.get("warnings") or [])[:5]:
        console.print(f"  [yellow]warning:[/] {warning}")


@lists_app.command("files")
def lists_files_cmd() -> None:
    """List local chart/list files recognised in the repository root."""
    table = Table(title=f"Local list files ({ROOT_DIR})")
    table.add_column("Key")
    table.add_column("Filename")
    table.add_column("Exists")
    table.add_column("Bytes", justify="right")
    for spec in local_lists.available_local_files():
        table.add_row(
            spec["key"],
            spec["filename"],
            "yes" if spec["exists"] else "no",
            str(spec["size_bytes"]),
        )
    console.print(table)


@lists_app.command("import")
def lists_import_cmd(
    ctx: typer.Context,
    files: list[str] | None = typer.Argument(
        None, help="Local files or keys (billboard, de, uk, hungarian); default: all existing"
    ),
    scope: str | None = typer.Option(None, help="Override scope: hu or intl (default per file)"),
    genres: str = typer.Option(
        ",".join(chart_import.DEFAULT_CHART_GENRES),
        help="Comma-separated default genres for new songs",
    ),
    refresh: bool = typer.Option(False, help="Bypass HTTP/global cache"),
    retry_missing: bool = typer.Option(
        True,
        "--retry-missing/--no-retry-missing",
        help="Retry Deezer matching for entries that still lack a preview track",
    ),
    enrich: bool = typer.Option(
        False, "--enrich/--no-enrich", help="Run MusicBrainz/Wikidata enrichment after import"
    ),
    database: str | None = typer.Option(None, "--database", "-d", help="Override database name/path/URL"),
) -> None:
    """Import local JSON/TXT chart lists idempotently and enrich through the pipeline."""
    url = _prepare_database(ctx, database)
    paths: list[Path] = []
    if files:
        for value in files:
            try:
                paths.append(local_lists.resolve_local_file(value, allow_path=True))
            except ValueError as exc:
                console.print(f"[red]{exc}[/]")
                raise typer.Exit(1) from exc
    else:
        for spec in local_lists.available_local_files():
            if spec["exists"]:
                paths.append(Path(spec["path"]))
    if not paths:
        console.print("[red]No local list files found.[/]")
        raise typer.Exit(1)
    console.print(f"Database: [bold]{url}[/]")
    with Collector() as collector, session_scope() as session:
        result = local_lists.import_local_lists(
            session,
            collector,
            paths,
            scope=scope,
            genres=_split_list(genres),
            refresh=refresh,
            retry_missing=retry_missing,
            enrich=enrich,
            database_name=_database_label(url),
            progress=lambda done, total, message: console.print(
                f"  [{done}/{total}] {message}", highlight=False
            ),
        )
    for file_report in result["files"]:
        _render_local_file_report(file_report)
    if result.get("enrich"):
        enrichment = result["enrich"]
        console.print(
            f"[green]Enrichment:[/] processed {enrichment['processed']} songs "
            + ", ".join(
                f"{key}={value}" for key, value in sorted(enrichment["summary"].items())
            )
        )
        for warning in (enrichment.get("warnings") or [])[:10]:
            console.print(f"  [yellow]warning:[/] {warning}")
    console.print(f"[green]{result['message']}[/]")


@global_app.command("stats")
def global_stats_cmd() -> None:
    """Show the shared global song database summary."""
    payload = global_store.stats()
    table = Table(title=f"Global song database ({payload['path']})")
    table.add_column("Metric")
    table.add_column("Value")
    for key in ("total_songs", "enriched_songs", "songs_with_deezer"):
        table.add_row(key, str(payload.get(key, 0)))
    table.add_row("statuses", json.dumps(payload.get("statuses") or {}, ensure_ascii=False))
    table.add_row("keys", json.dumps(payload.get("key_counts") or {}, ensure_ascii=False))
    console.print(table)
    if payload.get("sources"):
        source_table = Table(title="Sources per database")
        source_table.add_column("Database")
        source_table.add_column("Chart source")
        source_table.add_column("Songs", justify="right")
        for item in payload["sources"]:
            source_table.add_row(
                item["database"],
                item.get("chart_source") or "—",
                str(item["songs"]),
            )
        console.print(source_table)


@global_app.command("sync")
def global_sync_cmd(
    ctx: typer.Context,
    database: str | None = typer.Option(None, "--database", "-d", help="Override database name/path/URL"),
) -> None:
    """Register every song of a local database in the global song database."""
    url = _prepare_database(ctx, database)
    label = _database_label(url)
    with session_scope() as session:
        songs = list(session.scalars(select(Song).order_by(Song.id)).all())
        result = global_store.record_many_songs(session, songs, database=label)
    console.print(
        f"[green]Global sync:[/] {result['recorded']} songs from [bold]{label}[/]"
        + (f", {result['failed']} failed" if result["failed"] else "")
    )


@global_app.command("check")
def global_check_cmd(
    ctx: typer.Context,
    database: str | None = typer.Option(None, "--database", "-d", help="Override database name/path/URL"),
) -> None:
    """Check local duplicates and global-DB coverage for a database (no network)."""
    url = _prepare_database(ctx, database)
    label = _database_label(url)
    with session_scope() as session:
        report = global_store.check_database(session, database=label)
    table = Table(title=f"Local check: {report['database']} against global song DB")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    for key in (
        "local_songs",
        "unique_song_keys",
        "matched_global",
        "missing_from_global",
        "global_enriched_matches",
        "local_duplicate_groups",
        "chart_entries",
    ):
        table.add_row(key, str(report.get(key, 0)))
    console.print(table)
    if report.get("chart_sources"):
        console.print(
            "Chart sources: "
            + ", ".join(
                f"{source}={count}" for source, count in sorted(report["chart_sources"].items())
            )
        )
    if report.get("local_duplicates"):
        dup_table = Table(title="Local duplicate songs")
        dup_table.add_column("Key")
        dup_table.add_column("Song IDs")
        dup_table.add_column("Labels")
        for group in report["local_duplicates"]:
            dup_table.add_row(
                group["key"],
                ", ".join(str(item) for item in group["song_ids"]),
                " | ".join(group["labels"]),
            )
        console.print(dup_table)
    if report.get("missing_from_global"):
        console.print(
            f"[yellow]Missing from global DB:[/] {report['missing_from_global']} "
            "(run `slagersor-collect global sync` to register existing local songs)"
        )
        for item in report.get("missing_examples") or []:
            console.print(
                f"  {item['song_id']}: {item['artist']} — {item['title']} "
                f"(deezer={item.get('deezer_id')})"
            )
    console.print(f"[green]Global check written:[/] {label}")


@app.command("import-legacy")
def import_legacy(
    source: Path | None = typer.Argument(
        None, help="Legacy JSON/YAML file (defaults to repo hungarian_songs.json)"
    ),
    scope: str = typer.Option("hu", help="Scope: hu or intl"),
    genres: str = typer.Option("", help="Comma-separated default genres"),
) -> None:
    """Import prototype candidate lists as unverified rows (no years trusted)."""
    path = source or (ROOT_DIR / "hungarian_songs.json")
    if not path.exists():
        console.print(f"[red]Legacy file not found:[/] {path}")
        raise typer.Exit(1)
    with session_scope() as session:
        result = service.import_legacy(
            session, path, scope=scope, genres=_split_list(genres)
        )
    console.print(
        f"[green]Imported legacy catalog:[/] songs={result['added_songs']}, "
        f"extra_tracks={result['added_tracks']}, skipped={result['skipped']}"
    )


@app.command("discover")
def discover_cmd(
    mode: str | None = typer.Option(
        None, help="tracks | playlist | playlist_id | artist (inferred when omitted)"
    ),
    query: str | None = typer.Option(None, help="Free-text search query"),
    artist: str | None = typer.Option(None, help="Artist/band name"),
    track: str | None = typer.Option(None, help="Track title keywords"),
    playlist: str | None = typer.Option(None, help="Playlist name or query"),
    playlist_id: str | None = typer.Option(None, help="Deezer playlist ID or URL"),
    scope: str = typer.Option("hu", help="Scope: hu or intl"),
    genres: str = typer.Option("", help="Comma-separated genres for new songs"),
    limit: int = typer.Option(25, help="Max tracks (per playlist in playlist mode)"),
    max_playlists: int = typer.Option(1, help="Playlists to import in playlist mode"),
    refresh: bool = typer.Option(False, help="Bypass HTTP cache"),
    preset: list[str] = typer.Option([], help="Run curated preset(s); repeatable"),
) -> None:
    """Search Deezer and add candidates to the catalog."""
    inferred = mode
    if inferred is None:
        if playlist_id:
            inferred = "playlist_id"
        elif playlist:
            inferred = "playlist"
        elif artist and not query and not track:
            inferred = "artist"
        else:
            inferred = "tracks"

    if preset:
        presets = _load_presets()
        with Collector() as collector:
            for preset_name in preset:
                if preset_name not in presets:
                    console.print(
                        f"[red]Unknown preset:[/] {preset_name}. "
                        f"Available: {', '.join(sorted(presets))}"
                    )
                    raise typer.Exit(1)
                cfg = presets[preset_name]
                preset_genres = cfg.get("genres") or []
                for playlist_query in cfg.get("playlist_queries") or []:
                    with session_scope() as session:
                        summary = service.discover(
                            session,
                            collector,
                            mode="playlist",
                            playlist=playlist_query,
                            scope=cfg.get("scope", "hu"),
                            genres=preset_genres,
                            limit=int(cfg.get("max_tracks_per_playlist") or 25),
                            max_playlists=int(cfg.get("max_playlists_per_query") or 1),
                            actor="cli",
                            refresh=refresh,
                            progress=lambda done, total, msg: console.print(
                                f"  {msg}", highlight=False
                            ),
                        )
                    console.print(
                        f"[green]{preset_name}[/] / {playlist_query!r}: {summary['message']}"
                    )
        return

    with Collector() as collector:
        with session_scope() as session:
            summary = service.discover(
                session,
                collector,
                mode=inferred,
                query=query,
                artist=artist,
                track=track,
                playlist=playlist,
                playlist_id=playlist_id,
                scope=scope,
                genres=_split_list(genres),
                limit=limit,
                max_playlists=max_playlists,
                actor="cli",
                refresh=refresh,
                progress=lambda done, total, msg: console.print(f"  {msg}", highlight=False),
            )
    console.print(f"[green]Discovery finished:[/] {summary['message']}")


@app.command("enrich")
def enrich_cmd(
    song_id: list[int] | None = typer.Option(None, "--song-id", help="Specific song id"),
    limit: int | None = typer.Option(None, help="Max songs to process"),
    status: str = typer.Option("unverified,disputed", help="Comma-separated statuses"),
    refresh: bool = typer.Option(False, help="Bypass HTTP cache"),
    no_wikidata: bool = typer.Option(False, help="Skip Wikidata cross-check"),
    no_discogs: bool = typer.Option(
        False, help="Skip the Discogs cross-check (needs DISCOGS_PAT; on by default)"
    ),
    all_songs: bool = typer.Option(False, "--all", help="Select every non-locked song"),
) -> None:
    """Resolve years via MusicBrainz; cross-check Wikidata and Discogs."""
    statuses = [s.strip() for s in status.split(",") if s.strip()]
    with session_scope() as session:
        stmt = select(Song.id).order_by(Song.id)
        if song_id:
            stmt = stmt.where(Song.id.in_(song_id))
        elif not all_songs:
            stmt = stmt.where(Song.year_status.in_(statuses))
        stmt = stmt.where(Song.year_locked.is_(False))
        if limit:
            stmt = stmt.limit(limit)
        ids = list(session.scalars(stmt).all())
    if not ids:
        console.print("No songs matched.")
        return

    with Collector() as collector:
        results: list[dict[str, Any]] = []
        for index, sid in enumerate(ids, start=1):
            try:
                with session_scope() as session:
                    song = session.get(Song, sid)
                    if song is None:
                        continue
                    result = service.enrich_song(
                        session,
                        collector,
                        song,
                        refresh=refresh,
                        cross_check_wikidata=not no_wikidata,
                        cross_check_discogs=not no_discogs,
                    )
                    results.append(result)
                    label = f"{song.artist} — {song.title}"
                console.print(
                    f"[{index}/{len(ids)}] {sid} {result.get('status')} "
                    f"{result.get('year', '')} · {label}"
                    + (f" · {result.get('note')}" if result.get("note") else "")
                )
                for warning in result.get("warnings") or []:
                    console.print(f"    [yellow]warning:[/] {warning}")
            except Exception as exc:  # noqa: BLE001 - keep batch running
                console.print(f"[{index}/{len(ids)}] {sid} [red]error:[/] {exc}")
    summary: dict[str, int] = {}
    for result in results:
        key = str(result.get("status") or "error")
        summary[key] = summary.get(key, 0) + 1
    console.print("Summary: " + ", ".join(f"{k}={v}" for k, v in sorted(summary.items())))


@app.command("verify")
def verify_cmd(
    song_id: list[int] | None = typer.Option(None, "--song-id", help="Specific song id"),
    limit: int | None = typer.Option(None, help="Max songs to process"),
) -> None:
    """Recompute status/year from existing evidence (no network)."""
    with session_scope() as session:
        stmt = select(Song).order_by(Song.id)
        if song_id:
            stmt = stmt.where(Song.id.in_(song_id))
        if limit:
            stmt = stmt.limit(limit)
        songs = list(session.scalars(stmt).all())
        changed = 0
        for song in songs:
            if song.year_locked:
                continue
            before = song.year_status
            service.recompute_song_status(session, song)
            if song.year_status != before:
                changed += 1
        session.flush()
    console.print(f"Verified {len(songs)} songs; status changed for {changed}.")


@app.command("check-audio")
def check_audio_cmd(
    song_id: list[int] | None = typer.Option(None, "--song-id", help="Specific song id"),
    limit: int | None = typer.Option(None, help="Max songs to check"),
) -> None:
    """Check that 30 s Deezer previews are reachable (ranged GET)."""
    with session_scope() as session:
        stmt = select(Song.id).order_by(Song.id)
        if song_id:
            stmt = stmt.where(Song.id.in_(song_id))
        if limit:
            stmt = stmt.limit(limit)
        ids = list(session.scalars(stmt).all())
    ok_count = 0
    bad: list[str] = []
    with Collector() as collector:
        for index, sid in enumerate(ids, start=1):
            with session_scope() as session:
                song = session.get(Song, sid)
                if song is None:
                    continue
                try:
                    ok, detail = service.check_audio(session, collector, sid)
                except Exception as exc:  # noqa: BLE001
                    ok, detail = False, str(exc)
                if ok:
                    ok_count += 1
                else:
                    bad.append(f"{sid} {song.artist} — {song.title}: {detail}")
                console.print(
                    f"[{index}/{len(ids)}] {sid} {'OK' if ok else 'FAIL'} · "
                    f"{song.artist} — {song.title}"
                )
    console.print(f"Preview check: {ok_count} OK, {len(bad)} failed")
    for line in bad[:20]:
        console.print(f"  [red]{line}[/]")


@app.command("report")
def report_cmd() -> None:
    """Show catalog counts by status, scope and preview state."""
    with session_scope() as session:
        counts = service.catalog_counts(session)
        table = Table(title="Catalog summary")
        table.add_column("Metric")
        table.add_column("Count", justify="right")
        for key in ("total", "playable", *YEAR_STATUSES, "locked"):
            table.add_row(key, str(counts.get(key, 0)))
        for scope in SCOPES:
            table.add_row(f"scope {scope}", str(counts.get(f"scope_{scope}", 0)))
        missing_preview = session.scalar(
            select(service.func.count(Song.id)).where(
                ~Song.external_tracks.any(
                    service.ExternalTrack.is_preferred.is_(True)
                    & service.ExternalTrack.preview_url.is_not(None)
                )
            )
        )
        table.add_row("missing preview", str(missing_preview or 0))
        console.print(table)


@app.command("list")
def list_cmd(
    status: str | None = typer.Option(None, help="Filter by year status"),
    scope: str | None = typer.Option(None, help="Filter by scope"),
    q: str | None = typer.Option(None, help="Search title/artist"),
    limit: int = typer.Option(30, help="Max rows"),
) -> None:
    """List catalog songs."""
    with session_scope() as session:
        stmt = select(Song).order_by(Song.id).limit(limit)
        if status:
            stmt = stmt.where(Song.year_status == status)
        if scope:
            stmt = stmt.where(Song.scope == scope)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(Song.title.ilike(like) | Song.artist.ilike(like))
        songs = list(session.scalars(stmt).all())
        table = Table(title=f"Songs ({len(songs)})")
        table.add_column("ID", justify="right")
        table.add_column("Artist")
        table.add_column("Title")
        table.add_column("Year")
        table.add_column("Status")
        table.add_column("Scope")
        for song in songs:
            table.add_row(
                str(song.id),
                song.artist,
                song.title,
                str(song.year or ""),
                song.year_status,
                song.scope,
            )
        console.print(table)


@app.command("show")
def show_cmd(song_id: int) -> None:
    """Show song detail, external tracks and evidence."""
    with session_scope() as session:
        song = session.get(Song, song_id)
        if song is None:
            console.print(f"[red]Song {song_id} not found[/]")
            raise typer.Exit(1)
        console.print(
            f"[bold]{song.artist} — {song.title}[/] (id={song.id}, scope={song.scope}, "
            f"status={song.year_status}, year={song.year}, locked={song.year_locked}, active={song.active})"
        )
        if song.status_note:
            console.print(f"Note: {song.status_note}")
        console.print("Genres: " + (", ".join(g.slug for g in song.genres) or "—"))
        tracks = Table(title="External tracks")
        tracks.add_column("Provider")
        tracks.add_column("ID")
        tracks.add_column("Title")
        tracks.add_column("Album")
        tracks.add_column("Release date (hint)")
        tracks.add_column("Pref")
        tracks.add_column("Preview")
        for track in song.external_tracks:
            tracks.add_row(
                track.provider,
                track.external_id,
                track.title,
                track.album or "",
                track.release_date or "",
                "yes" if track.is_preferred else "",
                (track.preview_url or "")[:80],
            )
        console.print(tracks)
        evidence = Table(title="Year evidence")
        evidence.add_column("Source")
        evidence.add_column("External ID")
        evidence.add_column("Year")
        evidence.add_column("Date")
        evidence.add_column("Score")
        evidence.add_column("Detail")
        for item in song.evidence:
            evidence.add_row(
                item.source,
                item.external_id,
                str(item.proposed_year or ""),
                item.proposed_date or "",
                f"{item.match_score:.3f}" if item.match_score is not None else "",
                item.detail or "",
            )
        console.print(evidence)


@app.command("set-year")
def set_year_cmd(
    song_id: int,
    year: int,
    status: str = typer.Option("verified", help="verified | corroborated | disputed"),
    date: str | None = typer.Option(None, help="Optional YYYY[-MM[-DD]]"),
    note: str = typer.Option(..., help="Required reason/evidence note"),
    source_url: str | None = typer.Option(None, help="Evidence URL"),
) -> None:
    """Manually set and lock a song's gameplay year."""
    with session_scope() as session:
        try:
            service.update_song(
                session,
                song_id,
                {
                    "year": year,
                    "year_status": status,
                    "year_date": date,
                    "source_url": source_url,
                    "note": note,
                },
                actor="cli",
                note=note,
            )
        except (KeyError, ValueError) as exc:
            console.print(f"[red]{exc}[/]")
            raise typer.Exit(1) from exc
    console.print(f"[green]Song {song_id} updated:[/] year={year}, status={status}, locked")


@app.command("set-status")
def set_status_cmd(
    song_id: int,
    status: str,
    note: str = typer.Option(..., help="Required reason note"),
) -> None:
    """Manually set a song status (unverified/disputed/rejected/verified/corroborated)."""
    with session_scope() as session:
        try:
            service.update_song(
                session, song_id, {"year_status": status, "note": note}, actor="cli", note=note
            )
        except (KeyError, ValueError) as exc:
            console.print(f"[red]{exc}[/]")
            raise typer.Exit(1) from exc
    console.print(f"[green]Song {song_id} status set to {status}.[/]")


@app.command("set-tags")
def set_tags_cmd(
    song_id: int,
    title: str | None = typer.Option(None),
    artist: str | None = typer.Option(None),
    scope: str | None = typer.Option(None),
    genres: str | None = typer.Option(None, help="Comma-separated genre slugs (replaces)"),
    active: bool | None = typer.Option(None, "--active/--inactive"),
    note: str | None = typer.Option(None),
) -> None:
    """Edit catalog organization fields (does not lock the year)."""
    payload: dict[str, Any] = {}
    if title is not None:
        payload["title"] = title
    if artist is not None:
        payload["artist"] = artist
    if scope is not None:
        payload["scope"] = scope
    if genres is not None:
        payload["genres"] = _split_list(genres)
    if active is not None:
        payload["active"] = active
    if not payload:
        console.print("[yellow]Nothing to update.[/]")
        raise typer.Exit(1)
    with session_scope() as session:
        try:
            service.update_song(session, song_id, payload, actor="cli", note=note)
        except (KeyError, ValueError) as exc:
            console.print(f"[red]{exc}[/]")
            raise typer.Exit(1) from exc
    console.print(f"[green]Song {song_id} tags updated.[/]")


@app.command("unlock")
def unlock_cmd(song_id: int) -> None:
    """Clear a manual year lock and re-resolve from evidence."""
    with session_scope() as session:
        try:
            song = service.unlock_song(session, song_id, actor="cli")
        except KeyError as exc:
            console.print(f"[red]{exc}[/]")
            raise typer.Exit(1) from exc
        console.print(
            f"[green]Song {song_id} unlocked:[/] status={song.year_status}, year={song.year}"
        )


@app.command("export")
def export_cmd(
    format: str = typer.Option("csv", help="csv or json"),
    out: Path | None = typer.Option(None, help="Output file (default stdout)"),
) -> None:
    """Export catalog data for review/backup."""
    with session_scope() as session:
        if format == "csv":
            content = service.export_songs_csv(session)
        elif format == "json":
            rows = []
            for song in session.scalars(select(Song).order_by(Song.id)).all():
                track = song.preferred_track
                rows.append(
                    {
                        "id": song.id,
                        "title": song.title,
                        "artist": song.artist,
                        "year": song.year,
                        "year_status": song.year_status,
                        "scope": song.scope,
                        "genres": sorted(g.slug for g in song.genres),
                        "deezer_id": track.external_id if track else None,
                        "preview_url": track.preview_url if track else None,
                    }
                )
            content = json.dumps(rows, ensure_ascii=False, indent=2)
        else:
            console.print("[red]Format must be csv or json[/]")
            raise typer.Exit(1)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8")
        console.print(f"[green]Exported to[/] {out}")
    else:
        sys.stdout.write(content)


if __name__ == "__main__":
    app()
