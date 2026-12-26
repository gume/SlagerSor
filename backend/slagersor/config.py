from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_USER_AGENT = "SlagerSor/0.1 ( https://github.com/gume/SlagerSor )"


class Settings(BaseSettings):
    """Application settings, read from SLAGERSOR_* environment variables / .env."""

    model_config = SettingsConfigDict(
        env_prefix="SLAGERSOR_",
        env_file=(ROOT_DIR / ".env", ROOT_DIR / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite:///{ROOT_DIR / 'data' / 'slagersor.db'}"
    data_dir: Path = ROOT_DIR / "data"
    user_agent: str = DEFAULT_USER_AGENT
    deezer_app_id: str | None = None
    deezer_access_token: str | None = None
    # Optional personal access token (free Discogs account) for track search.
    # Read from the standard env name DISCOGS_PAT as well as SLAGERSOR_DISCOGS_PAT.
    discogs_pat: str | None = Field(default=None, validation_alias="DISCOGS_PAT")

    # Base URLs are overrideable for tests and for local proxies.
    deezer_base_url: str = "https://api.deezer.com"
    musicbrainz_base_url: str = "https://musicbrainz.org/ws/2"
    wikidata_endpoint: str = "https://query.wikidata.org/sparql"
    slagerlistak_base_url: str = "https://slagerlistak.hu"
    wikipedia_api_url: str = "https://hu.wikipedia.org/w/api.php"

    request_timeout_s: float = 20.0

    web_host: str = "127.0.0.1"
    web_port: int = 8765

    # Rate limits (seconds between requests); tests may lower these to 0.
    deezer_min_interval_s: float = 0.15
    musicbrainz_min_interval_s: float = 1.1
    wikidata_min_interval_s: float = 1.1
    chart_min_interval_s: float = 0.5
    # Free Discogs accounts allow ~60 requests/minute; stay well below it.
    discogs_min_interval_s: float = 1.1
    http_max_retries: int = 7


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings() -> None:
    get_settings.cache_clear()
