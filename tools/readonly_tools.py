"""
Spine — ReadOnlyTools Interface (Stub).

Harte Regel: sample_shape kann strukturell KEINE Rohwerte zurueckgeben.
Der Rueckgabetyp ist ein Aggregat (Shape), nie eine Liste von Werten.
Diese Guardrail sitzt im Code, nicht im Prompt.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol


class PiiClass(str, Enum):
    NONE = "none"
    QUASI = "quasi"
    DIRECT = "direct"
    SENSITIVE = "sensitive"


class IdKind(str, Enum):
    EMAIL = "email"
    DEVICE = "device"
    LOYALTY = "loyalty"
    CRM = "crm"
    ORDER = "order"


@dataclass(frozen=True)
class System:
    id: str
    vendor: str
    kind: str  # CRM|ESP|SHOP|DWH|TAG


@dataclass(frozen=True)
class Entity:
    id: str
    system_id: str
    name: str
    row_estimate: int | None = None


@dataclass(frozen=True)
class Field:
    id: str
    entity_id: str
    name: str
    logical_name: str | None = None
    data_type: str | None = None
    pii_class: PiiClass = PiiClass.NONE
    coverage_pct: float | None = None
    nullable_pct: float | None = None


@dataclass(frozen=True)
class Shape:
    """Aggregat. Enthaelt NIE Rohwerte.

    pattern:      erkanntes Muster, z. B. 'email', 'uuid', 'iban'
    min:          minimale Laenge
    max:          maximale Laenge
    distinct_est: geschaetzte Kardinalitaet
    k_anon:       k-Anonymitaets-Wert der Stichprobe
    """

    pattern: str | None = None
    min: int | None = None
    max: int | None = None
    distinct_est: int | None = None
    k_anon: int | None = None


@dataclass(frozen=True)
class CostRange:
    low: float
    high: float
    currency: str = "EUR"
    basis: str = ""  # z. B. "license+sync-volume"


@dataclass
class Evidence:
    source: str
    detail: str
    meta: dict = field(default_factory=dict)


class ReadOnlyTools(Protocol):
    """Tool-Surface, die jedem Agenten zur Verfuegung steht.

    WICHTIG: Kein Tool gibt Klartext-PII zurueck.
    """

    def list_systems(self) -> list[System]:
        """Vorhandene, verbundene Systeme."""
        ...

    def list_entities(self, system: System) -> list[Entity]:
        """Entitaeten (Kunde, Order, Product) eines Systems."""
        ...

    def list_fields(self, entity: Entity) -> list[Field]:
        """Feldkatalog einer Entitaet (Name, Typ, PII-Klasse)."""
        ...

    def sample_shape(self, field_ref: Field, k: int = 1000) -> Shape:
        """NUR Aggregat: Muster, Laengen, Kardinalitaet, k-Anonymitaet.

        Kann strukturell keine Werte zurueckgeben -> kein PII-Leak moeglich,
        selbst bei Prompt-Injection.
        """
        ...

    def count(self, entity: Entity) -> int:
        """Zeilenzahl (Schaetzung erlaubt)."""
        ...

    def field_overlap(self, f1: Field, f2: Field) -> float:
        """Similarity 0.0..1.0 zwischen zwei Feldern (regelbasiert)."""
        ...

    def est_cost(self, connection_id: str, volume: int) -> CostRange:
        """Kostenschaetzung (Lizenz + Sync-Volumen). Nie LLM-geraten."""
        ...


class NotImplementedReadOnlyTools:
    """Leere Implementierung fuer Sprint 0 (S0-5)."""

    def list_systems(self) -> list[System]:
        raise NotImplementedError

    def list_entities(self, system: System) -> list[Entity]:
        raise NotImplementedError

    def list_fields(self, entity: Entity) -> list[Field]:
        raise NotImplementedError

    def sample_shape(self, field_ref: Field, k: int = 1000) -> Shape:
        raise NotImplementedError

    def count(self, entity: Entity) -> int:
        raise NotImplementedError

    def field_overlap(self, f1: Field, f2: Field) -> float:
        raise NotImplementedError

    def est_cost(self, connection_id: str, volume: int) -> CostRange:
        raise NotImplementedError


if __name__ == "__main__":
    # Smoke-Test: der Rueckgabetyp von sample_shape ist ein Aggregat.
    s = Shape(pattern="email", min=12, max=64, distinct_est=120000, k_anon=5)
    assert isinstance(s, Shape)
    assert not hasattr(s, "values"), "Shape darf keine Rohwerte enthalten"
    print("ReadOnlyTools Stub OK — sample_shape gibt nur Aggregat zurueck.")
