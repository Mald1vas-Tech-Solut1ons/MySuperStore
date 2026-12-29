"""Código de 6 dígitos do aplicativo autenticador (RFC 6238, SHA-1, 30 s)."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from django.core.cache import cache

from .crypto import decrypt

STEP = 30


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def otpauth_url(secret: str, email: str) -> str:
    return f"otpauth://totp/MySuperStore:{quote(email)}?secret={secret}&issuer=MySuperStore"


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 10**6:06d}"


def verify(user, code) -> bool:
    """Aceita o código atual e os vizinhos (relógio adiantado ou atrasado). Cada um vale uma vez."""
    secret = decrypt(user.totp_secret_encrypted)
    code = "".join(c for c in str(code or "") if c.isdigit())
    if not secret or len(code) != 6:
        return False
    now = int(time.time()) // STEP
    for step in (now, now - 1, now + 1):
        if hmac.compare_digest(code_at(secret, step), code):
            return cache.add(f"totp:{user.pk}:{step}", 1, STEP * 4)
    return False
