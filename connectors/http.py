"""
Spine — HTTP-Schicht fuer Connectoren (Sprint 1).

Eine duenne, testbare Huelle um HTTP-Requests. KEIN SDK-Zwang.
Auth kommt aus dem Secret-Store (auth_ref), niemals aus der DB im Klartext.

Design:
  * `HttpClient` ist minimal (get/post) und injizierbar -> in Tests mockbar.
  * `SecretResolver` loest "secret://..." Referenzen auf (ENV / Vault / AWS SM).
  * Standardbibliothek (urllib) als Default, damit keine harte Dependency noetig ist.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol


class HttpError(RuntimeError):
    def __init__(self, status: int, url: str, body: str = "") -> None:
        super().__init__(f"HTTP {status} bei {url}: {body[:200]}")
        self.status = status
        self.url = url
        self.body = body


class HttpClient(Protocol):
    def get(self, url: str, headers: dict[str, str] | None = None,
            params: dict[str, Any] | None = None) -> dict[str, Any]: ...
    def post(self, url: str, headers: dict[str, str] | None = None,
             data: dict[str, Any] | None = None) -> dict[str, Any]: ...
    def post_form(self, url: str, headers: dict[str, str] | None = None,
                  body: str = "") -> dict[str, Any]: ...


class UrllibHttpClient:
    """Default-Implementierung auf Basis der Standardbibliothek."""

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout

    def _request(self, method: str, url: str, headers: dict[str, str] | None,
                 params: dict[str, Any] | None, data: dict[str, Any] | None) -> dict[str, Any]:
        if params:
            url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        body = json.dumps(data).encode("utf-8") if data is not None else None
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("Accept", "application/json")
        if body is not None:
            req.add_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:  # noqa: PERF203
            raise HttpError(e.code, url, e.read().decode("utf-8", "ignore")) from e
        except urllib.error.URLError as e:
            raise HttpError(0, url, str(e.reason)) from e

    def get(self, url, headers=None, params=None):
        return self._request("GET", url, headers, params, None)

    def post(self, url, headers=None, data=None):
        return self._request("POST", url, headers, None, data)

    def post_form(self, url: str, headers: dict[str, str] | None = None,
                  body: str = "") -> dict[str, Any]:
        """POST mit bereits form-encoded Body (application/x-www-form-urlencoded).

        OAuth-Token-Endpunkte erwarten form-encoding, nicht JSON. Der Body wird
        roh gesendet, damit auch ein injizierter (Test-)Client ihn beobachten kann.
        """
        req = urllib.request.Request(url, data=body.encode("utf-8"), method="POST")
        req.add_header("Accept", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raise HttpError(e.code, url, e.read().decode("utf-8", "ignore")) from e
        except urllib.error.URLError as e:
            raise HttpError(0, url, str(e.reason)) from e


# ---------------------------------------------------------------------------
# Secret-Aufloesung
# ---------------------------------------------------------------------------


class SecretResolver:
    """Loest 'secret://<name>' auf.

    Reihenfolge:
      1. ENV-Variable SPINE_SECRET_<NAME_UPPER>       (z. B. SPINE_SECRET_SALESFORCE)
      2. ENV-Variable <NAME_UPPER>
    In Prod: hier Vault / AWS Secrets Manager einhaengen.
    """

    def resolve(self, auth_ref: str) -> dict[str, str]:
        if not auth_ref.startswith("secret://"):
            raise ValueError(f"auth_ref muss mit 'secret://' beginnen: {auth_ref}")
        name = auth_ref[len("secret://"):].replace("/", "_")
        for key in (f"SPINE_SECRET_{name.upper()}", name.upper()):
            val = os.environ.get(key)
            if val:
                try:
                    parsed = json.loads(val)
                    if isinstance(parsed, dict):
                        return {str(k): str(v) for k, v in parsed.items()}
                except json.JSONDecodeError:
                    pass
                return {"token": val}
        raise KeyError(f"Secret nicht gefunden fuer {auth_ref} "
                       f"(erwartet ENV SPINE_SECRET_{name.upper()})")


# ---------------------------------------------------------------------------
# Modus-Umschaltung: stub (Default) vs live
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConnectorMode:
    """'stub' = deterministische Demo-Daten. 'live' = echte API-Calls.

    Umstellen:  SPINE_CONNECTOR_MODE=live
    """

    name: str = "stub"

    @classmethod
    def from_env(cls) -> "ConnectorMode":
        return cls(os.environ.get("SPINE_CONNECTOR_MODE", "stub").lower())

    @property
    def is_live(self) -> bool:
        return self.name == "live"
