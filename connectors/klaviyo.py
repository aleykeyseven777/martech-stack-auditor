"""
Spine — Klaviyo (ESP) Connector (Sprint 3 / S3-1).

READ-ONLY. Liefert Profile-Schema + Shape. Nutzt den zweiten Connector als Beweis,
dass das Framework traegt (cross-system redundancy).

Modi (SPINE_CONNECTOR_MODE):
  * stub (Default): deterministische Demo-Daten.
  * live:           OAuth-Token + echte Klaviyo-API (JSON:API, revision-Header).

Live benoetigt OAuth-Client (SPINE_OAUTH_KLAVIYO_CLIENT_ID/_SECRET) und ein
abgelegtes Token unter auth_ref (secret://<tenant>/klaviyo).
"""

from __future__ import annotations

from typing import Iterable

from tools.readonly_tools import Entity, Field, PiiClass, Shape
from connectors.base import (AuthError, ConnectorError, ConnectorInfo,
                             ReadOnlyConnector, registry)
from connectors.http import HttpError

KLAVIYO_REVISION = "2024-10-15"

# Bekannte Profil-Attribute (Klaviyo liefert sie als "attributes" im Profil-Objekt)
PROFILE_ATTRS = ["email", "phone_number", "first_name", "last_name", "created",
                 "external_id"]


@registry.register
class KlaviyoConnector(ReadOnlyConnector):
    info = ConnectorInfo(id="klaviyo", version="0.2.0", vendor="klaviyo", kind="ESP")

    def connect(self) -> None:
        if not self.auth_ref:
            raise ConnectorError("Kein auth_ref gesetzt")
        if not self.is_live:
            self._token = f"stub-token::{self.auth_ref}"
            return
        try:
            self._token = self.load_tokens()
        except Exception as e:  # noqa: BLE001
            raise AuthError(f"Klaviyo-Auth fehlgeschlagen: {e}") from e

    def list_entities(self) -> list[Entity]:
        self._require_token()
        return [
            Entity(id="kl::Profile", system_id=self.info.id, name="Profile"),
            Entity(id="kl::List", system_id=self.info.id, name="List"),
        ]

    def list_fields(self, entity: Entity) -> list[Field]:
        self._require_token()
        if not self.is_live:
            names = {
                "Profile": ["id"] + PROFILE_ATTRS,
                "List": ["id", "name", "profile_count"],
            }.get(entity.name, ["id"])
            return self._to_fields(entity, names)

        # Live: JSON:API-Listen-Endpunkt gibt Struktur; Feldkatalog kommt aus
        # einem Beispiel-Objekt (nur Schluessel, keine Werte).
        if entity.name == "Profile":
            data = self._get("/api/profiles/", params={"page[size]": 1})
            attrs = list(data.get("data", [{}])[0].get("attributes", {}).keys()) \
                if data.get("data") else PROFILE_ATTRS
            return self._to_fields(entity, ["id"] + attrs)
        if entity.name == "List":
            data = self._get("/api/lists/", params={"page[size]": 1})
            attrs = list(data.get("data", [{}])[0].get("attributes", {}).keys()) \
                if data.get("data") else ["name"]
            return self._to_fields(entity, ["id"] + attrs)
        return self._to_fields(entity, ["id"])

    def sample_shape(self, field_ref: Field, k: int = 1000) -> Shape:
        self._require_token()
        if not self.is_live:
            if "email" in field_ref.name.lower():
                return Shape(pattern="email", min=8, max=64, k_anon=5)
            return Shape(pattern="text", min=1, max=255, k_anon=10)
        # Klaviyo hat keinen Aggregat-Endpunkt; wir leiten das Muster aus dem
        # Feldnamen ab und lassen distinct/k_anon offen (Datenminimierung).
        return Shape(pattern=_guess_pattern(field_ref.name), k_anon=None)

    def count(self, entity: Entity) -> int:
        self._require_token()
        if not self.is_live:
            return 0
        path = "/api/profiles/" if entity.name == "Profile" else "/api/lists/"
        data = self._get(path, params={"page[size]": 1})
        return int(data.get("meta", {}).get("total", 0))

    # ---- intern ---------------------------------------------------------
    def _to_fields(self, entity: Entity, names: list[str]) -> list[Field]:
        out = []
        for fname in names:
            out.append(Field(
                id=f"{entity.id}::{fname}",
                entity_id=entity.id,
                name=fname,
                logical_name=_logical(entity.name, fname),
                data_type="string",
                pii_class=_classify_pii(fname),
            ))
        return out

    def _get(self, path: str, params: dict | None = None) -> dict:
        url = "https://a.klaviyo.com" + path
        headers = {
            "Authorization": f"Bearer {self._token}",
            "revision": KLAVIYO_REVISION,
            "Accept": "application/json",
        }
        try:
            return self.http.get(url, headers=headers, params=params)
        except HttpError as e:
            if e.status == 401:
                raise AuthError(f"Klaviyo 401: Token ungueltig ({path})") from e
            raise

    def _require_token(self) -> None:
        if self._token is None:
            raise ConnectorError("Nicht verbunden — connect() zuerst aufrufen")


def _classify_pii(field_name: str) -> PiiClass:
    n = field_name.lower()
    if "email" in n:
        return PiiClass.DIRECT
    if "phone" in n:
        return PiiClass.SENSITIVE
    if any(k in n for k in ("name", "created", "external")):
        return PiiClass.QUASI
    return PiiClass.NONE


def _guess_pattern(field_name: str) -> str:
    n = field_name.lower()
    if "email" in n:
        return "email"
    if "phone" in n:
        return "phone"
    if "date" in n or "created" in n:
        return "date"
    return "text"


def _logical(entity_name: str, field_name: str) -> str:
    """Domaenen-neutrale logische Namen -> Grundlage fuer Cross-System-Redundanz."""
    domain = {
        "email": "customer.email",
        "first_name": "customer.name",
        "last_name": "customer.name",
        "phone_number": "customer.phone",
        "external_id": "customer.id",
        "created": "customer.created_at",
    }
    if field_name in domain:
        return domain[field_name]
    return f"{entity_name.lower()}.{field_name.lower()}"
