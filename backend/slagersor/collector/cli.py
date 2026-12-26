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

from ..config import ROOT_DIR, get_settings
from ..db import configure_engine, get_session_factory, session_scope
from ..models import SCOPES, YEAR_STATUSES, Song
from . import service
from .service import Collector

app = typer.Typer(no_args_is_help=True, add_completion=False)
db_app = typer.Typer(no_args_is_help=True)
app.add_typer(db_app, name="db")
console = Console()

PRESETS_PATH = Path(__file__).with_name("presets.yaml")


def _split_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _load_presets() -> dict[str, Any]:
    data = yaml.safe_load(PRESETS_PATH.read_text(encoding="utf-8")) or {}
    return dict(data.get("presets") or {})


def _run_migrations() -> None:
    from alembic import command
    from alembic.config import Config

    backend_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")


@db_app.command("upgrade")
def db_upgrade() -> None:
    """Create/upgrade the SQLite schema with Alembic, then seed genres."""
    _run_migrations()
    configure_engine()
    with session_scope() as session:
        service.seed_genres(session)
    console.print(f"[green]Database ready:[/] {get_settings().database_url}")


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
    all_songs: bool = typer.Option(False, "--all", help="Select every non-locked song"),
) -> None:
    """Resolve years via MusicBrainz and cross-check Wikidata."""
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
