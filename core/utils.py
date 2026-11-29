import logging
from urllib.parse import urlparse

import requests
from django.utils import timezone

from core.encryption import decrypt_token
from core.models import GitHubAccount

logger = logging.getLogger(__name__)

ALLOWED_GITHUB_HOSTS = {"github.com", "www.github.com"}


def sync_github_token_status(user, max_age_seconds: int = 300) -> bool:
    """Verify the user's GitHub token against GitHub and persist token_is_valid."""
    try:
        gh = user.githubaccount
    except GitHubAccount.DoesNotExist:
        return False

    if (
        max_age_seconds
        and gh.last_checked
        and (timezone.now() - gh.last_checked).total_seconds() < max_age_seconds
    ):
        return gh.token_is_valid

    try:
        plain_token = decrypt_token(gh.access_token)
    except ValueError:
        gh.token_is_valid = False
        gh.last_checked = timezone.now()
        gh.save(update_fields=["token_is_valid", "last_checked"])
        return False

    try:
        resp = requests.get(
            "https://api.github.com/user",
            headers={"Authorization": f"Bearer {plain_token}"},
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("GitHub token check failed for user_id=%s: %s", user.pk, exc)
        return gh.token_is_valid

    valid = resp.status_code == 200
    gh.token_is_valid = valid
    gh.last_checked = timezone.now()
    gh.save(update_fields=["token_is_valid", "last_checked"])
    return valid


def get_github_repo(
    access_token: str, owner: str, repo_name: str, expected_owner: str = None
) -> tuple:
    if expected_owner and owner.lower() != expected_owner.lower():
        return None, f"You can only link repositories owned by {expected_owner}."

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
        data = resp.json()
        actual_owner = (data.get("owner") or {}).get("login", "")
        if expected_owner and actual_owner.lower() != expected_owner.lower():
            return None, f"You can only link repositories owned by {expected_owner}."
        return data, None

    if resp.status_code == 401:
        return None, "Your GitHub token is invalid or expired. Please reconnect GitHub."

    if resp.status_code == 404:
        return None, "Repository not found or you don't have access to it."

    logger.warning(
        "GitHub API unexpected status %s for %s/%s",
        resp.status_code, owner, repo_name,
    )
    return None, "GitHub returned an unexpected error. Please try again."


def get_owned_github_repos(user) -> list:
    """Return owned repositories for the user's connected GitHub account."""
    # ponytail: single page of 100 owner repos sorted by recent activity; paginate if needed
    try:
        plain_token = decrypt_token(user.githubaccount.access_token)
        resp = requests.get(
            "https://api.github.com/user/repos",
            params={"affiliation": "owner", "sort": "updated", "per_page": 100},
            headers={"Authorization": f"Bearer {plain_token}"},
            timeout=5,
        )
    except (GitHubAccount.DoesNotExist, ValueError, requests.RequestException) as exc:
        logger.warning("GitHub list repos failed for user_id=%s: %s", user.pk, exc)
        return []
    return resp.json() if resp.status_code == 200 else []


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
