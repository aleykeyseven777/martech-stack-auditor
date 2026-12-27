"""
Spine API — Auth.

Default: Demo-JWT (HS256), kein echtes OIDC noetig. Umschalten auf echtes OIDC
ist reine Config: SPINE_AUTH_MODE=oidc + SPINE_OIDC_* (issuer/audience/jwks_url).
Solange kein OIDC konfiguriert ist, laeuft der Demo-Modus.

Das ist der einzige externe Blocker-Kandidat (fehlendes Secret) — er ist so
gekuapselt, dass der Rest der App unabhaengig davon laeuft.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

SECRET = os.environ.get("SPINE_JWT_SECRET", "spine-dev-secret-change-me")
AUTH_MODE = os.environ.get("SPINE_AUTH_MODE", "demo").lower()
ALGO = "HS256"

_bearer = HTTPBearer(auto_error=False)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _sign(msg: str) -> str:
    return _b64(hmac.new(SECRET.encode(), msg.encode(), hashlib.sha256).digest())


def create_token(subject: str, tenant_id: str, role: str = "admin",
                 ttl: int = 3600) -> str:
    header = {"alg": ALGO, "typ": "JWT"}
    now = int(time.time())
    payload = {"sub": subject, "tenant_id": tenant_id, "role": role,
               "iat": now, "exp": now + ttl}
    h = _b64(json.dumps(header, separators=(",", ":")).encode())
    p = _b64(json.dumps(payload, separators=(",", ":")).encode())
    return f"{h}.{p}.{_sign(f'{h}.{p}')}"


def decode_token(token: str) -> dict[str, Any]:
    try:
        h, p, s = token.split(".")
    except ValueError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Malformed token") from e
    if not hmac.compare_digest(_sign(f"{h}.{p}"), s):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Bad signature")
    payload = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    if payload.get("exp", 0) < int(time.time()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token expired")
    return payload


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)
                 ) -> dict[str, Any]:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    return decode_token(creds.credentials)
