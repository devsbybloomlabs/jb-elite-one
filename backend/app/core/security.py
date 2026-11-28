"""Password hashing, JWTs and field-level encryption (used for MFA secrets)."""

import base64
import hashlib
from datetime import timedelta

import bcrypt
import jwt
from cryptography.fernet import Fernet

from app.core import config
from app.core.ids import now

_key = config.FIELD_ENCRYPTION_KEY or base64.urlsafe_b64encode(
    hashlib.sha256(config.JWT_SECRET.encode()).digest()
).decode()
_fernet = Fernet(_key)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    return bcrypt.checkpw(password.encode(), hashed.encode())


def encrypt(value: str) -> str:
    return _fernet.encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _fernet.decrypt(value.encode()).decode()


def make_token(sub: str, typ: str, minutes: int, **claims) -> str:
    payload = {"sub": sub, "typ": typ, "iat": now(), "exp": now() + timedelta(minutes=minutes), **claims}
    return jwt.encode(payload, config.JWT_SECRET, algorithm="HS256")


def read_token(token: str, typ: str) -> dict:
    data = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])
    if data.get("typ") != typ:
        raise jwt.InvalidTokenError("wrong token type")
    return data
