import hashlib
import hmac
import logging
from urllib.parse import urlparse

import requests
from django.core.paginator import Paginator
from django.db.models import QuerySet
from django.http import HttpRequest
from django.core.cache import cache

logger = logging.getLogger(__name__)

ALLOWED_GITHUB_HOSTS = {"github.com", "www.github.com"}

def get_github_repo(access_token: str, owner: str, repo_name: str) -> tuple:
    try:
        resp = requests.get(
            f"https://api.github.com/repos/{owner}/{repo_name}",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("GitHub API request failed: %s", exc)
        return None, "Could not reach GitHub. Please try again."

    if resp.status_code == 200:
        return resp.json(), None

    if resp.status_code == 404:
        return None, "Repository not found or you don't have access to it."

    logger.warning(
        "GitHub API unexpected status %s for %s/%s",
        resp.status_code, owner, repo_name,
    )
    return None, "GitHub returned an unexpected error. Please try again."


def parse_github_repo_url(repo_url: str) -> tuple:
    """
    Parse a GitHub repo URL into (owner, repo_name).

    Returns (None, None) if the URL is invalid or not a GitHub URL.
    """
    parsed = urlparse(repo_url)

    if parsed.hostname not in ALLOWED_GITHUB_HOSTS:
        return None, None

    path_parts = parsed.path.strip("/").split("/")
    if len(path_parts) < 2 or not path_parts[0] or not path_parts[1]:
        return None, None

    return path_parts[0], path_parts[1]




def paginate(request: HttpRequest, queryset: QuerySet | list, per_page: int = 10):
    """Paginate a queryset or list and return the requested page."""
    paginator = Paginator(queryset, per_page)
    page_number = request.GET.get("page")
    return paginator.get_page(page_number)


def is_rate_limited(key: str, limit: int = 5, window: int = 60) -> bool:
    """
    Fixed-window rate limiter backed by Django's cache framework.

    A minimal custom implementation: fewer dependencies, full control over key structure and error handling,
    direct integration with the cache backend.
    """
    cache_key = f"ratelimit:{key}"

    if cache.add(cache_key, 1, window):
        return False

    try:
        count = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, window)
        return False

    return count > limit


def rate_limit_token(value: str) -> str:
    """
    Keyed HMAC-SHA256 token for use in rate-limit cache keys. Prevents raw PII (emails, IPs) from appearing in Redis
    key space. Keyed on SECRET_KEY so tokens cannot be enumerated without it.
    """
    from django.conf import settings
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        value.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()