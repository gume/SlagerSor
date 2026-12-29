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


_APOSTROPHES_TO_PLAIN = re.compile(r"[\u2018\u2019\u02bc\u00b4`]")
_PAREN_GROUP = re.compile(r"\s*[(\[][^()\[\]]*[)\]]")
_SPECIAL_END = re.compile(r"[!?]+\s*$")
_SPECIAL_ALL = re.compile(r"[!?]+")
_MULTI_SPACE = re.compile(r"\s+")


def clean_for_search(text: str | None) -> str:
    """Lightweight cleanup used before building a provider search query.

    Typographic apostrophes become plain ``'``, bracketed extras such as
    ``(From "...")`` or ``[Deluxe]`` are dropped, exclamation/question marks are
    removed and whitespace collapses. Nothing is lost from the stored data; this
    only makes the search string friendlier to Deezer.
    """
    value = _APOSTROPHES_TO_PLAIN.sub("'", str(text or ""))
    # Repeat to handle "(... (nested))" reasonably.
    for _ in range(3):
        updated = _PAREN_GROUP.sub(" ", value)
        if updated == value:
            break
        value = updated
    value = _SPECIAL_ALL.sub(" ", value)
    value = _MULTI_SPACE.sub(" ", value).strip(" -–—,;:/")
    return value


def strip_leading_article(text: str | None) -> str:
    """Drop a leading English ``The `` (used only in the loose search round)."""
    value = _MULTI_SPACE.sub(" ", str(text or "")).strip()
    return re.sub(r"^the\s+", "", value, flags=re.I)


# Commas, periods and similar separators often differ between chart rows and
# provider databases ("Hello, World!" vs "Hello World"). Provider searches get
# explicit fallback rounds with this punctuation removed.
_SEARCH_PUNCT = re.compile(r"[,.;:!?/\\()\[\]{}\"“”„«»]+")


def strip_punctuation_for_search(text: str | None) -> str:
    value = strip_cosmetic_annotations(str(text or ""))
    value = _APOSTROPHES_TO_PLAIN.sub("'", value)
    value = _SEARCH_PUNCT.sub(" ", value)
    return _MULTI_SPACE.sub(" ", value).strip(" -–—")


def fold_accents_for_search(text: str | None) -> str:
    """Accent-folded spelling variant used as a last search fallback."""
    return _MULTI_SPACE.sub(" ", fold_accents(str(text or ""))).strip()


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


def concatenated_similarity(left: str, right: str) -> float:
    """Sequence ratio of the normalized strings with apostrophes/accents folded.

    Catches simple spelling/space variants: ``Gangsta's Paradise`` vs
    ``Gangsta Paradise``, ``Sledgehammer`` vs ``Sledge Hammer``.
    """
    a = _APOSTROPHES.sub("", strip_cosmetic_annotations(left))
    b = _APOSTROPHES.sub("", strip_cosmetic_annotations(right))
    a = normalize_text(a).replace(" ", "")
    b = normalize_text(b).replace(" ", "")
    if not a or not b:
        return 0.0
    return sequence_ratio(a, b)


def title_similarity(deezer_title: str, mb_title: str) -> float:
    a = strip_cosmetic_annotations(deezer_title)
    b = strip_cosmetic_annotations(mb_title)
    a_tokens, b_tokens = title_tokens(a), title_tokens(b)
    if a_tokens == b_tokens:
        return 1.0
    na, nb = normalize_text(a), normalize_text(b)
    # Apostrophes are dropped by normalization ("Gangsta's" -> "gangstas"), so
    # compare variants with and without them and keep the better one.
    no_apos_a = normalize_text(_APOSTROPHES.sub("", str(a)))
    no_apos_b = normalize_text(_APOSTROPHES.sub("", str(b)))
    sequence = max(
        sequence_ratio(na, nb),
        sequence_ratio(no_apos_a, no_apos_b),
        concatenated_similarity(deezer_title, mb_title),
    )
    score = 0.5 * jaccard(a_tokens, b_tokens) + 0.5 * sequence
    # Provider titles often keep a subtitle/annotation the chart source omits
    # ("Night Fever (From "Saturday Night Fever" Soundtrack)",
    # "Havana (feat. Young Thug)"). When the cleaned core titles are equal or
    # one is a token-prefix of the other (at least two tokens), treat it as a
    # strong match; a single coinciding word is never enough.
    core_a = normalize_text(clean_for_search(a))
    core_b = normalize_text(clean_for_search(b))
    if core_a and core_a == core_b:
        score = max(score, 0.98)
    else:
        core_a_tokens = tokenize(clean_for_search(a))
        core_b_tokens = tokenize(clean_for_search(b))
        if len(core_a_tokens) <= len(core_b_tokens):
            short, long = core_a_tokens, core_b_tokens
        else:
            short, long = core_b_tokens, core_a_tokens
        if len(short) >= 2 and long[: len(short)] == short:
            score = max(score, 0.9)
    return round(score, 4)


_ARTIST_SPLIT = re.compile(
    r"\s*(?:,|&|/|;|\bfeat\.?\b|\bft\.?\b|\bfeaturing\b|\bwith\b|\bx\b|\band\b|\bund\b|\bvs\.?\b)\s*",
    re.I,
)


def artist_parts(value: str | None) -> list[str]:
    """Split a combined credit such as ``A & B feat. C`` into single acts."""
    parts = [part.strip() for part in _ARTIST_SPLIT.split(str(value or "")) if part.strip()]
    return parts or ([str(value).strip()] if str(value or "").strip() else [])


def _artist_score(target_tokens: set[str], candidate_tokens: set[str]) -> float:
    if not target_tokens or not candidate_tokens:
        return 0.0
    if target_tokens == candidate_tokens:
        return 1.0
    if target_tokens <= candidate_tokens or candidate_tokens <= target_tokens:
        # One credit is a subset of the other (e.g. "Beyoncé" vs
        # "Beyoncé & Shakira", "T-Pain" vs "T-Pain feat. Yung Joc").
        overlap = len(target_tokens & candidate_tokens) / max(
            len(target_tokens), len(candidate_tokens)
        )
        return round(0.85 + 0.1 * overlap, 4)
    return 0.5 * jaccard(target_tokens, candidate_tokens) + 0.5 * sequence_ratio(
        " ".join(sorted(target_tokens)), " ".join(sorted(candidate_tokens))
    )


def artist_similarity(deezer_artist: str, mb_artists: list[str]) -> float:
    """Similarity between a credited artist and provider artist strings.

    A multi-act credit ("A & B feat. C") also matches when the provider only
    lists one of the acts; a single provider act matches any credited part of
    the chart row.
    """
    if not mb_artists:
        return 0.0
    target_variants = {deezer_artist, *(artist_parts(deezer_artist))} - {""}
    split = re.split(r"\s+(?:feat\.?|ft\.?|featuring)\s+", deezer_artist, maxsplit=1, flags=re.I)
    if split and split[0]:
        target_variants.add(split[0].strip())
    best = 0.0
    for variant in target_variants:
        target = token_set(variant) - {"the"}
        for candidate in mb_artists:
            for cand_variant in {candidate, *(artist_parts(candidate))} - {""}:
                cand = token_set(cand_variant) - {"the"}
                if target == cand:
                    score = 1.0
                else:
                    score = _artist_score(target, cand)
                best = max(best, score)
    return round(best, 4)
