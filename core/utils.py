import logging
from urllib.parse import urlparse

import requests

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