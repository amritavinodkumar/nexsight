import base64, hashlib
from cryptography.fernet import Fernet
from .config import get_settings


def _fernet() -> Fernet:
    s = get_settings()
    key = s.token_encryption_key
    if not key:  # development only: derive from secret key (production refuses to start without a key)
        key = base64.urlsafe_b64encode(hashlib.sha256(("tok:" + s.secret_key).encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()
