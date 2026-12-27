"""
Spine — End-to-End Scan-Pipeline (Sprint 2+4).

Verbindet: Connectoren -> Discovery -> Agentenkette -> Findings -> Report.

Nutzung (im spine/-Ordner):
    python -m orchestrator.pipeline

Erzeugt report-demo.pdf und druckt die Findings als JSON.
Spaeter haengt hier die Persistenz in die DB (scan_run, finding, kill_candidate).
Verwendet bewusst die Stub-Connectoren (keine echten Credentials noetig).
"""

from __future__ import annotations

import json
import os
import uuid

from connectors.base import registry
import connectors.salesforce  # noqa: F401  (registriert sich selbst)
import connectors.klaviyo     # noqa: F401

from orchestrator.jobs import JobBus, make_discover_handler
from orchestrator.agents import (schema_agent, identity_agent, redundancy_agent,
                                 hypothesis_agent)
from orchestrator.report import render_report
from orchestrator.persist import persist_scan


def discover(connector) -> dict:
    """Discovery ueber den Job-Bus (async-faehig, hier synchron ausgefuehrt)."""
    bus = JobBus()
    bus.handler("discover")(make_discover_handler(connector))
    job = bus.submit("discover", {})
    bus.run_once(job.id)
    if job.state.value != "done":
        raise RuntimeError(f"Discovery fehlgeschlagen: {job.error}")
    return job.result


def run_scan(tenant: str = "Demo Retailer", tenant_id: str | None = None,
             persist: bool = True) -> dict:
    run_id = str(uuid.uuid4())

    # 1) Discovery je System
    catalogs = []
    rows_hint = {}
    for cid, endpoint, auth, scopes in [
        ("salesforce", "https://login.salesforce.com", "secret://demo/sf", ["api"]),
        ("klaviyo", "https://a.klaviyo.com", "secret://demo/kl", ["profiles:read"]),
    ]:
        cls = registry.get(cid)
        connector = cls(endpoint, auth, scopes)
        catalogs.append(discover(connector))
        rows_hint[cid] = 12000  # Demo

    # 2) Agentenkette
    fields = schema_agent(catalogs)
    identifiers, edges = identity_agent(fields)
    redundancies = redundancy_agent(fields, rows_hint)
    kills = hypothesis_agent(redundancies, edges)

    # 3) Report
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "report-demo.pdf")
    render_report(out, tenant=tenant, fields=fields, redundancies=redundancies,
                  kills=kills, run_id=run_id)

    # 4) Persistenz (best-effort; laeuft auch ohne DB weiter)
    persisted = False
    if persist and tenant_id:
        persisted = persist_scan(tenant_id, run_id, redundancies, kills)

    return {
        "run_id": run_id,
        "tenant": tenant,
        "persisted": persisted,
        "counts": {
            "fields": len(fields),
            "identifiers": len(identifiers),
            "edges": len(edges),
            "redundancies": len(redundancies),
            "kill_candidates": len(kills),
        },
        "redundancies": [r.to_dict() for r in redundancies],
        "kill_candidates": [k.to_dict() for k in kills],
        "report": out,
    }


if __name__ == "__main__":
    result = run_scan()
    print(json.dumps({k: v for k, v in result.items()
                      if k not in ("redundancies", "kill_candidates")}, indent=2))
    print("\nRedundanzen:")
    for r in result["redundancies"]:
        print(f"  - {r['logical_name']} ({r['similarity']}) {r['sync_direction']}")
    print("\nKill-Kandidaten:")
    for k in result["kill_candidates"]:
        print(f"  - {k['connection']}  {k['est_savings']:.0f} EUR  [{k['evidence']['source']}]")
    print("\nPipeline OK")
