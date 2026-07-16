from django.conf import settings
from django.core.checks import Error, register

from core.encryption import is_valid_fernet_key


@register()
def check_github_token_encryption_key(app_configs, **kwargs):
    errors = []

    key = getattr(settings, "GITHUB_TOKEN_ENCRYPTION_KEY", None)

    if not key:
        errors.append(
            Error(
                "GITHUB_TOKEN_ENCRYPTION_KEY is not set.",
                hint=(
                    "Set GITHUB_TOKEN_ENCRYPTION_KEY in your environment/.env file. "
                ),
                id="core.E001",
            )
        )
    elif not is_valid_fernet_key(key):
        errors.append(
            Error(
                "GITHUB_TOKEN_ENCRYPTION_KEY is not a valid Fernet key.",
                hint=(
                    "A Fernet key must be 32 url-safe base64-encoded bytes. "
                ),
                id="core.E002",
            )
        )

    return errors