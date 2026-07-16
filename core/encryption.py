from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _get_fernet():
    key = settings.GITHUB_TOKEN_ENCRYPTION_KEY
    if not key:
        raise ValueError("GITHUB_TOKEN_ENCRYPTION_KEY is not set in settings.")
    return Fernet(key.encode() if isinstance(key, str) else key)

def encrypt_token(plain_token: str) -> str:
    """Encrypt a plain text token. Returns ciphertext string."""
    if not plain_token:
        raise ValueError("Token cannot be empty.")
    f = _get_fernet()
    return f.encrypt(plain_token.encode()).decode()

def decrypt_token(cipher_token: str) -> str:
    """Decrypt a ciphertext token. Returns plain text string."""
    if not cipher_token:
        raise ValueError("Cipher token cannot be empty.")
    try:
        f = _get_fernet()
        return f.decrypt(cipher_token.encode()).decode()
    except InvalidToken:
        raise ValueError("Token decryption failed.")