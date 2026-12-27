"""
Spine — Agentenkette A1..A6 (Sprint 2+3).

Leitsatz: Agent schlaegt vor, Regel entscheidet, Mensch bestaetigt.

Aufgabenteilung:
  * Deterministisch (Code):  PII-Klassifikation, Similarity, Konfidenz-Formel,
                             Kostenschaetzung, Evidence-Pflicht.
  * LLM (optional):          Formulierung/Report-Text. Nie Zahlen, nie Fakten.

Wichtig: Jede Funktion hier ist ohne LLM lauffaehig (Regelwerk). Ein LLM kann
spaeter fuer A6 (Reporter) vorgeschaltet werden, darf aber die Regelwerte
nicht ueberschreiben.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Any

from tools.readonly_tools import Field, PiiClass

# ---------------------------------------------------------------------------
# Ergebnisse
# ---------------------------------------------------------------------------


@dataclass
class Evidence:
    source: str
    detail: str
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SchemaField:
    field_id: str
    system: str
    entity: str
    name: str
    logical_name: str | None
    pii_class: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Identifier:
    field_id: str
    kind: str
    confidence: float
    evidence: Evidence

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Edge:
    id_a: str
    id_b: str
    confidence: float
    purpose: str
    evidence: Evidence

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Redundancy:
    field_a: str
    field_b: str
    logical_name: str
    similarity: float
    sync_direction: str
    est_annual_cost: float
    evidence: Evidence

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class KillCandidate:
    connection: str
    est_savings: float
    risk: str
    owner: str
    evidence: Evidence

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Regelwerk-Helfer (deterministisch)
# ---------------------------------------------------------------------------

PII_PATTERNS = [
    (re.compile(r"e[-_]?mail", re.I), PiiClass.DIRECT),
    (re.compile(r"(phone|mobile|fax|ssn|tax[_-]?id|iban)", re.I), PiiClass.SENSITIVE),
    (re.compile(r"(name|birth|address|zip|postal|city)", re.I), PiiClass.QUASI),
]

IDENTIFIER_PATTERNS = [
    (re.compile(r"loyalt", re.I), "loyalty"),
    (re.compile(r"(^|[_.])crm", re.I), "crm"),
    (re.compile(r"e[-_]?mail", re.I), "email"),
    (re.compile(r"(device|anonymous|visitor|client[_-]?id)", re.I), "device"),
    (re.compile(r"order", re.I), "order"),
]

SIMILARITY_THRESHOLD = 0.85


def classify_pii(field_name: str) -> PiiClass:
    for pat, cls in PII_PATTERNS:
        if pat.search(field_name):
            return cls
    return PiiClass.NONE


def identifier_kind(field_name: str) -> str | None:
    for pat, kind in IDENTIFIER_PATTERNS:
        if pat.search(field_name):
            return kind
    return None


def name_similarity(a: str, b: str) -> float:
    """Regelbasierte Aehnlichkeit 0..1 (Token-Overlap + Normalisierung)."""
    def norm(s: str) -> set[str]:
        s = re.sub(r"[^a-z0-9]+", " ", s.lower())
        return {t for t in s.split() if t not in ("id", "key", "field")}
    ta, tb = norm(a), norm(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def compute_confidence(*, same_system: bool, deterministic_join: bool,
                       login_evidence: bool, behavioral: float,
                       pii_risk: float) -> float:
    """Regelbasierte Konfidenz. LLM kann das NICHT ueberschreiben.

    Deckelung ohne Login: max 0.6 (Guardrail T4).
    """
    w1, w2, w3, w4, penalty = 0.1, 0.5, 0.3, 0.1, 0.2
    conf = (w1 * (1.0 if same_system else 0.0)
            + w2 * (1.0 if deterministic_join else 0.0)
            + w3 * (1.0 if login_evidence else 0.0)
            + w4 * max(0.0, min(1.0, behavioral))
            - penalty * max(0.0, min(1.0, pii_risk)))
    conf = max(0.0, min(1.0, conf))
    if not login_evidence:
        conf = min(conf, 0.6)
    return round(conf, 3)


def estimate_annual_cost(rows: int, vendor_tier: float = 15.0) -> float:
    """Grobe Lizenz+Sync-Schaetzung: rows * vendor_tier (EUR/Jahr)."""
    return float(rows) * vendor_tier


# ---------------------------------------------------------------------------
# A2 — Schema-Agent
# ---------------------------------------------------------------------------


def schema_agent(catalogs: list[dict[str, Any]]) -> list[SchemaField]:
    """catalogs: Ausgabe der Discovery (je System: entities[].fields[])."""
    out: list[SchemaField] = []
    for cat in catalogs:
        system = cat["system"]
        for ent in cat["entities"]:
            for fld in ent["fields"]:
                out.append(SchemaField(
                    field_id=f"{system}::{ent['entity']}::{fld['name']}",
                    system=system,
                    entity=ent["entity"],
                    name=fld["name"],
                    logical_name=fld.get("logical"),
                    pii_class=classify_pii(fld["name"]).value,
                ))
    return out


# ---------------------------------------------------------------------------
# A3 — Identity-Agent (nur Vorschlaege)
# ---------------------------------------------------------------------------


def identity_agent(fields: list[SchemaField]) -> tuple[list[Identifier], list[Edge]]:
    identifiers: list[Identifier] = []
    for f in fields:
        kind = identifier_kind(f.name)
        if not kind:
            continue
        login_ev = kind in ("email", "crm")
        conf = compute_confidence(
            same_system=True, deterministic_join=False,
            login_evidence=login_ev, behavioral=0.0,
            pii_risk=0.3 if f.pii_class == PiiClass.DIRECT.value else 0.0,
        )
        identifiers.append(Identifier(
            field_id=f.field_id, kind=kind, confidence=conf,
            evidence=Evidence(source="schema", detail=f"name~{kind}"),
        ))

    # Kanten zwischen gleichen ID-Arten ueber Systeme (Vorschlag)
    edges: list[Edge] = []
    by_kind: dict[str, list[Identifier]] = {}
    for ident in identifiers:
        by_kind.setdefault(ident.kind, []).append(ident)
    for kind, group in by_kind.items():
        if len(group) < 2:
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a.field_id.split("::")[0] == b.field_id.split("::")[0]:
                    continue  # gleiches System -> keine Cross-System-Kante
                login_ev = kind in ("email", "crm")
                conf = compute_confidence(
                    same_system=False, deterministic_join=True,
                    login_evidence=login_ev, behavioral=0.2, pii_risk=0.3,
                )
                edges.append(Edge(
                    id_a=a.field_id, id_b=b.field_id, confidence=conf,
                    purpose="marketing", evidence=Evidence(
                        source="cross-system", detail=f"{kind}-match"),
                ))
    return identifiers, edges


# ---------------------------------------------------------------------------
# A4 — Redundanz-Agent
# ---------------------------------------------------------------------------


def redundancy_agent(fields: list[SchemaField],
                     rows_hint: dict[str, int] | None = None) -> list[Redundancy]:
    """Findet gleiche logische Felder ueber Systeme.

    Wichtig: dedupliziert auf (logischer Name, Systempaar). Sonst erzeugt das
    Kreuzprodukt mehrerer Quelldfelder (z. B. FirstName + LastName -> customer.name)
    viele identische Redundanzen und blaeht die Kostenschaetzung auf.
    """
    rows_hint = rows_hint or {}

    # 1) nach logischem Namen gruppieren: {logical: {system: [field_id, ...]}}
    by_logical: dict[str, dict[str, list[str]]] = {}
    for f in fields:
        logical = f.logical_name or f.name
        by_logical.setdefault(logical, {}).setdefault(f.system, []).append(f.field_id)

    out: list[Redundancy] = []
    for logical, per_system in by_logical.items():
        systems = sorted(per_system)
        if len(systems) < 2:
            continue
        # 2) jedes Systempaar genau EINE Redundanz
        for i in range(len(systems)):
            for j in range(i + 1, len(systems)):
                sa, sb = systems[i], systems[j]
                sim = name_similarity(logical, logical)  # identischer logischer Name = 1.0
                if sim < SIMILARITY_THRESHOLD:
                    continue
                rows = max(rows_hint.get(sa, 0), rows_hint.get(sb, 0))
                cost = estimate_annual_cost(rows)
                out.append(Redundancy(
                    field_a=per_system[sa][0], field_b=per_system[sb][0],
                    logical_name=logical,
                    similarity=round(sim, 3),
                    sync_direction=f"{sa} -> {sb}",
                    est_annual_cost=cost,
                    evidence=Evidence(
                        source="field-overlap",
                        detail=(f"{logical} in {sa} ({len(per_system[sa])} Feld(er)) "
                                f"und {sb} ({len(per_system[sb])} Feld(er))"),
                        meta={"similarity": round(sim, 3), "systems": [sa, sb]},
                    ),
                ))
    return out


# ---------------------------------------------------------------------------
# A5 — Hypothesis-Agent (Kill-Kandidaten)
# ---------------------------------------------------------------------------


def hypothesis_agent(redundancies: list[Redundancy],
                     edges: list[Edge]) -> list[KillCandidate]:
    """Leitet Abschaltkandidaten ab. KEIN Kandidat ohne Evidence (Guardrail T2).

    Wichtig: pro Zielsystem wird die Ersparnis nur EINMAL gezaehlt. Sonst
    summiert der Report dieselbe System-Ersparnis mehrfach (Doppelzaehlung).
    """
    out: list[KillCandidate] = []
    counted_systems: set[str] = set()

    # Regel 1: Redundanz mit hoher Similarity -> ein System ist abschaltbar.
    for red in redundancies:
        if not red.evidence or not red.evidence.source:
            continue  # Guardrail: Evidence-Pflicht
        if red.similarity < 0.9:
            continue
        target = red.sync_direction.split("->")[1].strip()
        if target in counted_systems:
            continue  # Doppelzaehlung vermeiden
        counted_systems.add(target)
        out.append(KillCandidate(
            connection=target,
            est_savings=red.est_annual_cost,
            risk="niedrig",
            owner="CIO",
            evidence=Evidence(
                source="redundancy",
                detail=(f"{red.logical_name} zentral doppelt gehalten "
                        f"(Similarity {red.similarity}); Redundanz ueber "
                        f"{len(red.evidence.meta.get('systems', []))} Systeme"),
                meta=red.evidence.meta,
            ),
        ))

    # Regel 2: verwaiste Identity-Kante (niedrige Konfidenz) -> Governance-Thema
    for e in edges:
        if e.confidence < 0.5 and e.evidence and e.evidence.source:
            out.append(KillCandidate(
                connection="governance-review",
                est_savings=0.0,
                risk="mittel",
                owner="DSB",
                evidence=e.evidence,
            ))
    return out


if __name__ == "__main__":
    # Smoke-Test der Regeln ohne LLM.
    demo = [{"system": "salesforce", "entities": [{"entity": "Contact", "fields": [
        {"name": "Email", "logical": "customer.email"},
        {"name": "FirstName", "logical": "customer.name"}]}]},
        {"system": "klaviyo", "entities": [{"entity": "Profile", "fields": [
            {"name": "email", "logical": "customer.email"},
            {"name": "first_name", "logical": "customer.name"}]}]}]
    fields = schema_agent(demo)
    ids, edges = identity_agent(fields)
    reds = redundancy_agent(fields, {"salesforce": 1000, "klaviyo": 1000})
    kills = hypothesis_agent(reds, edges)
    assert any(r.logical_name == "customer.email" for r in reds), "Redundanz erwartet"
    assert all(k.evidence.source for k in kills), "Guardrail T2: Evidence-Pflicht"
    print(f"fields={len(fields)} ids={len(ids)} edges={len(edges)} "
          f"redundancies={len(reds)} kills={len(kills)}")
    print("Agentenkette OK")
