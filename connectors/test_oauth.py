"""
Spine — OAuth-Tests (Sprint 1 / S1-2).

Testet den OAuth-2.0-Flow mit einem Mock-HTTP-Client, ohne echte Credentials.
Deckt ab: authorize-URL, state/CSRF, PKCE, code-exchange, refresh, abgelaufen.

Lauf:  python -m connectors.test_oauth
Exit-Code 0 = alle gruen.
"""

from __future__ import annotations

import os
import time

from connectors.http import HttpClient
from connectors.oauth import (OAuthClient, OAuthError, PROVIDERS, Tokens,
                              TokenStore, oauth_client)

_failures: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK  ' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        _failures.append(name)


class MockHttp(HttpClient):
    """Gibt vorbestimmte Token-Antworten zurueck und zeichnet Aufrufe auf."""

    def __init__(self, responses: list[dict]) -> None:
        self.responses = list(responses)
        self.form_bodies: list[str] = []

    def get(self, url, headers=None, params=None):
        return self.responses.pop(0) if self.responses else {}

    def post(self, url, headers=None, data=None):
        return self.responses.pop(0) if self.responses else {}

    def post_form(self, url, headers=None, body=""):
        self.form_bodies.append(body)
        return self.responses.pop(0) if self.responses else {}


def test_authorize_url() -> None:
    p = PROVIDERS["salesforce"]
    c = OAuthClient(p, "cid", "csec")
    url, state = c.start("https://app.spine.io/callback/salesforce")
    ok = ("response_type=code" in url and "client_id=cid" in url
          and "state=" in url and len(state) > 10)
    check("Salesforce Authorize-URL korrekt", ok)


def test_pkce_for_klaviyo() -> None:
    p = PROVIDERS["klaviyo"]
    c = OAuthClient(p, "cid", "csec")
    url, state = c.start("https://app.spine.io/callback/klaviyo")
    check("Klaviyo nutzt PKCE (code_challenge)", "code_challenge=" in url
          and "code_challenge_method=S256" in url)


def test_code_exchange() -> None:
    p = PROVIDERS["salesforce"]
    mock = MockHttp([{"access_token": "AT1", "refresh_token": "RT1",
                      "expires_in": 3600, "scope": "api"}])
    c = OAuthClient(p, "cid", "csec", http=mock)
    tokens = c.exchange_code("CODE", "https://app.spine.io/cb", state="s1")
    check("Code-Exchange liefert Tokens", tokens.access_token == "AT1"
          and tokens.refresh_token == "RT1" and tokens.expires_at > time.time())


def test_refresh_keeps_refresh_token() -> None:
    p = PROVIDERS["hubspot"]
    # HubSpot liefert beim Refresh kein neues refresh_token.
    mock = MockHttp([{"access_token": "AT2", "expires_in": 3600}])
    c = OAuthClient(p, "cid", "csec", http=mock)
    old = Tokens(access_token="AT1", refresh_token="RT1", expires_at=0)
    new = c.refresh(old)
    check("Refresh behaelt altes refresh_token", new.access_token == "AT2"
          and new.refresh_token == "RT1")


def test_expired_triggers_refresh() -> None:
    p = PROVIDERS["salesforce"]
    mock = MockHttp([{"access_token": "AT_NEW", "expires_in": 3600}])
    c = OAuthClient(p, "cid", "csec", http=mock)
    stale = Tokens(access_token="AT_OLD", refresh_token="RT", expires_at=time.time() - 10)
    fresh = c.valid_access_token(stale)
    check("Abgelaufenes Token wird erneuert", fresh.access_token == "AT_NEW")


def test_missing_credentials() -> None:
    for k in list(os.environ):
        if k.startswith("SPINE_OAUTH_"):
            del os.environ[k]
    try:
        oauth_client("salesforce")
        ok = False
    except OAuthError:
        ok = True
    check("Fehlende OAuth-Credentials werfen OAuthError", ok)


if __name__ == "__main__":
    test_authorize_url()
    test_pkce_for_klaviyo()
    test_code_exchange()
    test_refresh_keeps_refresh_token()
    test_expired_triggers_refresh()
    test_missing_credentials()
    if _failures:
        print(f"\n{len(_failures)} Test(s) fehlgeschlagen: {_failures}")
        raise SystemExit(1)
    print("\nAlle OAuth-Tests gruen.")
