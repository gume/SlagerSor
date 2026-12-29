from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

import httpx


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


class NotFoundError(ProviderError):
    pass


# Provider calls can come from several threads at once (parallel jobs): the
# interval has to be enforced per provider, not per client instance.
_GLOBAL_LIMITERS: dict[str, "RateLimiter"] = {}
_GLOBAL_LIMITERS_LOCK = threading.Lock()


class RateLimiter:
    def __init__(self, min_interval_s: float):
        self.min_interval_s = max(0.0, float(min_interval_s))
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        if self.min_interval_s <= 0:
            return
        # The whole wait+stamp is one critical section: two threads must never
        # both get past at the same moment.
        with self._lock:
            now = time.monotonic()
            delay = self._last + self.min_interval_s - now
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()


def provider_limiter(provider: str, min_interval_s: float) -> RateLimiter:
    """One shared limiter per provider for the whole process."""
    key = str(provider)
    with _GLOBAL_LIMITERS_LOCK:
        limiter = _GLOBAL_LIMITERS.get(key)
        if limiter is None:
            limiter = RateLimiter(min_interval_s)
            _GLOBAL_LIMITERS[key] = limiter
        else:
            limiter.min_interval_s = max(0.0, float(min_interval_s))
        return limiter


class JsonHttpClient:
    """Small JSON-over-HTTP client with rate limiting, retries, and optional disk cache."""

    provider_name = "http"
    cache_ttl_s = 7 * 24 * 3600
    retry_statuses = {429, 500, 502, 503, 504}

    def __init__(
        self,
        *,
        base_url: str,
        user_agent: str,
        timeout_s: float = 20.0,
        min_interval_s: float = 0.15,
        max_retries: int = 4,
        cache_dir: Path | None = None,
        headers: dict[str, str] | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self.cache_dir = cache_dir
        # One shared limiter per provider: parallel jobs still respect one
        # global interval for e.g. MusicBrainz (1 req/s).
        self.limiter = provider_limiter(self.provider_name or "http", min_interval_s)
        hdrs = {"User-Agent": user_agent, "Accept": "application/json"}
        if headers:
            hdrs.update(headers)
        self._client = httpx.Client(base_url=self.base_url, headers=hdrs, timeout=timeout_s)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "JsonHttpClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _cache_path(self, key: str) -> Path | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _cache_get(self, key: str, ttl_s: int | None = None) -> Any | None:
        path = self._cache_path(key)
        if not path or not path.exists():
            return None
        ttl = self.cache_ttl_s if ttl_s is None else ttl_s
        if time.time() - path.stat().st_mtime > ttl:
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _cache_put(self, key: str, payload: Any) -> None:
        path = self._cache_path(key)
        if not path:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass

    def get_json(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        use_cache: bool = True,
        cache_ttl_s: int | None = None,
        max_retries: int | None = None,
    ) -> Any:
        key = f"GET {path}?{json.dumps(params or {}, sort_keys=True, ensure_ascii=False)}"
        if use_cache:
            cached = self._cache_get(key, cache_ttl_s)
            if cached is not None:
                return cached

        retries = self.max_retries if max_retries is None else max_retries
        last_error: ProviderError | None = None
        for attempt in range(retries + 1):
            self.limiter.wait()
            try:
                response = self._client.get(path, params=params)
            except httpx.TimeoutException as exc:
                last_error = ProviderError(f"timeout: {exc}", retryable=True)
            except httpx.HTTPError as exc:
                last_error = ProviderError(f"network error: {exc}", retryable=True)
            else:
                status = response.status_code
                if status == 404:
                    raise NotFoundError(f"404 for {path}", status=404)
                if status in self.retry_statuses:
                    retry_after = response.headers.get("Retry-After")
                    try:
                        wait_s = min(float(retry_after), 30.0) if retry_after else None
                    except ValueError:
                        wait_s = None
                    last_error = ProviderError(
                        f"HTTP {status} for {path}: {response.text[:200]}",
                        status=status,
                        retryable=True,
                    )
                    if attempt < retries:
                        self._sleep_backoff(attempt, wait_s)
                        continue
                elif status >= 400:
                    raise ProviderError(
                        f"HTTP {status} for {path}: {response.text[:300]}", status=status
                    )
                else:
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        raise ProviderError(f"invalid JSON from {path}: {exc}") from exc
                    self._cache_put(key, payload)
                    return payload

            if attempt < retries:
                self._sleep_backoff(attempt)

        raise last_error or ProviderError(f"request failed for {path}", retryable=True)

    def _sleep_backoff(self, attempt: int, override_s: float | None = None) -> None:
        delay = override_s if override_s is not None else min(8.0, 1.2 * (2**attempt))
        if delay > 0:
            time.sleep(delay)


class CachedBytesClient:
    """HTTP client for direct media checks (Deezer preview CDN), not cached on disk."""

    def __init__(self, *, user_agent: str, timeout_s: float = 20.0):
        self._client = httpx.Client(
            headers={"User-Agent": user_agent}, timeout=timeout_s, follow_redirects=True
        )

    def close(self) -> None:
        self._client.close()

    def check_audio(self, url: str) -> tuple[bool, str]:
        try:
            with self._client.stream(
                "GET", url, headers={"Range": "bytes=0-1023", "Accept": "audio/*"}
            ) as response:
                content_type = response.headers.get("content-type", "")
                if response.status_code not in (200, 206):
                    return False, f"HTTP {response.status_code}"
                chunk = next(response.iter_bytes(1024), b"")
                if not chunk:
                    return False, "empty response"
                if "audio" not in content_type.lower() and "mpeg" not in content_type.lower():
                    return False, f"unexpected content type: {content_type or 'unknown'}"
                return True, content_type
        except httpx.HTTPError as exc:
            return False, str(exc)
