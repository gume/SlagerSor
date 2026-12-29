from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def db_env(tmp_path, monkeypatch):
    """Isolated SQLite database + test settings (no network, no rate-limit waits)."""
    from slagersor import config, db, models  # noqa: F401
    from slagersor.collector import service

    url = f"sqlite:///{tmp_path / 'test.db'}"
    # Never inherit a persisted console selection from the developer's real DB.
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "active_database.json").unlink(missing_ok=True)
    monkeypatch.setenv("SLAGERSOR_DATABASE_URL", url)
    monkeypatch.setenv("SLAGERSOR_DATA_DIR", str(data_dir))
    monkeypatch.setenv("SLAGERSOR_DEEZER_MIN_INTERVAL_S", "0")
    monkeypatch.setenv("SLAGERSOR_MUSICBRAINZ_MIN_INTERVAL_S", "0")
    monkeypatch.setenv("SLAGERSOR_WIKIDATA_MIN_INTERVAL_S", "0")
    monkeypatch.setenv("SLAGERSOR_HTTP_MAX_RETRIES", "0")

    from slagersor import game

    config.reset_settings()
    db.reset_engine()
    game.reset_for_tests()
    # Tests must never reach the real providers (Discogs/LLM use .env tokens).
    from slagersor.collector import discogs, llm

    discogs.find = lambda *a, **k: None  # type: ignore[assignment]
    discogs.has_token = lambda settings=None: False  # type: ignore[assignment]
    llm.is_configured = lambda settings=None: False  # type: ignore[assignment]
    db.run_migrations(url)
    db.configure_engine(url)
    with db.session_scope() as session:
        service.seed_genres(session)

    yield url

    db.reset_engine()
    config.reset_settings()


@pytest.fixture()
def client(db_env):
    from fastapi.testclient import TestClient

    from slagersor.server.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def session(db_env):
    from slagersor.db import session_scope

    with session_scope() as db_session:
        yield db_session


# ---------------------------------------------------------------------------
# Test doubles for provider clients


class FakeDeezer:
    def __init__(
        self,
        *,
        search_track_ids: list[int] | None = None,
        tracks: dict[str, dict] | None = None,
        playlists: list[dict] | None = None,
        playlist_id: str = "900",
        playlist_track_ids: list[int] | None = None,
        artists: list[dict] | None = None,
        artist_track_ids: list[int] | None = None,
    ):
        self.search_track_ids = search_track_ids or []
        self.tracks = tracks or {}
        self.playlists = playlists or []
        self.playlist_id = playlist_id
        self.playlist_track_ids = playlist_track_ids or []
        self.artists = artists or []
        self.artist_track_ids = artist_track_ids or []

    def search_tracks(self, query: str, *, limit: int = 25, index: int = 0):
        return [{"id": tid} for tid in self.search_track_ids[:limit]]

    def search_playlists(self, query: str, *, limit: int = 5):
        return list(self.playlists[:limit])

    def playlist(self, playlist_id, *, refresh: bool = False):
        return {"id": playlist_id, "title": "Fake Playlist"}

    def playlist_tracks(self, playlist_id, *, limit: int = 25, refresh: bool = False):
        return [{"id": tid} for tid in self.playlist_track_ids[:limit]]

    def search_artists(self, query: str, *, limit: int = 5):
        return list(self.artists[:limit])

    def artist_top_tracks(self, artist_id, *, limit: int = 25):
        return [{"id": tid} for tid in self.artist_track_ids[:limit]]

    def track(self, track_id, *, refresh: bool = False, fresh_preview: bool = False):
        return dict(self.tracks[str(track_id)])

    def close(self):
        pass


@pytest.fixture(autouse=True)
def _isolated_providers(monkeypatch):
    """Tests never reach Discogs: its client runs for real when a token is set.

    Tests that exercise the Discogs cross-check install their own fake.
    """
    from slagersor.collector import discogs as discogs_module

    monkeypatch.setattr(discogs_module, "has_token", lambda settings=None: False)
    monkeypatch.setattr(discogs_module, "find", lambda *args, **kwargs: None)


class FakeMusicBrainz:
    def __init__(
        self,
        *,
        isrc_results: list[dict] | None = None,
        search_results: list[dict] | None = None,
        lookups: dict[str, dict] | None = None,
    ):
        self.isrc_results = isrc_results or []
        self.search_results = search_results or []
        self.lookups = lookups or {}
        self.calls: list[tuple] = []

    def search_by_isrc(self, isrc: str, *, limit: int = 5, refresh: bool = False):
        self.calls.append(("isrc", isrc))
        return list(self.isrc_results)

    def search_recordings(self, title: str, artist: str, *, limit: int = 15, refresh: bool = False):
        self.calls.append(("search", title, artist))
        return list(self.search_results)

    def lookup_recording(self, mbid: str, *, refresh: bool = False):
        self.calls.append(("lookup", mbid))
        if mbid not in self.lookups:
            from slagersor.collector.http import ProviderError

            raise ProviderError(f"Missing lookup fixture for {mbid}")
        return dict(self.lookups[mbid])

    def close(self):
        pass


class FakeWikidata:
    def __init__(self, dates=None):
        self.dates = dates or []
        self.calls = []

    def dates_for_mbids(self, recording_mbid, release_group_mbid, *, refresh: bool = False):
        self.calls.append((recording_mbid, release_group_mbid))
        return list(self.dates)

    def close(self):
        pass


class FakeAudio:
    def __init__(self, result: tuple[bool, str] = (True, "audio/mpeg")):
        self.result = result
        self.urls: list[str] = []

    def check_audio(self, url: str):
        self.urls.append(url)
        return self.result

    def close(self):
        pass


class FakeCollector:
    """Collector-compatible context manager for service/job tests."""

    def __init__(self, deezer=None, musicbrainz=None, wikidata=None, audio=None):
        self.deezer = deezer or FakeDeezer()
        self.musicbrainz = musicbrainz or FakeMusicBrainz()
        self.wikidata = wikidata or FakeWikidata()
        self.audio = audio or FakeAudio()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def close(self):
        pass


def make_deezer_detail(
    *,
    track_id: int,
    title: str,
    artist: str,
    release_date: str | None = None,
    duration_s: int = 354,
    isrc: str | None = None,
    preview: str | None = None,
    album: str | None = "Test Album",
) -> dict:
    from slagersor.collector.deezer import map_deezer_track

    detail = {
        "id": track_id,
        "title": title,
        "duration": duration_s,
        "rank": 100,
        "bpm": 120,
        "release_date": release_date,
        "isrc": isrc,
        "preview": preview or f"https://preview.example/{track_id}.mp3",
        "artist": {"id": 1, "name": artist},
        "album": {"id": 2, "title": album},
    }
    return map_deezer_track(detail)


def mb_recording(
    mbid: str,
    title: str,
    artist: str,
    *,
    length_ms: int | None = 354000,
) -> dict:
    return {
        "id": mbid,
        "title": title,
        "length": length_ms,
        "artist-credit": [
            {"name": artist, "artist": {"name": artist, "sort-name": artist}}
        ],
    }


def mb_release(
    *,
    release_id: str = "release-1",
    title: str = "Album",
    date: str = "1975-11-21",
    status: str = "Official",
    release_group_id: str = "group-1",
    primary_type: str = "Album",
    secondary_types: list[str] | None = None,
    group_date: str | None = None,
) -> dict:
    return {
        "id": release_id,
        "title": title,
        "date": date,
        "status": status,
        "release-group": {
            "id": release_group_id,
            "title": title,
            "primary-type": primary_type,
            "secondary-types": secondary_types or [],
            "first-release-date": date if group_date is None else group_date,
        },
    }


def mb_lookup(mbid: str, title: str, releases: list[dict]) -> dict:
    return {"id": mbid, "title": title, "releases": releases}


@pytest.fixture(autouse=True)
def _fresh_job_manager(monkeypatch, tmp_path_factory):
    """Every test gets its own job queue.

    The console's job manager lives in a module that is imported (and its
    threads started) during test collection; tests that monkeypatch job
    runners must not share workers or jobs with each other.
    """
    from slagersor.server.jobs import JobManager

    import slagersor.server.main as main_module
    import slagersor.server.jobs as jobs_module

    # Guard against a test writing the developer's real selection file: when a
    # test forgets the data-dir override, point it at a throwaway folder.
    if not __import__("os").environ.get("SLAGERSOR_DATA_DIR"):
        monkeypatch.setenv("SLAGERSOR_DATA_DIR", str(tmp_path_factory.mktemp("slagersor-data")))
    # The previous test's queue must not keep running (its fake runners are
    # gone): it holds no jobs at teardown, so this is a no-op there.
    for _instance in {main_module.job_manager, jobs_module.job_manager}:
        try:
            _instance.shutdown(timeout=5)
        except Exception:  # noqa: BLE001 - best effort
            pass
    fresh = JobManager()

    # Patch the name the console's own closures look up (function globals),
    # not only the module attribute.
    for _name, _value in (("job_manager", fresh),):
        monkeypatch.setitem(main_module.__dict__, _name, _value)
        monkeypatch.setitem(jobs_module.__dict__, _name, _value)
    yield fresh
