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
SESSION_REMEMBER_TTL_SECONDS = 30 * 24 * 3600  # 30 ngày (khi chọn Ghi nhớ đăng nhập)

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


def google_oauth_client_id() -> str:
    return os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()


def normalize_phone(raw: str) -> str:
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if digits.startswith("84") and len(digits) == 11:
        digits = "0" + digits[2:]
    return digits


def verify_google_id_token(id_token: str, expected_client_id: str) -> dict:
    """Xác thực Google ID Token trực tiếp với endpoint chính thức của Google (không cần thư viện ngoài)."""
    import json
    import urllib.parse
    import urllib.request

    token = (id_token or "").strip()
    if not token:
        raise ValueError("Thiếu mã xác thực Google (id_token).")
    if not expected_client_id:
        raise ValueError("Máy chủ chưa cấu hình GOOGLE_OAUTH_CLIENT_ID.")

    url = "https://oauth2.googleapis.com/tokeninfo?" + urllib.parse.urlencode({"id_token": token})
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise ValueError("Không xác thực được tài khoản với Google. Vui lòng thử lại.") from exc

    if payload.get("aud") != expected_client_id:
        raise ValueError("Mã xác thực Google không khớp ứng dụng này.")
    if str(payload.get("email_verified", "")).lower() not in ("true", "1"):
        raise ValueError("Email Google này chưa được xác minh.")
    email = str(payload.get("email") or "").strip().lower()
    sub = str(payload.get("sub") or "").strip()
    if not email or not sub:
        raise ValueError("Google không trả về đầy đủ thông tin email.")
    return {
        "sub": sub,
        "email": email,
        "name": str(payload.get("name") or email.split("@")[0]).strip(),
        "picture": str(payload.get("picture") or "").strip(),
    }
