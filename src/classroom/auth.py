"""Tiện ích băm mật khẩu (scrypt chuẩn thư viện Python) & quản lý cookie phiên đăng nhập."""

from __future__ import annotations

import base64
import hashlib
import hmac
import math
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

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


# ----------------------------------------------------------------------------
# Mã hoá đối xứng (HMAC-SHA256 CTR + MAC) cho `initial_password` (thuần stdlib)
# ----------------------------------------------------------------------------

_ENC_PREFIX = "enc:v1:"
_KEY_LOCK = threading.Lock()
_CACHED_SECRET_KEY: Optional[bytes] = None


def _get_secret_key() -> bytes:
    """Lấy khoá bí mật từ env `INITIAL_PWD_KEY` / `SESSION_SECRET`, hoặc tự tạo file `data/.secret_key`."""
    global _CACHED_SECRET_KEY
    env_secret = (os.environ.get("INITIAL_PWD_KEY") or os.environ.get("SESSION_SECRET") or "").strip()
    if env_secret:
        return hashlib.sha256(env_secret.encode("utf-8")).digest()

    with _KEY_LOCK:
        if _CACHED_SECRET_KEY is not None:
            return _CACHED_SECRET_KEY
        key_path = Path(__file__).resolve().parents[2] / "data" / ".secret_key"
        try:
            if key_path.exists():
                raw_hex = key_path.read_text(encoding="utf-8").strip()
                if len(raw_hex) >= 32:
                    _CACHED_SECRET_KEY = bytes.fromhex(raw_hex)
                    return _CACHED_SECRET_KEY
            generated = secrets.token_bytes(32)
            key_path.parent.mkdir(parents=True, exist_ok=True)
            key_path.write_text(generated.hex(), encoding="utf-8")
            try:
                os.chmod(key_path, 0o600)
            except OSError:
                pass
            _CACHED_SECRET_KEY = generated
            return generated
        except OSError:
            _CACHED_SECRET_KEY = secrets.token_bytes(32)
            return _CACHED_SECRET_KEY


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_initial_password(plain: str) -> str:
    """Mã hoá `initial_password` để không lưu văn bản thuần trong SQLite."""
    text = (plain or "").strip()
    if not text:
        return ""
    if text.startswith(_ENC_PREFIX):
        return text
    key = _get_secret_key()
    nonce = secrets.token_bytes(16)
    data = text.encode("utf-8")
    ks = _keystream(key, nonce, len(data))
    ct = bytes(a ^ b for a, b in zip(data, ks))
    tag = hmac.new(key, nonce + ct, hashlib.sha256).digest()[:16]
    blob = base64.urlsafe_b64encode(nonce + tag + ct).decode("ascii")
    return _ENC_PREFIX + blob


def decrypt_initial_password(stored: str) -> str:
    """Giải mã `initial_password` (tương thích ngược với các dòng plaintext cũ)."""
    raw = (stored or "").strip()
    if not raw:
        return ""
    if not raw.startswith(_ENC_PREFIX):
        return raw
    try:
        blob = base64.urlsafe_b64decode(raw[len(_ENC_PREFIX) :].encode("ascii"))
        if len(blob) < 32:
            return ""
        nonce, tag, ct = blob[:16], blob[16:32], blob[32:]
        key = _get_secret_key()
        expected = hmac.new(key, nonce + ct, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(tag, expected):
            return ""
        ks = _keystream(key, nonce, len(ct))
        return bytes(a ^ b for a, b in zip(ct, ks)).decode("utf-8")
    except Exception:
        return ""


# ----------------------------------------------------------------------------
# Chống brute-force đăng nhập (thread-safe, tách theo tài khoản & theo IP)
# ----------------------------------------------------------------------------


class LoginRateLimiter:
    """Khoá tạm đăng nhập sau nhiều lần sai liên tiếp (tính riêng theo từng tài khoản và IP)."""

    def __init__(
        self,
        *,
        max_account_attempts: int = 5,
        account_window_s: int = 600,
        account_lock_s: int = 900,
        max_ip_attempts: int = 30,
        ip_window_s: int = 600,
        ip_lock_s: int = 300,
    ) -> None:
        self.max_account_attempts = max_account_attempts
        self.account_window_s = account_window_s
        self.account_lock_s = account_lock_s
        self.max_ip_attempts = max_ip_attempts
        self.ip_window_s = ip_window_s
        self.ip_lock_s = ip_lock_s
        self._lock = threading.Lock()
        self._acct_fails: Dict[Tuple[str, str, str], List[float]] = {}
        self._acct_locked: Dict[Tuple[str, str, str], float] = {}
        self._ip_fails: Dict[Tuple[str, str], List[float]] = {}
        self._ip_locked: Dict[Tuple[str, str], float] = {}

    @staticmethod
    def _norm(val: str) -> str:
        return " ".join((val or "").strip().split()).lower()

    @staticmethod
    def _prune(items: List[float], cutoff: float) -> List[float]:
        return [t for t in items if t >= cutoff]

    def check_locked(self, role: str, client_ip: str, identifier: str) -> int:
        now = time.monotonic()
        ip = (client_ip or "unknown").strip()
        ident = self._norm(identifier)
        ak = (role, ip, ident)
        ik = (role, ip)
        with self._lock:
            a_until = self._acct_locked.get(ak, 0.0)
            i_until = self._ip_locked.get(ik, 0.0)
            if a_until <= now:
                self._acct_locked.pop(ak, None)
                a_until = 0.0
            if i_until <= now:
                self._ip_locked.pop(ik, None)
                i_until = 0.0
            rem = max(a_until, i_until) - now
            return max(0, int(math.ceil(rem))) if rem > 0 else 0

    def record_failure(self, role: str, client_ip: str, identifier: str) -> int:
        now = time.monotonic()
        ip = (client_ip or "unknown").strip()
        ident = self._norm(identifier)
        ak = (role, ip, ident)
        ik = (role, ip)
        with self._lock:
            af = self._prune(self._acct_fails.get(ak, []), now - self.account_window_s)
            af.append(now)
            self._acct_fails[ak] = af
            lock_s = 0
            if len(af) >= self.max_account_attempts:
                self._acct_locked[ak] = now + self.account_lock_s
                self._acct_fails.pop(ak, None)
                lock_s = max(lock_s, self.account_lock_s)

            ipf = self._prune(self._ip_fails.get(ik, []), now - self.ip_window_s)
            ipf.append(now)
            self._ip_fails[ik] = ipf
            if len(ipf) >= self.max_ip_attempts:
                self._ip_locked[ik] = now + self.ip_lock_s
                self._ip_fails.pop(ik, None)
                lock_s = max(lock_s, self.ip_lock_s)
            return lock_s

    def record_success(self, role: str, client_ip: str, identifier: str) -> None:
        ip = (client_ip or "unknown").strip()
        ident = self._norm(identifier)
        ak = (role, ip, ident)
        with self._lock:
            self._acct_fails.pop(ak, None)
            self._acct_locked.pop(ak, None)


def default_teacher_credentials() -> Tuple[str, str, str]:
    username = os.environ.get("DEFAULT_TEACHER_USER", "admin").strip() or "admin"
    password = os.environ.get("DEFAULT_TEACHER_PASS", "admin123").strip() or "admin123"
    full_name = os.environ.get("DEFAULT_TEACHER_NAME", "Giảng viên quản trị").strip() or "Giảng viên quản trị"
    return username, password, full_name


def teacher_invite_code() -> str:
    return os.environ.get("TEACHER_INVITE_CODE", "GIAOVIEN2026").strip()


def google_oauth_client_id() -> str:
    return (
        os.environ.get("GOOGLE_OAUTH_CLIENT_ID")
        or os.environ.get("GOOGLE_CLIENT_ID")
        or ""
    ).strip()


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
        raise ValueError("Mã xác thực Google không khớp Client ID của ứng dụng này.")
    iss = str(payload.get("iss") or "").strip()
    if iss and iss not in ("accounts.google.com", "https://accounts.google.com"):
        raise ValueError("Nguồn cấp mã xác thực Google không hợp lệ.")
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
