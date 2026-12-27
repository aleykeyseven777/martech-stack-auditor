"""
Spine — Connector-Framework (Sprint 1 / S1-1).

Jeder Connector ist ein Adapter gegen ein Fremdsystem. Er ist READ-ONLY und liefert
ausschliesslich Metadaten (Schemata, Counts, Sample-Shapes — NIE Rohwerte).

Ein neuer Connector = Adapter-Klasse + Registry-Zeile. Kein Sonderfall im Kern.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable

from tools.readonly_tools import Entity, Field, Shape, System
from connectors.http import (ConnectorMode, HttpClient, SecretResolver,
                             UrllibHttpClient)


@dataclass(frozen=True)
class ConnectorInfo:
    id: str
    version: str
    vendor: str
    kind: str  # CRM|ESP|SHOP|DWH|TAG


class AuthError(RuntimeError):
    """Fehler bei OAuth / Token."""


class ConnectorError(RuntimeError):
    """Allgemeiner Connector-Fehler (Netzwerk, Rate-Limit, Schema)."""


class ReadOnlyConnector(ABC):
    """Basis fuer alle Connectoren.

    Vertrag:
      * NUR lesen. Keine write/update/delete-Methode.
      * NUR Metadaten. sample_shape liefert ein Aggregat (Shape), nie Werte.
      * Fehler werfen ConnectorError/AuthError, nie stillschweigend schlucken.
    """

    info: ConnectorInfo

    def __init__(self, endpoint: str, auth_ref: str, scopes: Iterable[str] = (),
                 http: HttpClient | None = None,
                 secrets: SecretResolver | None = None,
                 mode: ConnectorMode | None = None) -> None:
        self.endpoint = endpoint
        self.auth_ref = auth_ref
        self.scopes = list(scopes)
        self._token: str | None = None
        self.http: HttpClient = http or UrllibHttpClient()
        self.secrets: SecretResolver = secrets or SecretResolver()
        self.mode: ConnectorMode = mode or ConnectorMode.from_env()

    @property
    def is_live(self) -> bool:
        return self.mode.is_live

    # ---- OAuth-Hilfe ----------------------------------------------------
    def load_tokens(self):
        """Laedt (und erneuert bei Bedarf) OAuth-Tokens aus dem Store.

        Genutzt von Connectoren im Live-Modus. Gibt das access_token zurueck
        und aktualisiert den Store bei Refresh.
        """
        from connectors.oauth import TokenStore, oauth_client
        store = TokenStore(http=self.http)
        tokens = store.load(self.auth_ref)
        client = oauth_client(self.info.vendor, http=self.http)
        tokens = client.valid_access_token(tokens)
        store.save_from_ref(self.auth_ref, tokens)
        return tokens.access_token

    # ---- Lifecycle ------------------------------------------------------
    @abstractmethod
    def connect(self) -> None:
        """OAuth-Flow abschliessen / Token laden. Wirft AuthError."""

    def disconnect(self) -> None:
        self._token = None

    # ---- Discovery ------------------------------------------------------
    @abstractmethod
    def list_entities(self) -> list[Entity]:
        """Entitaeten (Kunde, Order, Product)."""

    @abstractmethod
    def list_fields(self, entity: Entity) -> list[Field]:
        """Feldkatalog einer Entitaet."""

    @abstractmethod
    def sample_shape(self, field_ref: Field, k: int = 1000) -> Shape:
        """NUR Aggregat. Darf strukturell keine Werte zurueckgeben."""

    @abstractmethod
    def count(self, entity: Entity) -> int:
        """Zeilenzahl (Schaetzung erlaubt)."""

    def as_system(self) -> System:
        return System(id=self.info.id, vendor=self.info.vendor, kind=self.info.kind)


class ConnectorRegistry:
    """In-Memory-Registry. In Prod: liest aus connector_registry-Tabelle."""

    def __init__(self) -> None:
        self._classes: dict[str, type[ReadOnlyConnector]] = {}

    def register(self, cls: type[ReadOnlyConnector]) -> type[ReadOnlyConnector]:
        self._classes[cls.info.id] = cls
        return cls

    def get(self, connector_id: str) -> type[ReadOnlyConnector]:
        if connector_id not in self._classes:
            raise ConnectorError(f"Unbekannter Connector: {connector_id}")
        return self._classes[connector_id]

    def available(self) -> list[ConnectorInfo]:
        return [cls.info for cls in self._classes.values()]


registry = ConnectorRegistry()
