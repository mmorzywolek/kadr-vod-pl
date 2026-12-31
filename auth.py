"""Multi-user authentication: email/password registration & login, Google OAuth2, 90-day cookies, and TV pairing."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, Request, Response

from db import (
    create_user,
    get_conn,
    get_meta,
    get_user_by_email,
    get_user_by_google_sub,
    get_user_by_id,
    link_google_sub,
    set_meta,
)

COOKIE_NAME = "kadr_session"
OAUTH_STATE_COOKIE = "kadr_oauth_state"
SESSION_TTL_SECONDS = 90 * 24 * 3600  # 90 days
OAUTH_STATE_TTL_SECONDS = 10 * 60
TV_CODE_TTL_SECONDS = 5 * 60
TV_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

_LOGIN_ATTEMPTS: dict[str, list[float]] = {}
_MAX_ATTEMPTS = 12
_WINDOW_SECONDS = 15 * 60

# Pending TV pairing codes: code -> {"created_at": float, "user_id": int | None}
_TV_CODES: dict[str, dict[str, Any]] = {}


def is_google_oauth_enabled() -> bool:
    return bool(
        os.environ.get("GOOGLE_CLIENT_ID", "").strip()
        and os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    )


def is_signup_allowed() -> bool:
    raw = os.environ.get("KADR_ALLOW_SIGNUP", "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


def validate_email(email: str) -> str:
    clean = (email or "").strip().lower()
    if not clean or len(clean) > 254 or not EMAIL_RE.match(clean):
        raise HTTPException(status_code=400, detail="Podaj poprawny adres e-mail.")
    return clean


def validate_new_password(password: str) -> str:
    if not password or len(password) < 8:
        raise HTTPException(status_code=400, detail="Hasło musi mieć co najmniej 8 znaków.")
    if len(password) > 128:
        raise HTTPException(status_code=400, detail="Hasło jest za długie.")
    return password


def hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256$200000${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def _get_signing_key() -> bytes:
    env_secret = os.environ.get("KADR_SECRET_KEY", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    with get_conn() as conn:
        saved = get_meta(conn, "auth_secret_key")
        if isinstance(saved, str) and len(saved) >= 32:
            return saved.encode("utf-8")
        generated = secrets.token_hex(32)
        set_meta(conn, "auth_secret_key", generated)
        return generated.encode("utf-8")


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def create_session_token(user_id: int) -> str:
    payload = {"uid": int(user_id), "exp": int(time.time()) + SESSION_TTL_SECONDS, "v": 2}
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64e(hmac.new(_get_signing_key(), body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def parse_session_token(token: str | None) -> int | None:
    if not token or "." not in token:
        return None
    body, sig = token.split(".", 1)
    expected = _b64e(hmac.new(_get_signing_key(), body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(_b64d(body).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) <= int(time.time()):
        return None
    uid = payload.get("uid")
    return int(uid) if isinstance(uid, int) and uid > 0 else None


def get_request_user(request: Request) -> dict[str, Any] | None:
    uid = parse_session_token(request.cookies.get(COOKIE_NAME))
    if not uid:
        return None
    with get_conn() as conn:
        return get_user_by_id(conn, uid)


def public_user_dict(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "is_admin": user["is_admin"],
    }


def _is_https_request(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    return request.url.scheme == "https" or forwarded_proto == "https"


def get_public_base_url(request: Request) -> str:
    configured = os.environ.get("KADR_PUBLIC_URL", "").strip().rstrip("/")
    if configured:
        return configured
    proto = "https" if _is_https_request(request) else request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}"


def set_session_cookie(response: Response, request: Request, user_id: int) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_session_token(user_id),
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/")


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def check_rate_limit(ip: str) -> None:
    now = time.time()
    recent = [t for t in _LOGIN_ATTEMPTS.get(ip, []) if now - t < _WINDOW_SECONDS]
    _LOGIN_ATTEMPTS[ip] = recent
    if len(recent) >= _MAX_ATTEMPTS:
        raise HTTPException(
            status_code=429,
            detail="Zbyt wiele nieudanych prób. Spróbuj ponownie za kilka minut.",
        )


def record_failed_attempt(ip: str) -> None:
    _LOGIN_ATTEMPTS.setdefault(ip, []).append(time.time())


def clear_attempts(ip: str) -> None:
    _LOGIN_ATTEMPTS.pop(ip, None)


# --- Google OAuth 2.0 ---

def build_google_auth_redirect(request: Request) -> tuple[str, str]:
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    if not client_id or not is_google_oauth_enabled():
        raise HTTPException(status_code=400, detail="Logowanie przez Google nie jest skonfigurowane.")
    state = secrets.token_urlsafe(24)
    redirect_uri = f"{get_public_base_url(request)}/api/auth/google/callback"
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}", state


async def complete_google_oauth(request: Request, code: str) -> dict[str, Any]:
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = f"{get_public_base_url(request)}/api/auth/google/callback"

    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Nie udało się potwierdzić logowania w Google.")
        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise HTTPException(status_code=400, detail="Brak tokenu dostępu z Google.")

        info_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if info_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Nie udało się pobrać danych konta Google.")
        profile = info_resp.json()

    sub = str(profile.get("sub") or "").strip()
    email = str(profile.get("email") or "").strip().lower()
    email_verified = bool(profile.get("email_verified", False))
    name = str(profile.get("name") or "").strip()

    if not sub or not email or not email_verified:
        raise HTTPException(status_code=400, detail="Konto Google wymaga zweryfikowanego adresu e-mail.")

    with get_conn() as conn:
        user = get_user_by_google_sub(conn, sub)
        if user:
            return user
        existing = get_user_by_email(conn, email)
        if existing:
            linked = link_google_sub(conn, existing["id"], sub, name)
            assert linked is not None
            return linked
        if not is_signup_allowed():
            raise HTTPException(status_code=403, detail="Rejestracja nowych kont jest wyłączona.")
        return create_user(conn, email=email, name=name, google_sub=sub)


# --- TV pairing codes ---

def _prune_tv_codes() -> None:
    now = time.time()
    expired = [c for c, data in _TV_CODES.items() if now - data["created_at"] > TV_CODE_TTL_SECONDS]
    for c in expired:
        _TV_CODES.pop(c, None)


def normalize_tv_code(raw: str) -> str:
    return "".join(ch for ch in (raw or "").upper() if ch.isalnum())


def create_tv_code() -> dict[str, Any]:
    _prune_tv_codes()
    if len(_TV_CODES) > 100:
        oldest = sorted(_TV_CODES.items(), key=lambda kv: kv[1]["created_at"])[:50]
        for k, _ in oldest:
            _TV_CODES.pop(k, None)
    code = "".join(secrets.choice(TV_CODE_ALPHABET) for _ in range(6))
    _TV_CODES[code] = {"created_at": time.time(), "user_id": None}
    return {
        "code": code,
        "display": f"{code[:3]}-{code[3:]}",
        "expires_in": TV_CODE_TTL_SECONDS,
    }


def approve_tv_code(raw_code: str, user_id: int) -> bool:
    _prune_tv_codes()
    code = normalize_tv_code(raw_code)
    entry = _TV_CODES.get(code)
    if not entry:
        return False
    entry["user_id"] = int(user_id)
    return True


def claim_tv_code(raw_code: str) -> tuple[str, int | None]:
    """Returns ('approved', user_id), ('pending', None), or ('expired', None)."""
    _prune_tv_codes()
    code = normalize_tv_code(raw_code)
    entry = _TV_CODES.get(code)
    if not entry:
        return "expired", None
    uid = entry.get("user_id")
    if uid is not None:
        _TV_CODES.pop(code, None)
        return "approved", int(uid)
    return "pending", None
