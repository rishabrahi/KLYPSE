"""Security utilities: password hashing, JWT verification, encryption, signed URLs, SSRF protection."""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import socket
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status

from app.core.config import get_settings


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def _fernet() -> Fernet:
    settings = get_settings()
    raw = settings.TOKEN_ENCRYPTION_KEY or settings.JWT_SECRET
    digest = hashlib.sha256(raw.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def create_access_token(user_id: str, email: str, extra: dict[str, Any] | None = None) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "role": "authenticated",
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(user_id: str, email: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "type": "refresh",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_jwt(token: str) -> dict[str, Any]:
    settings = get_settings()
    errors: list[str] = []

    # 1. Try Supabase JWT secret first if configured (Mode A)
    if settings.SUPABASE_JWT_SECRET:
        try:
            claims = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
            claims["_auth_provider"] = "supabase"
            return claims
        except jwt.PyJWTError as exc:
            errors.append(f"supabase_hs256:{exc}")

    # 2. Try Supabase JWKS if SUPABASE_URL is set and token uses asymmetric alg
    if settings.SUPABASE_URL:
        try:
            header = jwt.get_unverified_header(token)
            alg = header.get("alg", "")
            if alg in {"RS256", "ES256"}:
                jwks_url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
                jwk_client = jwt.PyJWKClient(jwks_url)
                signing_key = jwk_client.get_signing_key_from_jwt(token)
                claims = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=[alg],
                    options={"verify_aud": False},
                )
                claims["_auth_provider"] = "supabase"
                return claims
        except Exception as exc:
            errors.append(f"supabase_jwks:{exc}")

    # 3. Try local Mode B JWT secret
    try:
        claims = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
            options={"verify_aud": False},
        )
        claims["_auth_provider"] = "local"
        return claims
    except jwt.PyJWTError as exc:
        errors.append(f"local:{exc}")

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def sign_media_token(resource_id: str, purpose: str, expires_seconds: int = 3600) -> str:
    settings = get_settings()
    exp = int((datetime.now(timezone.utc) + timedelta(seconds=expires_seconds)).timestamp())
    msg = f"{purpose}:{resource_id}:{exp}".encode("utf-8")
    sig = hmac.new(settings.JWT_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def verify_media_token(resource_id: str, purpose: str, token: str) -> bool:
    settings = get_settings()
    try:
        exp_str, sig = token.split(".", 1)
        exp = int(exp_str)
    except ValueError:
        return False
    if exp < int(datetime.now(timezone.utc).timestamp()):
        return False
    msg = f"{purpose}:{resource_id}:{exp}".encode("utf-8")
    expected = hmac.new(settings.JWT_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def _is_forbidden_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_external_url(raw_url: str, *, resolve_dns: bool = True) -> str:
    """Validate an external HTTP/HTTPS URL with SSRF protections."""
    candidate = raw_url.strip()
    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("URL must begin with http:// or https://.")
    if not parsed.hostname:
        raise ValueError("URL must contain a valid hostname.")
    if parsed.username or parsed.password:
        raise ValueError("Embedded credentials in URLs are not permitted.")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or hostname.endswith(".local"):
        raise ValueError("Local or internal network URLs are not permitted.")

    try:
        if _is_forbidden_ip(hostname):
            raise ValueError("Private or reserved IP addresses are not permitted.")
    except ValueError as exc:
        if "not permitted" in str(exc):
            raise

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
            for info in infos:
                ip_addr = info[4][0]
                if _is_forbidden_ip(ip_addr):
                    raise ValueError("Resolved host points to a restricted internal IP range.")
        except socket.gaierror:
            # Allow offline validation when DNS is unavailable in isolated tests,
            # while still blocking explicit IP literals & localhost above.
            pass

    return candidate
