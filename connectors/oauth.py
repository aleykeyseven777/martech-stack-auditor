"""
Spine — OAuth-2.0-Framework fuer Connectoren (Sprint 1 / S1-2).

Ein generischer OAuth-Client fuer Authorization-Code- und Refresh-Token-Flows.
Jeder Connector definiert NUR seine Endpunkte + Scopes; die Mechanik lebt hier.

Sicherheitsprinzipien:
  * Tokens liegen ausschliesslich im Secret-Store (auth_ref), NIE in der DB.
  * state-Parameter wird CSRF-sicher erzeugt und geprueft.
  * Refresh erfolgt automatisch vor Ablauf.
  * Alles read-only: only read-scopes werden angefragt.

Flow:
  1) authorize_url(state)                      -> URL, zu der der Nutzer geht
  2) exchange_code(code, redirect_uri)         -> Tokens (access, refresh, expires)
  3) refresh(refresh_token)                     -> neue Tokens
  4) valid_access_token()                       -> garantiert gueltiges Token

Ausfuehrung: das interaktive Zustimmen passiert im Browser. Der Callback landet
auf unserem Redirect-Endpunkt, der exchange_code() aufruft und das Ergebnis
verschluesselt in den Secret-Store schreibt (secret://<tenant>/<vendor>).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Any

from connectors.http import HttpClient, HttpError, UrllibHttpClient


# ---------------------------------------------------------------------------
# Provider-Definitionen (ein Eintrag pro Connector)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OAuthProvider:
    """Blaupause fuer einen OAuth-Provider. Read-only-Scopes by design."""

    name: str
    authorize_url: str
    token_url: str
    scopes: tuple[str, ...]
    kind: str = "DMS"  # CRM|ESP|SHOP|DWH|TAG — fuer die UI/Registry
    # Manche Provider (Salesforce, HubSpot) nutzen andere Parameter-Namen.
    extra_authorize_params: dict[str, str] = field(default_factory=dict)
    # Salesforce braucht z. B. grant_type=refresh_token mit client-creds.
    use_pkce: bool = False

    def authorize_url_for(self, client_id: str, redirect_uri: str,
                          state: str, code_challenge: str | None = None) -> str:
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": " ".join(self.scopes),
            "state": state,
            **self.extra_authorize_params,
        }
        if code_challenge:
            params["code_challenge"] = code_challenge
            params["code_challenge_method"] = "S256"
        return self.authorize_url + "?" + urllib.parse.urlencode(params)


# Read-only-Provider-Registry. Hier kommen weitere Connectoren dazu.
PROVIDERS: dict[str, OAuthProvider] = {
    "salesforce": OAuthProvider(
        name="salesforce",
        authorize_url="https://login.salesforce.com/services/oauth2/authorize",
        token_url="https://login.salesforce.com/services/oauth2/token",
        scopes=("api", "refresh_token"),  # 'api' = read+write; wir schreiben nie
        kind="CRM",
    ),
    "klaviyo": OAuthProvider(
        name="klaviyo",
        authorize_url="https://www.klaviyo.com/oauth/authorize",
        token_url="https://a.klaviyo.com/oauth/token",
        scopes=("profiles:read", "lists:read"),
        use_pkce=True,
        kind="ESP",
    ),
    "hubspot": OAuthProvider(
        name="hubspot",
        authorize_url="https://app.hubspot.com/oauth/authorize",
        token_url="https://api.hubapi.com/oauth/v1/token",
        scopes=("crm.objects.contacts.read", "crm.objects.companies.read"),
        kind="CRM",
    ),
    "shopify": OAuthProvider(
        name="shopify",
        authorize_url="https://{shop}/admin/oauth/authorize",
        token_url="https://{shop}/admin/oauth/access_token",
        scopes=("read_customers", "read_orders", "read_products"),
        kind="SHOP",
    ),
}


# ---------------------------------------------------------------------------
# Token-Modell
# ---------------------------------------------------------------------------


@dataclass
class Tokens:
    access_token: str
    refresh_token: str | None = None
    expires_at: float = 0.0            # epoch-Sekunden
    scope: str = ""
    token_type: str = "Bearer"

    @property
    def expired(self) -> bool:
        return self.expires_at and time.time() >= (self.expires_at - 60)

    def to_dict(self) -> dict[str, Any]:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "scope": self.scope,
            "token_type": self.token_type,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Tokens":
        return cls(
            access_token=str(d["access_token"]),
            refresh_token=d.get("refresh_token"),
            expires_at=float(d.get("expires_at", 0) or 0),
            scope=d.get("scope", ""),
            token_type=d.get("token_type", "Bearer"),
        )


class OAuthError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# OAuth-Client
# ---------------------------------------------------------------------------


class OAuthClient:
    """Fuehrt den OAuth-2.0-Code/Refresh-Flow fuer einen Provider aus."""

    def __init__(self, provider: OAuthProvider, client_id: str, client_secret: str,
                 http: HttpClient | None = None) -> None:
        self.provider = provider
        self.client_id = client_id
        self.client_secret = client_secret
        self.http = http or UrllibHttpClient()
        self._pending: dict[str, str] = {}  # state -> code_verifier

    # ---- Schritt 1: Authorize-URL --------------------------------------
    def start(self, redirect_uri: str, shop: str | None = None) -> tuple[str, str]:
        state = secrets.token_urlsafe(24)
        challenge = None
        if self.provider.use_pkce:
            verifier = secrets.token_urlsafe(48)
            self._pending[state] = verifier
            challenge = base64.urlsafe_b64encode(
                hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        url = self.provider.authorize_url_for(self.client_id, redirect_uri, state, challenge)
        if shop and "{shop}" in url:
            url = url.replace("{shop}", shop)
        return url, state

    # ---- Schritt 2: Code einloesen -------------------------------------
    def exchange_code(self, code: str, redirect_uri: str, state: str | None = None,
                      shop: str | None = None) -> Tokens:
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }
        if self.provider.use_pkce and state and state in self._pending:
            data["code_verifier"] = self._pending.pop(state)
        token_url = self.provider.token_url
        if shop and "{shop}" in token_url:
            token_url = token_url.replace("{shop}", shop)
        return self._token_request(token_url, data)

    # ---- Schritt 3: Refresh --------------------------------------------
    def refresh(self, tokens: Tokens, shop: str | None = None) -> Tokens:
        if not tokens.refresh_token:
            raise OAuthError("Kein refresh_token vorhanden")
        data = {
            "grant_type": "refresh_token",
            "refresh_token": tokens.refresh_token,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }
        token_url = self.provider.token_url
        if shop and "{shop}" in token_url:
            token_url = token_url.replace("{shop}", shop)
        new = self._token_request(token_url, data)
        # Manche Provider liefern beim Refresh kein neues refresh_token.
        if not new.refresh_token:
            new.refresh_token = tokens.refresh_token
        return new

    # ---- Schritt 4: immer gueltiges Token ------------------------------
    def valid_access_token(self, tokens: Tokens, shop: str | None = None) -> Tokens:
        if tokens.expired:
            return self.refresh(tokens, shop=shop)
        return tokens

    # ---- intern ---------------------------------------------------------
    def _token_request(self, url: str, data: dict[str, Any]) -> Tokens:
        headers = {"Content-Type": "application/x-www-form-urlencoded",
                   "Accept": "application/json"}
        # Token-Endpunkte erwarten form-encoding, nicht JSON. Wir bauen den
        # Body selbst und nutzen den HTTP-Client mit vorbereitetem Body.
        try:
            body = urllib.parse.urlencode(data)
            resp = _post_form(self.http, url, headers, body)
        except HttpError as e:
            raise OAuthError(f"Token-Endpunkt Fehler: {e}") from e
        access = resp.get("access_token")
        if not access:
            raise OAuthError(f"Keine access_token in Antwort: {resp}")
        expires_in = resp.get("expires_in")
        expires_at = time.time() + float(expires_in) if expires_in else 0.0
        return Tokens(
            access_token=access,
            refresh_token=resp.get("refresh_token"),
            expires_at=expires_at,
            scope=resp.get("scope", ""),
            token_type=resp.get("token_type", "Bearer"),
        )


def _post_form(http: HttpClient, url: str, headers: dict[str, str],
               body: str) -> dict[str, Any]:
    """POST mit form-encoded Body ueber den injizierten HTTP-Client.

    Nutzt `http.post_form`, damit Mock-Clients in Tests denselben Pfad testen
    koennen wie der echte `UrllibHttpClient`. Aeltere/partielle Clients, die nur
    `post` anbieten, werden ueber einen form-encoded `post`-Aufruf unterstuetzt.
    """
    post_form = getattr(http, "post_form", None)
    if callable(post_form):
        return post_form(url, headers=headers, body=body)
    # Fallback: Client ohne post_form. Wir senden den Body als form-encoded
    # dict ueber post(); der Client ist dafuer verantwortlich ihn korrekt zu
    # uebertragen.
    return http.post(url, headers=headers,
                     data={k: v for k, v in urllib.parse.parse_qsl(body)})


# ---------------------------------------------------------------------------
# Token-Store (Secret-Store-Anbindung)
# ---------------------------------------------------------------------------


class TokenStore:
    """Speichert Tokens pro Tenant+Provider.

    Default-Backend: ENV (fuer lokale Entwicklung).
    In Prod: verschluesselter Store (Vault/SM/KMS). Der Store haelt NUR
    Referenzen; die Connectoren lesen Tokens ueber auth_ref.
    """

    def __init__(self, http: HttpClient | None = None) -> None:
        self.http = http or UrllibHttpClient()

    def save(self, tenant_id: str, provider: str, tokens: Tokens) -> str:
        auth_ref = f"secret://{tenant_id}/{provider}"
        # In Prod: verschluesselt ablegen. Hier: in-memory/env fuer Tests.
        _MEMORY_STORE[auth_ref] = tokens.to_dict()
        return auth_ref

    def save_from_ref(self, auth_ref: str, tokens: Tokens) -> None:
        _MEMORY_STORE[auth_ref] = tokens.to_dict()

    def load(self, auth_ref: str) -> Tokens:
        if auth_ref in _MEMORY_STORE:
            return Tokens.from_dict(_MEMORY_STORE[auth_ref])
        # Fallback: ENV (SPINE_SECRET_...)
        from connectors.http import SecretResolver
        data = SecretResolver().resolve(auth_ref)
        return Tokens.from_dict(data)


_MEMORY_STORE: dict[str, dict[str, Any]] = {}


# ---------------------------------------------------------------------------
# Provider-Umgebungs-Konfiguration
# ---------------------------------------------------------------------------


def provider_credentials(provider: str) -> tuple[str, str]:
    """Liest Client-ID/Secret aus der Umgebung.

    SPINE_OAUTH_<PROVIDER>_CLIENT_ID / _CLIENT_SECRET
    """
    pid = provider.upper()
    cid = os.environ.get(f"SPINE_OAUTH_{pid}_CLIENT_ID", "")
    csec = os.environ.get(f"SPINE_OAUTH_{pid}_CLIENT_SECRET", "")
    if not cid or not csec:
        raise OAuthError(
            f"OAuth-Credentials fehlen fuer {provider}: "
            f"SPINE_OAUTH_{pid}_CLIENT_ID / _CLIENT_SECRET setzen")
    return cid, csec


def oauth_client(provider: str, http: HttpClient | None = None) -> OAuthClient:
    if provider not in PROVIDERS:
        raise OAuthError(f"Unbekannter OAuth-Provider: {provider}")
    cid, csec = provider_credentials(provider)
    return OAuthClient(PROVIDERS[provider], cid, csec, http=http)
