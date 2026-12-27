"""
Spine API — Service-Layer.

Ruft die vorhandene Orchestrator-/Connector-Logik auf und mappt die Dataclasses
auf API-Strukturen. KEINE Neuimplementierung der Agenten — nur Orchestrierung,
damit Regelwerk & Guardrails (T1-T4) unveraendert greifen.
"""

from __future__ import annotations

import os
import time
import uuid
from typing import Any

from connectors.base import registry
import connectors.salesforce  # noqa: F401  (Self-Registration)
import connectors.klaviyo     # noqa: F401

from orchestrator.jobs import JobBus, make_discover_handler
from orchestrator.agents import (schema_agent, identity_agent, redundancy_agent,
                                 hypothesis_agent)
from orchestrator.report import render_report

from api.store import STORE, Connection, Run


# ---- Discovery ueber den Job-Bus (async-faehig) -----------------------

def _discover(connector) -> dict[str, Any]:
    bus = JobBus()
    bus.handler("discover")(make_discover_handler(connector))
    job = bus.submit("discover", {})
    bus.run_once(job.id)
    if job.state.value != "done":
        raise RuntimeError(f"Discovery fehlgeschlagen: {job.error}")
    return job.result


def run_scan(run_id: str, connections: list[Connection]) -> Run:
    """Fuehrt die Agentenkette aus und befuellt den Run."""
    catalogs: list[dict[str, Any]] = []
    rows_hint: dict[str, int] = {}
    for c in connections:
        cls = registry.get(c.vendor)
        connector = cls(c.endpoint, c.auth_ref, c.scopes)
        catalogs.append(_discover(connector))
        rows_hint[c.vendor] = 12000  # Demo-Volumen

    fields = schema_agent(catalogs)
    identifiers, edges = identity_agent(fields)
    redundancies = redundancy_agent(fields, rows_hint)
    kills = hypothesis_agent(redundancies, edges)

    run = STORE.get_run(run_id)
    if run is None:
        raise RuntimeError(f"Run {run_id} nicht gefunden")

    # Findings aus Redundanzen + Kills (Human-in-the-loop, Status 'new').
    findings: list[dict[str, Any]] = []
    for r in redundancies:
        findings.append({
            "id": str(uuid.uuid4()), "run_id": run_id, "type": "redundancy",
            "severity": "medium", "title": r.logical_name,
            "narrative": f"{r.logical_name} in {r.sync_direction}",
            "evidence": r.evidence.to_dict(), "confidence": r.similarity,
            "status": "new",
        })
    for k in kills:
        findings.append({
            "id": str(uuid.uuid4()), "run_id": run_id, "type": "kill_candidate",
            "severity": "high" if k.est_savings > 0 else "medium",
            "title": k.connection,
            "narrative": f"Ersparnis {k.est_savings:.0f} EUR/Jahr",
            "evidence": k.evidence.to_dict(), "confidence": 1.0, "status": "new",
        })

    # Report best-effort rendern (PDF).
    report_ref: str | None = None
    try:
        out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           f"report-{run_id[:8]}.pdf")
        render_report(out, tenant=STORE.tenant(run.tenant_id)["name"], fields=fields,
                      redundancies=redundancies, kills=kills, run_id=run_id)
        report_ref = out
    except Exception:  # noqa: BLE001 - Report optional, Scan bleibt gueltig
        report_ref = None

    run.status = "done"
    run.finished_at = time.time()
    run.counts = {
        "fields": len(fields), "identifiers": len(identifiers),
        "edges": len(edges), "redundancies": len(redundancies),
        "kill_candidates": len(kills),
    }
    run.redundancies = [r.to_dict() for r in redundancies]
    run.kill_candidates = [k.to_dict() for k in kills]
    run.findings = findings
    run.report_ref = report_ref
    return run
