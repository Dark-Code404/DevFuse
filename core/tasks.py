import logging
from datetime import timedelta

import requests
from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone

from core.encryption import decrypt_token
from core.models import Project, GitHubAccount

User = get_user_model()

logger = logging.getLogger(__name__)



@shared_task
def check_github_token_expire(user_id):
    try:
        gh = GitHubAccount.objects.get(user_id=user_id)
    except GitHubAccount.DoesNotExist:
        logger.warning("GitHubAccount not found for user_id=%s", user_id)
        return []

    if gh.last_checked and (timezone.now() - gh.last_checked < timedelta(hours=6)):
        if gh.token_is_valid:
            logger.debug("Token cache hit (valid) for user_id=%s", user_id)
            return []
        logger.debug("Token cache hit (invalid) for user_id=%s", user_id)
        return list(
            Project.objects.filter(
                created_by_id=user_id,
                repository__isnull=False,
            ).values_list("title", flat=True)
        )

    logger.info("Checking GitHub token for user_id=%s", user_id)

    try:
        plain_token = decrypt_token(gh.access_token)  # decrypt first
    except ValueError:
        logger.warning("Failed to decrypt token for user_id=%s", user_id)
        gh.token_is_valid = False
        gh.last_checked = timezone.now()
        gh.save(update_fields=["token_is_valid", "last_checked"])
        return list(
            Project.objects.filter(
                created_by_id=user_id,
                repository__isnull=False,
            ).values_list("title", flat=True)
        )

    try:
        resp = requests.get(
            "https://api.github.com/user",
            headers={"Authorization": f"Bearer {plain_token}"},
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("GitHub API request failed for user_id=%s: %s", user_id, exc)
        return []

    if resp.status_code == 200:
        gh.token_is_valid = True
        gh.last_checked = timezone.now()
        gh.save(update_fields=["token_is_valid", "last_checked"])
        logger.debug("Token valid for user_id=%s", user_id)
        return []

    gh.token_is_valid = False
    gh.last_checked = timezone.now()
    gh.save(update_fields=["token_is_valid", "last_checked"])
    logger.warning("Token invalid (status=%s) for user_id=%s", resp.status_code, user_id)

    return list(
        Project.objects.filter(
            created_by_id=user_id,
            repository__isnull=False,
        ).values_list("title", flat=True)
    )