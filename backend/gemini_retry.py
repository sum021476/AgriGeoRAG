"""Bounded retry policy for transient Gemini API failures."""
import time


def _status(exc):
    value = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    try:
        return int(value)
    except (TypeError, ValueError):
        message = str(exc).upper()
        if "503" in message or "UNAVAILABLE" in message:
            return 503
        if "429" in message or "RESOURCE_EXHAUSTED" in message:
            return 429
        return None


def _hard_quota_failure(exc):
    message = str(exc).lower()
    return any(marker in message for marker in (
        "quota exceeded", "daily limit", "per day", "billing",
        "insufficient quota", "limit: 0", "free_tier_requests",
    ))


def call_gemini_with_retry(operation, attempts=3):
    """Retry temporary 503s and rate-limit 429s; fail fast on hard quota errors."""
    for attempt in range(attempts):
        try:
            return operation()
        except Exception as exc:
            status = _status(exc)
            message = str(exc).lower()
            temporary_429 = status == 429 and any(marker in message for marker in (
                "per minute", "per-minute", "rate limit", "retry after", "requests/min"
            ))
            retryable = status == 503 or temporary_429
            if _hard_quota_failure(exc) or not retryable or attempt >= attempts - 1:
                raise
            time.sleep(2 ** attempt)
