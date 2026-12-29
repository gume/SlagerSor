from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base

YEAR_STATUSES = ("unverified", "verified", "corroborated", "disputed", "rejected")
PLAYABLE_STATUSES = ("verified", "corroborated")
SCOPES = ("hu", "intl")

GENRE_SEED = [
    ("pop", "Pop", "Pop"),
    ("rock", "Rock", "Rock"),
    ("disco-funk", "Disco / Funk", "Disco / Funk"),
    ("dance-electronic", "Dance / Electronic", "Dance / Elektronikus"),
    ("hiphop-rap", "Hip-hop / Rap", "Hip-hop / Rap"),
    ("rnb-soul", "R&B / Soul", "R&B / Soul"),
    ("folk-world", "Folk / World", "Folk / Világzene"),
    ("jazz-blues", "Jazz / Blues", "Jazz / Blues"),
    ("metal", "Metal", "Metal"),
    ("classical-film", "Classical / Film", "Klasszikus / Film"),
    ("other", "Other", "Egyéb"),
]


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite friendly)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


song_genres = Table(
    "song_genres",
    Base.metadata,
    Column("song_id", Integer, ForeignKey("songs.id", ondelete="CASCADE"), primary_key=True),
    Column("genre_id", Integer, ForeignKey("genres.id", ondelete="CASCADE"), primary_key=True),
)


class Genre(Base):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name_en: Mapped[str] = mapped_column(String(120))
    name_hu: Mapped[str] = mapped_column(String(120))

    songs: Mapped[list["Song"]] = relationship(secondary=song_genres, back_populates="genres")


class Song(Base):
    __tablename__ = "songs"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(500))
    artist: Mapped[str] = mapped_column(String(300))
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    year_precision: Mapped[str | None] = mapped_column(String(16), nullable=True)
    year_status: Mapped[str] = mapped_column(String(24), default="unverified", index=True)
    year_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    status_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope: Mapped[str] = mapped_column(String(8), default="hu", index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    mb_recording_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mb_release_group_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    wikidata_qid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    discogs_release_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    discogs_url: Mapped[str | None] = mapped_column(String(300), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    genres: Mapped[list[Genre]] = relationship(
        secondary=song_genres, back_populates="songs", lazy="selectin"
    )
    external_tracks: Mapped[list["ExternalTrack"]] = relationship(
        back_populates="song",
        cascade="all, delete-orphan",
        order_by="ExternalTrack.id",
        lazy="selectin",
    )
    evidence: Mapped[list["YearEvidence"]] = relationship(
        back_populates="song",
        cascade="all, delete-orphan",
        order_by="YearEvidence.id",
        lazy="selectin",
    )
    clips: Mapped[list["SongClip"]] = relationship(
        back_populates="song",
        cascade="all, delete-orphan",
        order_by="SongClip.id",
        lazy="selectin",
    )
    chart_entries: Mapped[list["ChartEntry"]] = relationship(
        back_populates="song",
        cascade="all, delete-orphan",
        order_by="ChartEntry.id",
        lazy="selectin",
    )

    @property
    def preferred_track(self) -> "ExternalTrack | None":
        for track in self.external_tracks:
            if track.is_preferred:
                return track
        return self.external_tracks[0] if self.external_tracks else None

    @property
    def playable(self) -> bool:
        track = self.preferred_track
        return bool(
            self.active
            and self.year is not None
            and self.year_status in PLAYABLE_STATUSES
            and track is not None
        )


class ExternalTrack(Base):
    __tablename__ = "external_tracks"
    __table_args__ = (
        UniqueConstraint("provider", "external_id", name="uq_external_track_provider_id"),
        Index(
            "uq_external_tracks_preferred_song",
            "song_id",
            unique=True,
            sqlite_where=text("is_preferred = 1"),
            postgresql_where=text("is_preferred"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    song_id: Mapped[int] = mapped_column(
        ForeignKey("songs.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(32), default="deezer")
    external_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(500))
    artist: Mapped[str] = mapped_column(String(300))
    album: Mapped[str | None] = mapped_column(String(500), nullable=True)
    release_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    preview_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    preview_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    preview_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_preferred: Mapped[bool] = mapped_column(Boolean, default=False)
    discovered_via: Mapped[str | None] = mapped_column(String(500), nullable=True)
    raw: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    song: Mapped[Song] = relationship(back_populates="external_tracks")


class YearEvidence(Base):
    __tablename__ = "year_evidence"
    __table_args__ = (
        UniqueConstraint("song_id", "source", "external_id", name="uq_evidence_song_source_ext"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    song_id: Mapped[int] = mapped_column(
        ForeignKey("songs.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(128), default="")
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposed_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    proposed_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    # "year": a year claim used by the status rules; "identification": where
    # the recording comes from (Discogs/YouTube/LLM), never trusted as a year.
    kind: Mapped[str] = mapped_column(String(16), default="year")
    # "active" or "dismissed" (a human rejected the candidate).
    status: Mapped[str] = mapped_column(String(16), default="active")
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    song: Mapped[Song] = relationship(back_populates="evidence")


class ChartEntry(Base):
    """A scraped year-end chart / festival placement for a song.

    Chart rows are source data for the catalog: they are never overwritten by
    MusicBrainz enrichment and a song may hold entries from several charts.
    """

    __tablename__ = "chart_entries"
    __table_args__ = (
        UniqueConstraint("chart_source", "external_key", name="uq_chart_entry_source_key"),
        Index("ix_chart_entries_year_source", "chart_year", "chart_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    song_id: Mapped[int] = mapped_column(
        ForeignKey("songs.id", ondelete="CASCADE"), index=True
    )
    chart_source: Mapped[str] = mapped_column(String(48), index=True)
    chart_name: Mapped[str] = mapped_column(String(300))
    chart_year: Mapped[int] = mapped_column(Integer, index=True)
    chart_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category: Mapped[str | None] = mapped_column(String(160), nullable=True)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    placement_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    weeks_on_chart: Mapped[int | None] = mapped_column(Integer, nullable=True)
    peak_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_key: Mapped[str] = mapped_column(String(400))
    raw: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    song: Mapped[Song] = relationship(back_populates="chart_entries")


class SongClip(Base):
    """A server-side preview clip (download fallback for songs without Deezer).

    The audio bytes live in ``data/clips/`` (git-ignored); this row tracks the
    source video, the chosen excerpt and the processing state.
    """

    __tablename__ = "song_clips"
    __table_args__ = (UniqueConstraint("song_id", "provider", name="uq_song_clip_provider"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    song_id: Mapped[int] = mapped_column(
        ForeignKey("songs.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    provider: Mapped[str] = mapped_column(String(32), default="youtube")
    discogs_release_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    discogs_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    llm_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    video_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    video_title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    start_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    length_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    requested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    song: Mapped["Song"] = relationship(back_populates="clips")


class DatabaseMeta(Base):
    """Per-database metadata. A catalog belongs to one chart (or none).

    Universal charts: the database names its chart once, while individual
    chart entries carry their own year/date/rank and can span several years.
    """

    __tablename__ = "database_meta"

    id: Mapped[int] = mapped_column(primary_key=True)
    chart_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    chart_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    chart_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rank_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (CheckConstraint("id = 1", name="ck_database_meta_single_row"),)


class AdminAudit(Base):
    __tablename__ = "admin_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(32), default="cli")
    action: Mapped[str] = mapped_column(String(64))
    song_id: Mapped[int | None] = mapped_column(
        ForeignKey("songs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    actor: Mapped[str] = mapped_column(String(32), default="web")
    mode: Mapped[str] = mapped_column(String(32))
    query: Mapped[str | None] = mapped_column(Text, nullable=True)
    params: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="running")
    found_count: Mapped[int] = mapped_column(Integer, default=0)
    added_songs: Mapped[int] = mapped_column(Integer, default=0)
    added_tracks: Mapped[int] = mapped_column(Integer, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
