"""Security, rate-limiting, IP extraction, and sanitization helpers."""

from django.conf import settings
from django.core.cache import cache
from django.utils.http import url_has_allowed_host_and_scheme


CSV_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def get_client_ip(request):
    """Return the client IP address, respecting configured trusted proxy depth."""
    forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR', '')
    proxy_count = getattr(settings, 'TRUSTED_PROXY_COUNT', 0)
    if forwarded_for and proxy_count > 0:
        parts = [part.strip() for part in forwarded_for.split(',') if part.strip()]
        if parts:
            index = max(0, len(parts) - proxy_count)
            return parts[index]
    return request.META.get('REMOTE_ADDR') or 'unknown'


def is_rate_limited(key, limit, window_seconds):
    """Atomically increment a cache counter and return True if limit is exceeded."""
    added = cache.add(key, 1, timeout=window_seconds)
    if added:
        return False
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window_seconds)
        return False
    return count > limit


def sanitize_csv_cell(value):
    """Neutralize leading spreadsheet formula characters to prevent CSV injection."""
    text = '' if value is None else str(value)
    if text.startswith(CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def get_safe_redirect_url(request, candidate, fallback):
    """Return candidate URL if it points safely to an allowed host, else fallback."""
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return fallback
