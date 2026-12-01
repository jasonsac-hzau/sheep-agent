# -*- coding: utf-8 -*-
"""口令散列与 JWT（纯标准库，避免 Windows 上 bcrypt/passlib 的编译问题）。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

from .config import settings

PBKDF2_ROUNDS = 120_000


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt_b64, digest_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), _unb64(salt_b64), int(rounds))
        return hmac.compare_digest(digest, _unb64(digest_b64))
    except Exception:
        return False


def create_token(user_id: int, username: str, role: str) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "iat": int(time.time()),
        "exp": int(time.time()) + settings.jwt_expire_minutes * 60,
    }
    signing = f"{_b64(json.dumps(header, separators=(',', ':')).encode())}." \
              f"{_b64(json.dumps(payload, separators=(',', ':')).encode())}"
    sig = hmac.new(settings.jwt_secret.encode(), signing.encode(), hashlib.sha256).digest()
    return f"{signing}.{_b64(sig)}"


def decode_token(token: str) -> dict | None:
    try:
        signing, sig_b64 = token.rsplit(".", 1)
        expect = hmac.new(settings.jwt_secret.encode(), signing.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expect, _unb64(sig_b64)):
            return None
        payload = json.loads(_unb64(signing.split(".")[1]))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None
