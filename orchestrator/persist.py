"""
Spine — Persistenz der Scan-Ergebnisse (Sprint 2 / S2-4, Sprint 3 / S3-5).

Schreibt scan_run, finding, redundancy, kill_candidate + audit_log in die DB.
Best-effort: ohne DB (kein SPINE_DB_URL / DB nicht erreichbar) laeuft die
Pipeline weiter, Persistenz wird nur uebersprungen.

Nutzung in der Pipeline:
    from orchestrator.persist import persist_scan
    persist_scan(tenant_id, run_id, redundancies, kills)
"""

from __future__ import annotations

import os
from typing import Any

DEFAULT_DSN = os.environ.get(
    "SPINE_DB_URL",
    "postgresql://spine:spine_local_dev@localhost:5432/spine",
)


def _connect(dsn: str):
    try:
        import psycopg
    except ImportError:
        return None
    try:
        return psycopg.connect(dsn, connect_timeout=3)
    except Exception:  # noqa: BLE001 - DB optional
        return None


def persist_scan(tenant_id: str, run_id: str, redundancies, kills,
                 dsn: str | None = None) -> bool:
    """Persistiert einen Scan-Lauf. Returns True, wenn geschrieben wurde."""
    conn = _connect(dsn or DEFAULT_DSN)
    if conn is None:
        print("[persist] DB nicht erreichbar — uebersprungen.")
        return False

    try:
        with conn.cursor() as cur:
            # scan_run anlegen (id = run_id aus der Pipeline)
            cur.execute(
                "INSERT INTO scan_run (id, tenant_id, status) "
                "VALUES (%s, %s, 'running') ON CONFLICT (id) DO NOTHING",
                (run_id, tenant_id),
            )
            # Redundanzen
            for r in redundancies:
                # field_a/field_b sind logische Referenzen; hier als NULL erlaubt,
                # solange der Feldkatalog (sys_field) noch nicht persistiert wird.
                cur.execute(
                    "INSERT INTO finding (run_id, type, severity, title, narrative, "
                    "evidence, confidence, status) "
                    "VALUES (%s, 'redundancy', %s, %s, %s, %s, %s, 'new')",
                    (run_id, "medium", r.logical_name,
                     f"{r.logical_name} in {r.sync_direction}",
                     _json(r.evidence.to_dict()), r.similarity),
                )
            # Kill-Kandidaten
            for k in kills:
                cur.execute(
                    "INSERT INTO kill_candidate (est_savings, risk, owner, status, evidence) "
                    "VALUES (%s, %s, %s, 'review', %s)",
                    (k.est_savings, k.risk, k.owner, _json(k.evidence.to_dict())),
                )
                cur.execute(
                    "INSERT INTO finding (run_id, type, severity, title, narrative, "
                    "evidence, confidence, status) "
                    "VALUES (%s, 'kill_candidate', %s, %s, %s, %s, %s, 'new')",
                    (run_id, "high" if k.est_savings > 0 else "medium",
                     k.connection, f"Ersparnis {k.est_savings:.0f} EUR/Jahr",
                     _json(k.evidence.to_dict()), 1.0),
                )
            # Abschluss + Audit
            cur.execute(
                "UPDATE scan_run SET status='done', finished_at=now(), report_ref=%s "
                "WHERE id=%s",
                ("report-demo.pdf", run_id),
            )
            cur.execute(
                "INSERT INTO audit_log (tenant_id, actor, action, target) "
                "VALUES (%s, 'pipeline', 'scan_completed', %s)",
                (tenant_id, run_id),
            )
        conn.commit()
        print(f"[persist] Scan {run_id} gespeichert "
              f"({len(redundancies)} Redundanzen, {len(kills)} Kandidaten).")
        return True
    finally:
        conn.close()


def _json(obj: Any) -> str:
    import json
    return json.dumps(obj, ensure_ascii=True)
