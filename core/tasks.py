from celery import shared_task
from django.contrib.auth import get_user_model

from core.models import Project
from core.utils import sync_github_token_status

User = get_user_model()


@shared_task
def check_github_token_expire(user_id):
    user = User.objects.filter(pk=user_id).first()
    if not user or sync_github_token_status(user):
        return []
    return list(
        Project.objects.filter(
            created_by_id=user_id,
            repository__isnull=False,
        ).values_list("title", flat=True)
    )
