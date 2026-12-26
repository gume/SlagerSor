from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_APOSTROPHES = re.compile(r"[\u2018\u2019\u201c\u201d'`]")
_PUNCT = re.compile(r"[^\w\s]+", re.UNICODE)
_WS = re.compile(r"\s+")
_COSMETIC = [
    re.compile(r"\(\s*(?:[^)]*\b)?(?:remaster(?:ed)?|digital remaster|anniversary edition|deluxe(?: edition)?|explicit|clean)(?:\b[^)]*)?\)", re.I),
    re.compile(r"\[\s*(?:[^\]]*\b)?(?:remaster(?:ed)?|digital remaster|anniversary edition|deluxe(?: edition)?|explicit|clean)(?:\b[^\]]*)?\]", re.I),
    re.compile(r"\s[-–—]\s*(?:[^-–—]*\b)?(?:remaster(?:ed)?|digital remaster|anniversary edition|deluxe edition)(?:\s+\d{4})?\s*$", re.I),
    re.compile(r"\s*[-–—]\s*\d{4}\s+remaster(?:ed)?\s*$", re.I),
    re.compile(r"\s*\(\s*\d{4}\s+remaster(?:ed)?\s*\)\s*$", re.I),
]
_STRONG_TAGS: dict[str, re.Pattern[str]] = {
    "live": re.compile(r"\blive\b", re.I),
    "remix": re.compile(r"\b(?:remix|rmx|mix)\b", re.I),
    "acoustic": re.compile(r"\bacoustic\b", re.I),
    "demo": re.compile(r"\bdemo\b", re.I),
    "instrumental": re.compile(r"\binstrumental\b", re.I),
    "karaoke": re.compile(r"\bkaraoke\b", re.I),
    "cover": re.compile(r"\bcover\b", re.I),
}
_SOFT_TAGS: dict[str, re.Pattern[str]] = {
    "radio_edit": re.compile(r"\b(?:radio edit|radio version|single edit)\b", re.I),
    "single_version": re.compile(r"\bsingle version\b", re.I),
    "extended": re.compile(r"\b(?:extended|club mix|12\" mix)\b", re.I),
    "mono": re.compile(r"\bmono\b", re.I),
    "stereo": re.compile(r"\bstereo\b", re.I),
}
_REJECT_PATTERNS = re.compile(
    r"\b(?:karaoke|tribute|made famous by|in the style of|originally performed by|backing track)\b",
    re.I,
)


def fold_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def strip_cosmetic_annotations(title: str) -> str:
    cleaned = title
    for pattern in _COSMETIC:
        cleaned = pattern.sub(" ", cleaned)
    return cleaned.strip(" -–—")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "")
    text = _APOSTROPHES.sub("", text)
    text = text.lower().replace("&", " and ")
    text = fold_accents(text)
    text = _PUNCT.sub(" ", text)
    return _WS.sub(" ", text).strip()


def tokenize(text: str) -> list[str]:
    return [token for token in normalize_text(text).split(" ") if token]


def token_set(text: str) -> set[str]:
    return set(tokenize(text))


def title_tokens(title: str) -> set[str]:
    return token_set(strip_cosmetic_annotations(title))


def has_reject_marker(*texts: str | None) -> bool:
    return any(bool(text and _REJECT_PATTERNS.search(text)) for text in texts)


def version_tags(text: str | None) -> tuple[set[str], set[str]]:
    """Return (strong_tags, soft_tags) found in a title/artist string."""
    if not text:
        return set(), set()
    strong = {name for name, pattern in _STRONG_TAGS.items() if pattern.search(text)}
    soft = {name for name, pattern in _SOFT_TAGS.items() if pattern.search(text)}
    return strong, soft


def versions_compatible(left: str | None, right: str | None) -> tuple[bool, bool]:
    """Return (compatible, soft_mismatch)."""
    ls, lsoft = version_tags(left)
    rs, rsoft = version_tags(right)
    if ls != rs:
        return False, False
    return True, bool(lsoft.symmetric_difference(rsoft))


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def sequence_ratio(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def title_similarity(deezer_title: str, mb_title: str) -> float:
    a = strip_cosmetic_annotations(deezer_title)
    b = strip_cosmetic_annotations(mb_title)
    a_tokens, b_tokens = title_tokens(a), title_tokens(b)
    if a_tokens == b_tokens:
        return 1.0
    na, nb = normalize_text(a), normalize_text(b)
    return round(0.5 * jaccard(a_tokens, b_tokens) + 0.5 * sequence_ratio(na, nb), 4)


def artist_similarity(deezer_artist: str, mb_artists: list[str]) -> float:
    if not mb_artists:
        return 0.0
    target_variants = {deezer_artist}
    split = re.split(r"\s+(?:feat\.?|ft\.?|featuring)\s+", deezer_artist, maxsplit=1, flags=re.I)
    if split:
        target_variants.add(split[0])
    best = 0.0
    for variant in target_variants:
        target = token_set(variant) - {"the"}
        for candidate in mb_artists:
            cand = token_set(candidate) - {"the"}
            if target == cand:
                score = 1.0
            else:
                score = 0.5 * jaccard(target, cand) + 0.5 * sequence_ratio(
                    normalize_text(variant), normalize_text(candidate)
                )
            best = max(best, score)
    return round(best, 4)
