"""Optional LLM reviewer for song identifications (OpenAI-compatible API).

The collection pipeline stays MusicBrainz-first; this module only helps when a
song has no Deezer preview and the operator wants a second opinion on a
Discogs release / YouTube candidate. The LLM **never** sets the gameplay year:
its result is stored as an ``llm`` evidence *candidate* and a human confirms.

Configuration (``.env``, never committed):

    SLAGERSOR_LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
    SLAGERSOR_LLM_MODEL=gemini-flash-latest
    SLAGERSOR_LLM_API_KEY=...

Any OpenAI-compatible ``/chat/completions`` endpoint works. Requests are cached
on disk (same question → same answer) and rate-limited.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from ..config import Settings, get_settings

logger = logging.getLogger(__name__)

PROMPT_VERSION = "llm-check-v2"


class LLMError(RuntimeError):
    """Raised when the LLM cannot be reached or returns unusable data."""


@dataclass
class LLMVerdict:
    choice: str | None
    confidence: float | None
    reason: str
    year_hint: int | None = None
    year_date: str | None = None
    year_source: str | None = None
    model: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    cached: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "choice": self.choice,
            "confidence": self.confidence,
            "reason": self.reason,
            "year_hint": self.year_hint,
            "year_date": self.year_date,
            "year_source": self.year_source,
            "model": self.model,
            "cached": self.cached,
        }


def is_configured(settings: Settings | None = None) -> bool:
    return _config_ready(settings or get_settings())


def _config_ready(settings: Settings) -> bool:
    # Explicit arguments only: the module-level check must stay patchable in tests.
    return bool(settings.llm_base_url and settings.llm_model and settings.llm_api_key)


def _cache_path(settings: Settings, key: str) -> Any:
    folder = settings.data_dir / "cache" / "llm"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{key}.json"


def _content_text(value: Any) -> str:
    """Extract the visible answer text from an OpenAI-compatible message.

    Some reasoning models (Mistral/Gemini proxies) return ``content`` as a list
    of blocks such as ``[{"type": "thinking", ...}, {"type": "text", "text":
    "{...}"}]`` instead of a plain string. Thinking blocks must be ignored so
    the final JSON answer is parsed reliably.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(filter(None, (_content_text(item) for item in value)))
    if isinstance(value, dict):
        block_type = str(value.get("type") or "").lower()
        if block_type in {"thinking", "reasoning", "redacted_thinking"}:
            return ""
        for key in ("text", "content", "value", "output_text"):
            if key in value:
                return _content_text(value.get(key))
        return ""
    return str(value)


def _request_payload(system: str, user: str, *, model: str) -> dict[str, Any]:
    # Deliberately no ``temperature``: some reasoning models (e.g. Gemini via
    # an OpenAI-compatible proxy) reject it with HTTP 400 ("temperature is
    # controlled by reasoning_effort"). The default works for every model.
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }


def complete(
    system: str,
    user: str,
    *,
    settings: Settings | None = None,
    cache: bool = True,
    max_retries: int = 3,
) -> dict[str, Any]:
    """Call the chat-completions endpoint and return the parsed JSON answer."""
    current = settings or get_settings()
    if not _config_ready(current):
        raise LLMError(
            "No LLM configured: set SLAGERSOR_LLM_BASE_URL, SLAGERSOR_LLM_MODEL and "
            "SLAGERSOR_LLM_API_KEY in .env"
        )
    payload = _request_payload(system, user, model=str(current.llm_model))
    digest = hashlib.sha256(
        json.dumps({"payload": payload, "v": PROMPT_VERSION}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    path = _cache_path(current, digest)
    if cache and path.exists():
        try:
            logger.info("LLM cache hit model=%s", current.llm_model)
            return {**json.loads(path.read_text(encoding="utf-8")), "_cached": True}
        except (OSError, ValueError):
            pass
    url = current.llm_base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {current.llm_api_key}",
        "Content-Type": "application/json",
        "User-Agent": current.user_agent,
    }
    last_error: str = ""
    for attempt in range(max_retries + 1):
        try:
            response = httpx.post(url, headers=headers, json=payload, timeout=current.llm_timeout_s)
        except httpx.HTTPError as exc:
            last_error = f"network error: {exc}"
        else:
            if response.status_code == 200:
                try:
                    data = response.json()
                except ValueError as exc:
                    raise LLMError(
                        f"LLM returned invalid JSON HTTP body: {response.text[:200]}"
                    ) from exc
                message = (data.get("choices") or [{}])[0].get("message") or {}
                content = _content_text(
                    message.get("content")
                    if message.get("content") is not None
                    else message.get("text")
                )
                if not content.strip():
                    content = _content_text(message.get("reasoning_content"))
                parsed = _extract_json(content)
                if parsed is None:
                    logger.warning(
                        "LLM non-JSON answer model=%s content=%r",
                        data.get("model") or current.llm_model,
                        content[:500],
                    )
                    raise LLMError(f"LLM returned non-JSON content: {content[:200]}")
                logger.info(
                    "LLM response ok model=%s chars=%d",
                    data.get("model") or current.llm_model,
                    len(content),
                )
                result = {
                    "content": content,
                    "json": parsed,
                    "model": data.get("model") or current.llm_model,
                    "usage": data.get("usage") or {},
                    "prompt_hash": digest,
                }
                if cache:
                    try:
                        path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
                    except OSError:
                        pass
                return result
            body = response.text[:200]
            last_error = f"HTTP {response.status_code}: {body}"
            logger.warning(
                "LLM request failed model=%s status=%s body=%s",
                current.llm_model,
                response.status_code,
                body,
            )
            if response.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                time.sleep(min(20.0, 2.0 * (2**attempt)))
                continue
            if response.status_code == 404 and "no longer available" in body:
                raise LLMError(
                    f"Model '{current.llm_model}' is not available to this key: {body}. "
                    "Try SLAGERSOR_LLM_MODEL=gemini-flash-latest (or another current model)."
                )
            break
    if last_error and last_error.startswith("HTTP"):
        logger.error("LLM request ultimately failed model=%s error=%s", current.llm_model, last_error)
    raise LLMError(last_error or "LLM request failed")


_JSON_BLOCK = re.compile(r"\{.*\}", re.S)


def _extract_json(content: Any) -> dict[str, Any] | None:
    text = _content_text(content).strip()
    if not text:
        return None
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    # First try the whole answer (the common case after stripping fences).
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except ValueError:
        pass
    # Otherwise scan for embedded JSON objects. Prefer one that looks like an
    # answer (some models put explanatory prose before/after the JSON).
    decoder = json.JSONDecoder()
    fallback: dict[str, Any] | None = None
    for match in re.finditer(r"\{", text):
        try:
            value, _end = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if not isinstance(value, dict):
            continue
        if fallback is None:
            fallback = value
        if {"choice", "confidence", "year", "year_hint", "reason", "date"} & set(value):
            return value
    return fallback


SYSTEM_PROMPT = (
    "You are a careful music identification assistant for a music quiz catalog. "
    "You are given one chart row (a year, an artist and a title from a real "
    "year-end chart) and a list of candidate recordings (a Discogs release and "
    "YouTube videos). Decide which candidate is the SAME recording the chart row "
    "refers to (same song, same act; remasters are fine, different recordings, "
    "covers, karaoke, live or remix versions are not). "
    "Also state the first official release year of that recording: prefer the "
    "year shown on the Discogs release or in the video's description/title; if "
    "neither gives it, you may use your own music knowledge, but then lower the "
    "confidence and say so in the reason. Do not invent facts. "
    "Answer with JSON only, no prose: "
    '{"choice": <candidate id or null>, "confidence": <0.0-1.0>, '
    '"reason": "<one short sentence quoting the supplied fields>", '
    '"year": <release year number or null>, "date": "<YYYY-MM-DD or YYYY-MM or null>", '
    '"year_source": "<discogs | video | other | knowledge | null>"}'
)


def check_identification(
    *,
    chart: dict[str, Any],
    discogs: dict[str, Any] | None,
    candidates: list[dict[str, Any]],
    settings: Settings | None = None,
    cache: bool = True,
) -> LLMVerdict:
    """Ask the LLM which candidate matches the chart row.

    ``chart``: ``{"year", "artist", "title", "chart", "rank"}``.
    ``discogs``: ``{"title", "artists", "release_id", "formats"}`` or None.
    ``candidates``: ``[{"id", "title", "channel", "duration"}]``.
    """
    user = json.dumps(
        {
            "chart_row": chart,
            "discogs_release": discogs,
            "candidates": candidates,
        },
        ensure_ascii=False,
    )
    result = complete(SYSTEM_PROMPT, user, settings=settings, cache=cache)
    data = result.get("json") or {}
    choice = data.get("choice")
    if choice is not None:
        choice = str(choice)
    valid_ids = {str(item.get("id")) for item in candidates}
    if choice is not None and choice not in valid_ids:
        # The model sometimes returns the title instead of the id.
        for item in candidates:
            if choice and str(item.get("title", "")).strip() == choice.strip():
                choice = str(item.get("id"))
                break
    confidence = data.get("confidence")
    try:
        confidence_value = max(0.0, min(1.0, float(confidence))) if confidence is not None else None
    except (TypeError, ValueError):
        confidence_value = None
    year_hint = data.get("year") if "year" in data else data.get("year_hint")
    try:
        year_value = int(year_hint) if year_hint else None
    except (TypeError, ValueError):
        year_value = None
    if year_value is not None and not (1850 <= year_value <= 2100):
        year_value = None
    date_value = data.get("date")
    date_value = str(date_value).strip() if date_value else None
    if date_value and not re.match(r"^\d{4}(-\d{2}(-\d{2})?)?$", date_value):
        date_value = None
    return LLMVerdict(
        choice=choice if choice in valid_ids else None,
        confidence=confidence_value,
        reason=str(data.get("reason") or "").strip()[:500],
        year_hint=year_value,
        year_source=str(data.get("year_source") or "").strip()[:24] or None,
        year_date=date_value,
        model=str(result.get("model") or ""),
        raw=data,
        cached=bool(result.get("_cached")),
    )
