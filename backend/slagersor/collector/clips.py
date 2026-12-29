"""Server-side preview clip builder (YouTube fallback for songs without Deezer).

Some chart songs have no Deezer track/preview at all. For those, the
collection console offers a *manual* "download preview clip" button that

1. finds a matching YouTube video (title/artist search via ``yt-dlp``),
2. downloads the audio with ``yt-dlp`` (system binary or the bundled module),
3. cuts a ~30 s excerpt with ffmpeg, and
4. stores it under ``data/clips/<song_id>.<ext>``.

The file is named by the **song id** only: ids are what the database rows (and
the global song database) refer to, so renaming or moving a catalog never
detaches its clips. The chosen video id, its offset and length are stored on the
song's clip row, which is also what a "re-download missing clips" run uses
(``download_known_video``).

The excerpt starts at a vocal-friendly, text-dense spot. Without an offline
speech model the analysis is acoustic (RMS in a 300-3000 Hz band, level
stability, modulation); songs labelled as instrumental prefer a quieter,
calmer section. The exact start can always be corrected later.

Nothing ever runs automatically in the background: YouTube scraping is
volatile and downloading copyrighted audio for public streaming needs a legal
review (see ``docs/03-song-collection.md`` §12).
"""

from __future__ import annotations

import array
import math
import re
import shutil
import statistics
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..config import Settings, get_settings

CLIP_LENGTH_S = 30.0
ANALYSIS_RATE = 16000
MIN_SOURCE_DURATION_S = 45.0
# Rough "vocal band" for 16 kHz mono (speech energy 300-3000 Hz -> 0.04-0.375 NY).
BAND_LOW = 0.045
BAND_HIGH = 0.38

ProgressFn = Callable[[str], None]


class ClipError(RuntimeError):
    """Raised when a clip cannot be produced (with a user-facing message)."""


@dataclass
class YouTubeCandidate:
    video_id: str
    title: str
    duration: float | None = None
    channel: str | None = None
    view_count: int | None = None
    url: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "video_id": self.video_id,
            "title": self.title,
            "duration": self.duration,
            "channel": self.channel,
            "view_count": self.view_count,
            "url": self.url or f"https://www.youtube.com/watch?v={self.video_id}",
        }


@dataclass
class ClipResult:
    song_id: int
    video: YouTubeCandidate
    start_s: float
    length_s: float
    path: str
    score: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "song_id": self.song_id,
            "video": self.video.as_dict(),
            "start_s": round(self.start_s, 2),
            "length_s": round(self.length_s, 2),
            "path": self.path,
            "score": self.score,
        }


# ---------------------------------------------------------------------------
# External tools


def _yt_dlp() -> list[str]:
    binary = shutil.which("yt-dlp")
    if binary:
        return [binary]
    # Fall back to the module in the current interpreter (extra dependency).
    try:
        import yt_dlp  # noqa: F401
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ClipError(
            "yt-dlp is not installed. Install it (pip install 'slagersor[clips]' "
            "or a system yt-dlp) to download YouTube previews."
        ) from exc
    import sys

    return [sys.executable, "-m", "yt_dlp"]


def tools_available() -> dict[str, bool]:
    return {
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "yt_dlp": bool(shutil.which("yt-dlp")),
    }


def download_env() -> dict[str, str] | None:
    """Environment for yt-dlp.

    YouTube signs its media URLs with a JavaScript challenge; yt-dlp needs a
    JavaScript runtime (Node/Deno/Bun) even for a single video. Services such as
    systemd start with a minimal PATH, so add the usual install locations of the
    runtimes to PATH (and keep the caller's environment otherwise).
    """
    import os

    env = dict(os.environ)
    extra = [os.path.expanduser("~/.nvm/versions/node"), "/usr/local/bin", "/usr/bin"]
    node_dirs = []
    for base in extra:
        if base.endswith("versions/node") and os.path.isdir(base):
            node_dirs.extend(os.path.join(base, name, "bin") for name in sorted(os.listdir(base)))
        else:
            node_dirs.append(base)
    path = env.get("PATH", "")
    parts = path.split(os.pathsep) if path else []
    for directory in reversed(node_dirs):
        if directory not in parts and os.path.isdir(directory):
            parts.insert(0, directory)
    env["PATH"] = os.pathsep.join(parts)
    return env


def _run(command: list[str], *, timeout: float = 900) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            check=False,
            env=download_env(),
        )
    except subprocess.TimeoutExpired as exc:  # pragma: no cover - slow external
        raise ClipError(f"Command timed out: {command[0]}") from exc
    except FileNotFoundError as exc:
        raise ClipError(f"Missing tool: {command[0]}") from exc


def _ffprobe_duration(path: Path) -> float | None:
    result = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        timeout=60,
    )
    if result.returncode != 0:
        return None
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# YouTube search and download


def search_youtube(query: str, *, limit: int = 5) -> list[YouTubeCandidate]:
    """Search YouTube and return candidate videos (no download)."""
    command = [
        *_yt_dlp(),
        "--flat-playlist",
        "--dump-single-json",
        "--no-warnings",
        "--skip-download",
        f"ytsearch{max(1, min(10, limit))}:{query}",
    ]
    result = _run(command, timeout=180)
    if result.returncode != 0:
        message = (result.stderr or "").strip().splitlines()
        raise ClipError(f"YouTube search failed: {message[-1] if message else 'unknown error'}")
    import json

    try:
        payload = json.loads(result.stdout or "{}")
    except ValueError as exc:
        raise ClipError("YouTube search returned unreadable data") from exc
    entries = payload.get("entries") or []
    candidates: list[YouTubeCandidate] = []
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        duration = entry.get("duration")
        candidates.append(
            YouTubeCandidate(
                video_id=str(entry["id"]),
                title=str(entry.get("title") or ""),
                duration=float(duration) if isinstance(duration, (int, float)) else None,
                channel=entry.get("channel") or entry.get("uploader"),
                view_count=entry.get("view_count") if isinstance(entry.get("view_count"), int) else None,
            )
        )
    return candidates


_BAD_VIDEO_WORDS = re.compile(
    r"\b(?:karaoke|cover|live|remix|reaction|tutorial|lesson|instrumental|"
    r"sped up|slowed|8d|nightcore|mashup|parody)\b",
    re.I,
)


def score_video(candidate: YouTubeCandidate, *, title: str, artist: str, instrumental: bool) -> float:
    from .normalization import artist_similarity, title_similarity

    video_title = candidate.title or ""
    # "Artist - Title" is the usual YouTube convention.
    parts = re.split(r"\s+[-–—]\s+", video_title, maxsplit=1)
    left, right = (parts[0], parts[1]) if len(parts) == 2 else ("", video_title)
    title_side = max(title_similarity(title, right), title_similarity(title, video_title))
    artist_side = max(artist_similarity(artist, [left]), artist_similarity(artist, [video_title]))
    score = 0.55 * title_side + 0.35 * artist_side
    if candidate.duration and candidate.duration >= MIN_SOURCE_DURATION_S:
        score += 0.05
    if not instrumental and re.search(r"\b(?:official audio|official video|audio)\b", video_title, re.I):
        score += 0.05
    if instrumental and re.search(r"\binstrumental\b", video_title, re.I):
        score += 0.1
    elif _BAD_VIDEO_WORDS.search(video_title):
        score -= 0.25
    if candidate.view_count:
        score += min(0.05, math.log10(candidate.view_count + 1) / 100)
    return round(score, 4)


def pick_video(
    title: str,
    artist: str,
    *,
    instrumental: bool = False,
    limit: int = 5,
    min_score: float = 0.4,
) -> tuple[YouTubeCandidate, list[dict[str, Any]]]:
    candidates = search_youtube(f"{artist} {title} official audio", limit=limit)
    ranked = sorted(
        (
            (score_video(candidate, title=title, artist=artist, instrumental=instrumental), candidate)
            for candidate in candidates
        ),
        key=lambda item: item[0],
        reverse=True,
    )
    if not ranked or ranked[0][0] < min_score:
        raise ClipError("No confident YouTube match found for this song")
    return ranked[0][1], [
        {**candidate.as_dict(), "score": score} for score, candidate in ranked
    ]


def download_audio(video: YouTubeCandidate, directory: Path, *, full_file: bool = False) -> Path:
    """Download the best audio stream of a video into ``directory``.

    A failed first attempt (expired signature / "page needs to be reloaded") is
    retried once after a short pause, which is often enough after the player
    cache refreshes. ``full_file`` keeps the complete audio (needed when a fixed
    offset was recorded and the excerpt must be cut again).
    """
    directory.mkdir(parents=True, exist_ok=True)
    template = str(directory / "%(id)s.%(ext)s")
    command = [
        *_yt_dlp(),
        "--no-playlist",
        "--no-progress",
        "-f",
        "bestaudio/best" if full_file else "bestaudio[ext=m4a]/bestaudio/best",
        "-o",
        template,
        f"https://www.youtube.com/watch?v={video.video_id}",
    ]
    last_error = ""
    for attempt in range(2):
        result = _run(command, timeout=900)
        if result.returncode == 0:
            break
        lines = [line for line in (result.stderr or "").strip().splitlines() if line.strip()]
        last_error = lines[-1] if lines else "unknown error"
        if attempt == 0:
            import time

            time.sleep(2)
    if result.returncode != 0:
        hint = ""
        if "403" in last_error or "needs to be reloaded" in last_error:
            hint = (
                " — YouTube refused the media URL; yt-dlp needs a JavaScript runtime "
                "(node/deno) on the server's PATH, and the video's player cache may be stale."
            )
        raise ClipError(f"YouTube download failed: {last_error}{hint}")
    downloaded = sorted(directory.glob(f"{video.video_id}.*"), key=lambda path: path.stat().st_size)
    audio = [path for path in downloaded if path.suffix.lower() not in {".part", ".json", ".ytdl"}]
    if not audio:
        raise ClipError("YouTube download produced no audio file")
    return audio[-1]


# ---------------------------------------------------------------------------
# Vocal-ish segment analysis


def decode_mono(path: Path, *, start_s: float = 0.0, length_s: float | None = 6.0) -> array.array:
    command = ["ffmpeg", "-hide_banner", "-v", "error", "-ss", str(max(0.0, start_s)), "-i", str(path)]
    if length_s:
        command += ["-t", str(length_s)]
    command += ["-ac", "1", "-ar", str(ANALYSIS_RATE), "-f", "s16le", "-acodec", "pcm_s16le", "-"]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if not result.stdout:
        raise ClipError(f"ffmpeg could not decode {path.name}")
    samples = array.array("h")
    samples.frombytes(result.stdout[: len(result.stdout) - (len(result.stdout) % 2)])
    return samples


def _rms(samples: array.array, start: int, count: int) -> float:
    if count <= 0:
        return 0.0
    chunk = samples[start : start + count]
    if not chunk:
        return 0.0
    return math.sqrt(sum(value * value for value in chunk) / len(chunk))


def band_energy(samples: array.array, *, frame: int = 1600) -> list[tuple[float, float, float]]:
    """Per-frame (band RMS, overall RMS, zero-crossing rate) for 100 ms frames."""
    frames: list[tuple[float, float, float]] = []
    for offset in range(0, len(samples) - frame, frame):
        chunk = samples[offset : offset + frame]
        overall = math.sqrt(sum(value * value for value in chunk) / frame)
        cross = sum(1 for index in range(1, frame) if (chunk[index - 1] < 0) != (chunk[index] < 0))
        zcr = cross / frame
        # Zero-crossing density approximates the dominant band of the frame.
        in_band = BAND_LOW <= zcr <= BAND_HIGH
        frames.append((overall if in_band else overall * 0.25, overall, zcr))
    return frames


def candidate_window_scores(path: Path, *, duration: float) -> list[dict[str, float]]:
    """Score every 40 s window of the song in 4 s hops (vocal-density heuristic)."""
    if duration < MIN_SOURCE_DURATION_S:
        raise ClipError(f"Source clip is too short ({duration:.0f}s) for a 30 s preview")
    hop = 4.0
    window = 40.0
    last_start = max(0.0, duration - window)
    starts = [start for start in _frange(0.0, last_start, hop)] or [last_start]
    results: list[dict[str, float]] = []
    for start in starts:
        try:
            samples = decode_mono(path, start_s=start, length_s=window)
        except ClipError:
            continue
        frames = band_energy(samples)
        if not frames:
            continue
        band = [frame[0] for frame in frames]
        overall = [frame[1] for frame in frames]
        level = statistics.median(overall) or 1.0
        # Steady, dense energy in the vocal band with moderate level movement.
        dense = statistics.mean(band) / level
        steady = 1.0 - min(1.0, abs(statistics.pstdev(band) / (statistics.mean(band) or 1.0)))
        # Penalise long silent parts (intros/outros inside the window).
        quiet = sum(1 for value in overall if value < 0.25 * level) / len(overall)
        modulation = statistics.mean(
            abs(band[index] - band[index - 1]) / (band[index - 1] + 1.0)
            for index in range(1, len(band))
        )
        score = 0.45 * dense + 0.25 * steady + 0.2 * min(1.0, modulation * 2) - 0.35 * quiet
        results.append(
            {
                "start": round(start, 2),
                "score": round(score, 4),
                "dense": round(dense, 4),
                "steady": round(steady, 4),
                "quiet": round(quiet, 4),
                "modulation": round(modulation, 4),
            }
        )
    if not results:
        raise ClipError("Could not analyse the downloaded audio")
    return results


def _frange(start: float, stop: float, step: float) -> list[float]:
    values = []
    value = start
    while value <= stop + 1e-9:
        values.append(round(value, 3))
        value += step
    return values


def best_start(path: Path, *, duration: float, instrumental: bool = False) -> tuple[float, dict[str, float]]:
    scores = candidate_window_scores(path, duration=duration)
    if instrumental:
        # Instrumental songs: no vocal band preference, prefer a calm, steady part.
        scores.sort(key=lambda item: (item["steady"] + item["dense"] - item["quiet"]), reverse=True)
    else:
        scores.sort(key=lambda item: item["score"], reverse=True)
    best = scores[0]
    return float(best["start"]), best


def cut_clip(
    source: Path,
    destination: Path,
    *,
    start_s: float,
    length_s: float = CLIP_LENGTH_S,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg",
        "-hide_banner",
        "-v",
        "error",
        "-y",
        "-ss",
        f"{max(0.0, start_s):.3f}",
        "-i",
        str(source),
        "-t",
        f"{length_s:.3f}",
        "-af",
        "afade=t=in:st=0:d=0.4,afade=t=out:st="
        f"{max(0.0, length_s - 1.0):.3f}:d=1.0",
        "-ac",
        "2",
        "-ar",
        "44100",
        "-b:a",
        "128k",
        str(destination),
    ]
    result = _run(command, timeout=300)
    if result.returncode != 0 or not destination.exists():
        raise ClipError(f"ffmpeg could not cut the clip: {(result.stderr or '').strip()[:200]}")


def clip_path(song_id: int, *, database: str | None = None, settings: Settings | None = None) -> Path:
    """File of a song's clip: ``data/clips/<song_id>.m4a``.

    Named by the song id (a database row id, never a position): renaming the
    catalog does not detach the file. ``database`` is accepted for older callers
    and ignored.
    """
    current = settings or get_settings()
    return Path(current.data_dir) / "clips" / f"{int(song_id)}.m4a"


def legacy_clip_paths(song_id: int, settings: Settings | None = None) -> list[Path]:
    """Clips stored by older versions under ``clips/<database>/<song_id>.m4a``."""
    current = settings or get_settings()
    root = Path(current.data_dir) / "clips"
    if not root.is_dir():
        return []
    return sorted(
        path
        for directory in root.iterdir()
        if directory.is_dir()
        for path in [directory / f"{int(song_id)}.m4a"]
        if path.exists()
    )


def existing_clip(song_id: int, *, database: str | None = None, settings: Settings | None = None) -> Path | None:
    path = clip_path(song_id, settings=settings)
    if path.exists() and path.stat().st_size > 1024:
        return path
    for legacy in legacy_clip_paths(song_id, settings):
        if legacy.stat().st_size > 1024:
            return legacy
    return None


def build_clip(
    song_id: int,
    title: str,
    artist: str,
    *,
    database: str,
    instrumental: bool = False,
    video_url: str | None = None,
    start_s: float | None = None,
    progress: ProgressFn | None = None,
    settings: Settings | None = None,
) -> ClipResult:
    """Full pipeline: find video -> download -> analyse -> cut -> store."""
    missing = [name for name, ok in tools_available().items() if not ok and name != "yt_dlp"]
    if missing:
        raise ClipError(f"Missing tools: {', '.join(missing)} (install ffmpeg/ffprobe)")
    _yt_dlp()  # raises a friendly ClipError when unavailable

    def note(message: str) -> None:
        if progress is not None:
            progress(message)

    if video_url:
        video_id = extract_video_id(video_url) or video_url
        video = YouTubeCandidate(video_id=video_id, title=video_url, url=video_url)
        ranking: list[dict[str, Any]] = []
    else:
        note("Searching YouTube…")
        video, ranking = pick_video(title, artist, instrumental=instrumental)
    note(f"Selected video: {video.title} ({video.url or video.video_id})")
    with tempfile.TemporaryDirectory(prefix="slagersor-clip-") as tmp:
        workdir = Path(tmp)
        note("Downloading audio…")
        audio = download_audio(video, workdir)
        duration = _ffprobe_duration(audio)
        if not duration:
            raise ClipError("Could not read the downloaded audio length")
        if start_s is None:
            note("Finding a representative 30 s part…")
            start, score = best_start(audio, duration=duration, instrumental=instrumental)
        else:
            start, score = max(0.0, min(float(start_s), max(0.0, duration - CLIP_LENGTH_S))), {}
        target = clip_path(song_id, settings=settings)
        note(f"Cutting {CLIP_LENGTH_S:.0f}s from {int(start // 60)}:{int(start % 60):02d}…")
        cut_clip(audio, target, start_s=start)
    # Older versions stored the clip under clips/<database>/: drop that copy
    # now that the id-based file exists, so the same song has one clip.
    for legacy in legacy_clip_paths(song_id, settings):
        if legacy.resolve() != target.resolve():
            legacy.unlink(missing_ok=True)
    return ClipResult(
        song_id=song_id,
        video=video,
        start_s=start,
        length_s=CLIP_LENGTH_S,
        path=str(target),
        score=score,
    )


_VIDEO_ID = re.compile(r"(?:v=|/shorts/|youtu\.be/|/embed/|/v/)([A-Za-z0-9_-]{6,})")


def extract_video_id(url: str) -> str | None:
    match = _VIDEO_ID.search(url or "")
    if match:
        return match.group(1)
    return None


def random_start(duration: float, *, length_s: float = CLIP_LENGTH_S) -> float:
    """A random offset that leaves the whole excerpt inside the video."""
    import random

    latest = max(0.0, float(duration) - float(length_s))
    if latest <= 0:
        return 0.0
    return round(random.uniform(0.0, latest), 3)


def length_fits_offset(duration: float | None, start_s: float | None) -> bool:
    """Whether a recorded offset leaves room for the whole excerpt."""
    if duration is None or start_s is None:
        return False
    return float(start_s) >= 0 and float(start_s) + CLIP_LENGTH_S <= float(duration) + 0.5


def download_known_video(
    song_id: int,
    video_id: str,
    *,
    start_s: float,
    length_s: float = CLIP_LENGTH_S,
    video_title: str | None = None,
    progress: ProgressFn | None = None,
    settings: Settings | None = None,
) -> ClipResult:
    """Re-cut a clip from a video id and offset already stored in the database.

    No YouTube search: the video was chosen earlier, so only its audio is
    fetched again and the same excerpt is cut. The file is written to
    ``data/clips/<song_id>.m4a``.
    """
    missing = [name for name, ok in tools_available().items() if not ok and name != "yt_dlp"]
    if missing:
        raise ClipError(f"Missing tools: {', '.join(missing)} (install ffmpeg/ffprobe)")
    _yt_dlp()
    if progress is not None:
        progress(f"Downloading audio of video {video_id}…")
    video = YouTubeCandidate(
        video_id=video_id,
        title=video_title or video_id,
        url=f"https://www.youtube.com/watch?v={video_id}",
    )
    with tempfile.TemporaryDirectory(prefix="slagersor-clip-") as tmp:
        audio = download_audio(video, Path(tmp), full_file=True)
        duration = _ffprobe_duration(audio)
        start = max(0.0, float(start_s or 0.0))
        if duration is not None:
            start = min(start, max(0.0, duration - float(length_s)))
        target = clip_path(song_id, settings=settings)
        if progress is not None:
            progress(f"Cutting {float(length_s):.0f}s from {int(start // 60)}:{int(start % 60):02d}…")
        cut_clip(audio, target, start_s=start, length_s=float(length_s))
    return ClipResult(
        song_id=song_id,
        video=video,
        start_s=start,
        length_s=float(length_s),
        path=str(target),
    )
