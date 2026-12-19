"""Tiện ích băm mật khẩu (scrypt chuẩn thư viện Python) & quản lý cookie phiên đăng nhập."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from typing import Tuple

TEACHER_COOKIE = "tin10_teacher_sid"
STUDENT_COOKIE = "tin10_student_sid"
SESSION_TTL_SECONDS = 7 * 24 * 3600  # 7 ngày

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_PASS_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def hash_password(password: str) -> str:
    """Băm mật khẩu bằng scrypt + salt 16 byte ngẫu nhiên. Định dạng: `scrypt$<salt_b64>$<hash_b64>`."""
    raw = (password or "").encode("utf-8")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(raw, salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode("ascii") + "$" + base64.b64encode(dk).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    """So khớp mật khẩu bằng `hmac.compare_digest` (chống timing attack)."""
    if not stored_hash or not stored_hash.startswith("scrypt$"):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 3:
        return False
    try:
        salt = base64.b64decode(parts[1].encode("ascii"))
        expected = base64.b64decode(parts[2].encode("ascii"))
        dk = hashlib.scrypt((password or "").encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=len(expected))
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def generate_student_password(length: int = 6) -> str:
    return "".join(secrets.choice(_PASS_ALPHABET) for _ in range(max(6, length)))


def default_teacher_credentials() -> Tuple[str, str, str]:
    username = os.environ.get("DEFAULT_TEACHER_USER", "admin").strip() or "admin"
    password = os.environ.get("DEFAULT_TEACHER_PASS", "admin123").strip() or "admin123"
    full_name = os.environ.get("DEFAULT_TEACHER_NAME", "Giảng viên quản trị").strip() or "Giảng viên quản trị"
    return username, password, full_name


def teacher_invite_code() -> str:
    return os.environ.get("TEACHER_INVITE_CODE", "GIAOVIEN2026").strip()
