"""
Spine — Salesforce Connector (Sprint 1 / S1-2..S1-4).

READ-ONLY. Nutzt REST-Endpunkte (describe, query), um Metadaten zu holen.
Liefert NIE Kontakt-Rohdaten, sondern nur Feldkatalog + Shape-Aggregate.

Modi (SPINE_CONNECTOR_MODE):
  * stub (Default): deterministische Demo-Daten, keine Credentials noetig.
  * live:           OAuth-Token aus dem Store + echte REST-Calls.

Live benoetigt einen OAuth-Client (SPINE_OAUTH_SALESFORCE_CLIENT_ID/_SECRET) und
ein abgelegtes Token unter auth_ref (secret://<tenant>/salesforce). Der erste
Token wird ueber den Authorize-Flow geholt (siehe connectors/oauth.py).
"""

from __future__ import annotations

import re
from typing import Iterable

from tools.readonly_tools import Entity, Field, PiiClass, Shape
from connectors.base import (AuthError, ConnectorError, ConnectorInfo,
                             ReadOnlyConnector, registry)
from connectors.http import HttpError

DEFAULT_OBJECTS = ["Contact", "Account", "Lead", "CampaignMember"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_SF_TYPE = {
    "string": "string", "email": "string", "phone": "string", "url": "string",
    "id": "string", "boolean": "bool", "int": "int", "double": "float",
    "currency": "float", "date": "date", "datetime": "datetime",
    "picklist": "string", "reference": "string", "textarea": "string",
}


def _classify_pii(field_name: str, sf_type: str = "") -> PiiClass:
    n = field_name.lower()
    t = sf_type.lower()
    if t == "email" or "email" in n:
        return PiiClass.DIRECT
    if any(k in n for k in ("phone", "mobile", "fax", "ssn", "taxid", "iban")):
        return PiiClass.SENSITIVE
    if any(k in n for k in ("name", "birth", "birthdate", "address", "zip", "postal")):
        return PiiClass.QUASI
    return PiiClass.NONE


@registry.register
class SalesforceConnector(ReadOnlyConnector):
    info = ConnectorInfo(id="salesforce", version="0.2.0", vendor="salesforce", kind="CRM")

    def __init__(self, endpoint: str, auth_ref: str, scopes: Iterable[str] = (),
                 **kwargs) -> None:
        super().__init__(endpoint, auth_ref, scopes, **kwargs)
        self._objects: list[str] = list(DEFAULT_OBJECTS)
        self._api_version = "v60.0"
        self._instance_url = endpoint

    # ---- Lifecycle ------------------------------------------------------
    def connect(self) -> None:
        if not self.auth_ref:
            raise ConnectorError("Kein auth_ref gesetzt")
        if not self.is_live:
            self._token = f"stub-token::{self.auth_ref}"
            return
        try:
            self._token = self.load_tokens()
        except Exception as e:  # noqa: BLE001
            raise AuthError(f"Salesforce-Auth fehlgeschlagen: {e}") from e
        try:
            creds = self.secrets.resolve(self.auth_ref)
            self._instance_url = creds.get("instance_url", self._instance_url).rstrip("/")
        except KeyError:
            pass

    # ---- Discovery ------------------------------------------------------
    def list_entities(self) -> list[Entity]:
        self._require_token()
        if not self.is_live:
            return [Entity(id=f"sf::{o}", system_id=self.info.id, name=o)
                    for o in self._objects]
        data = self._get(f"/services/data/{self._api_version}/sobjects")
        available = {o["name"] for o in data.get("sobjects", []) if o.get("queryable")}
        objs = [o for o in self._objects if o in available]
        if not objs:
            raise ConnectorError(f"Keines der Zielobjekte vorhanden: {self._objects}")
        return [Entity(id=f"sf::{o}", system_id=self.info.id, name=o) for o in objs]

    def list_fields(self, entity: Entity) -> list[Field]:
        self._require_token()
        obj = entity.name
        if not self.is_live:
            names = {
                "Contact": ["Id", "Email", "FirstName", "LastName", "Phone", "AccountId"],
                "Account": ["Id", "Name", "BillingPostalCode", "Website"],
                "Lead": ["Id", "Email", "LastName", "Company", "Status"],
                "CampaignMember": ["Id", "LeadId", "ContactId", "CampaignId", "Status"],
            }.get(obj, ["Id"])
            return self._to_fields(entity, [(n, "string") for n in names])
        data = self._get(f"/services/data/{self._api_version}/sobjects/{obj}/describe")
        pairs = [(f["name"], f.get("type", "")) for f in data.get("fields", [])]
        return self._to_fields(entity, pairs)

    def sample_shape(self, field_ref: Field, k: int = 1000) -> Shape:
        self._require_token()
        if not self.is_live:
            if "email" in field_ref.name.lower():
                return Shape(pattern="email", min=8, max=64, k_anon=5)
            return Shape(pattern="text", min=1, max=255, k_anon=10)
        obj = field_ref.entity_id.split("::")[-1]
        fname = field_ref.name
        soql = f"SELECT COUNT(Id), COUNT_DISTINCT({fname}) FROM {obj}"
        try:
            data = self._get(f"/services/data/{self._api_version}/query",
                             params={"q": soql})
        except HttpError as e:
            if e.status == 400:
                return Shape(pattern=_guess_pattern(fname), k_anon=None)
            raise
        rows = data.get("records", [{}])
        distinct = None
        if rows:
            expr = rows[0].get("expr0")
            distinct = int(expr) if isinstance(expr, (int, float)) else None
        return Shape(pattern=_guess_pattern(fname), distinct_est=distinct, k_anon=None)

    def count(self, entity: Entity) -> int:
        self._require_token()
        if not self.is_live:
            return 0
        data = self._get(f"/services/data/{self._api_version}/query",
                         params={"q": f"SELECT COUNT() FROM {entity.name}"})
        return int(data.get("totalSize", 0))

    # ---- intern ---------------------------------------------------------
    def _to_fields(self, entity: Entity, pairs: list[tuple[str, str]]) -> list[Field]:
        out = []
        for fname, ftype in pairs:
            out.append(Field(
                id=f"{entity.id}::{fname}",
                entity_id=entity.id,
                name=fname,
                logical_name=_logical(entity.name, fname),
                data_type=_SF_TYPE.get(ftype.lower(), "string"),
                pii_class=_classify_pii(fname, ftype),
            ))
        return out

    def _get(self, path: str, params: dict | None = None) -> dict:
        url = self._instance_url + path
        headers = {"Authorization": f"Bearer {self._token}"}
        try:
            return self.http.get(url, headers=headers, params=params)
        except HttpError as e:
            if e.status == 401:
                raise AuthError(f"Salesforce 401: Token ungueltig ({path})") from e
            raise

    def _require_token(self) -> None:
        if self._token is None:
            raise ConnectorError("Nicht verbunden — connect() zuerst aufrufen")


def _guess_pattern(field_name: str) -> str:
    n = field_name.lower()
    if "email" in n:
        return "email"
    if "phone" in n or "mobile" in n:
        return "phone"
    if n.endswith("id") or n == "id":
        return "id"
    if "date" in n:
        return "date"
    return "text"


def _logical(sobject: str, field_name: str) -> str:
    """Mappt ein Salesforce-Feld auf einen domaenen-neutralen logischen Namen."""
    domain = {
        "Email": "customer.email",
        "FirstName": "customer.name",
        "LastName": "customer.name",
        "Name": "customer.name",
        "Phone": "customer.phone",
        "Id": "customer.id",
        "BillingPostalCode": "customer.postal_code",
        "Company": "customer.company",
        "CreatedDate": "customer.created_at",
    }
    if field_name in domain:
        return domain[field_name]
    return f"{sobject.lower()}.{field_name.lower()}"
