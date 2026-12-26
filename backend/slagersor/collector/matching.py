from __future__ import annotations

from dataclasses import dataclass, field

from .normalization import (
    artist_similarity,
    has_reject_marker,
    normalize_text,
    title_similarity,
    version_tags,
    versions_compatible,
)


def duration_similarity(duration_ms: int | None, length_ms: int | None) -> tuple[float, int | None]:
    if duration_ms is None or length_ms is None:
        return 0.5, None
    diff = abs(int(duration_ms) - int(length_ms))
    if diff <= 3000:
        return 1.0, diff
    if diff >= 15000:
        return 0.0, diff
    return round((15000 - diff) / 12000, 4), diff


def recording_artists(recording: dict) -> list[str]:
    names: list[str] = []
    credits = recording.get("artist-credit") or []
    combined = "".join(
        f"{credit.get('name') or credit.get('artist', {}).get('name', '')}{credit.get('joinphrase', '')}"
        for credit in credits
    ).strip()
    if combined:
        names.append(combined)
    for credit in credits:
        artist = credit.get("artist") or {}
        name = credit.get("name") or artist.get("name")
        if name and name not in names:
            names.append(name)
        sort_name = artist.get("sort-name")
        if sort_name and sort_name not in names:
            names.append(sort_name)
    return names


@dataclass
class CandidateScore:
    mbid: str
    title: str
    artists: list[str] = field(default_factory=list)
    length_ms: int | None = None
    title_sim: float = 0.0
    artist_sim: float = 0.0
    duration_sim: float = 0.0
    duration_diff_ms: int | None = None
    match_score: float = 0.0
    passed_gates: bool = False
    reject_reason: str | None = None
    ambiguous: bool = False
    raw: dict = field(default_factory=dict)


def score_candidate(
    deezer_title: str,
    deezer_artist: str,
    deezer_duration_ms: int | None,
    recording: dict,
) -> CandidateScore:
    mbid = str(recording.get("id") or "")
    title = str(recording.get("title") or "")
    artists = recording_artists(recording)
    length_ms = recording.get("length")
    score = CandidateScore(
        mbid=mbid,
        title=title,
        artists=artists,
        length_ms=length_ms,
        raw=recording,
    )

    if not mbid:
        score.reject_reason = "missing MBID"
        return score
    if has_reject_marker(deezer_title, title, deezer_artist, *artists):
        score.reject_reason = "karaoke/cover/tribute marker"
        return score

    compatible, soft_mismatch = versions_compatible(deezer_title, title)
    if not compatible:
        score.reject_reason = "version mismatch"

    score.title_sim = title_similarity(deezer_title, title)
    score.artist_sim = artist_similarity(deezer_artist, artists)
    score.duration_sim, score.duration_diff_ms = duration_similarity(deezer_duration_ms, length_ms)
    score.match_score = round(
        0.5 * score.title_sim + 0.3 * score.artist_sim + 0.2 * score.duration_sim, 4
    )

    if score.reject_reason:
        return score
    if score.title_sim < 0.90:
        score.reject_reason = f"title similarity {score.title_sim:.2f} < 0.90"
        return score
    if score.artist_sim < 0.85:
        score.reject_reason = f"artist similarity {score.artist_sim:.2f} < 0.85"
        return score
    if score.duration_diff_ms is not None and score.duration_diff_ms > 10_000:
        score.reject_reason = f"duration differs by {score.duration_diff_ms} ms"
        return score

    if soft_mismatch:
        score.match_score = round(max(0.0, score.match_score - 0.05), 4)
    score.passed_gates = True
    return score


def rank_candidates(
    deezer_title: str,
    deezer_artist: str,
    deezer_duration_ms: int | None,
    recordings: list[dict],
) -> list[CandidateScore]:
    scored = [
        score_candidate(deezer_title, deezer_artist, deezer_duration_ms, rec) for rec in recordings
    ]
    return sorted(scored, key=lambda item: item.match_score, reverse=True)


def select_candidate(scored: list[CandidateScore]) -> tuple[CandidateScore | None, bool]:
    """Return (selected candidate, ambiguous flag).

    Ambiguous when a close runner-up differs meaningfully in title or duration.
    Search results are already restricted to official MusicBrainz recordings.
    """
    eligible = [s for s in scored if s.passed_gates and s.mbid]
    if not eligible:
        return None, False
    top = eligible[0]
    if len(eligible) > 1:
        second = eligible[1]
        if second.match_score >= top.match_score - 0.05:
            title_a, title_b = normalize_text(top.title), normalize_text(second.title)
            strong_a, _ = version_tags(top.title)
            strong_b, _ = version_tags(second.title)
            length_diff = (
                abs((top.length_ms or 0) - (second.length_ms or 0))
                if top.length_ms and second.length_ms
                else 0
            )
            if title_a != title_b or strong_a != strong_b or length_diff > 5000:
                second.ambiguous = True
                return top, True
    return top, False
