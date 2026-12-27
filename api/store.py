"""
Spine API — Store (DB-optional).

Haelt Tenants, Connections, Runs, Findings, Kill-Kandidaten und das Audit-Log.
Default: In-Memory mit Demo-Seed, damit die UI ohne Postgres laeuft.
Ist SPINE_DB_URL erreichbar, wird best-effort zusaetzlich persistiert (siehe
orchestrator.persist) — analog zum bestehenden best-effort-Muster.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any


def _uid() -> str:
    return str(uuid.uuid4())


@dataclass
class Connection:
    id: str
    tenant_id: str
    vendor: str
    kind: str
    endpoint: str
    auth_ref: str
    scopes: list[str]
    status: str = "disconnected"     # disconnected|pending|connected|revoked|error
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "tenant_id": self.tenant_id, "vendor": self.vendor,
            "kind": self.kind, "endpoint": self.endpoint,
            "scopes": self.scopes, "status": self.status,
            "created_at": self.created_at,
        }


@dataclass
class Run:
    id: str
    tenant_id: str
    status: str = "queued"           # queued|running|done|failed
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    counts: dict[str, int] = field(default_factory=dict)
    redundancies: list[dict[str, Any]] = field(default_factory=list)
    kill_candidates: list[dict[str, Any]] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    report_ref: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "tenant_id": self.tenant_id, "status": self.status,
            "created_at": self.created_at, "finished_at": self.finished_at,
            "counts": self.counts, "report_ref": self.report_ref,
        }


class Store:
    """Thread-sicherer In-Memory-Store. Prozess-lokal (Dev/Demo)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.tenants: dict[str, dict[str, Any]] = {}
        self.connections: dict[str, Connection] = {}
        self.runs: dict[str, Run] = {}
        self.audit: list[dict[str, Any]] = []
        self._seed()

    # ---- Tenant ---------------------------------------------------------
    def _seed(self) -> None:
        tid = _uid()
        self.tenants[tid] = {"id": tid, "name": "Demo Retailer",
                             "plan": "trial", "created_at": time.time()}
        for vendor, kind, endpoint, scopes in [
            ("salesforce", "CRM", "https://login.salesforce.com", ["api", "refresh_token"]),
            ("klaviyo", "ESP", "https://a.klaviyo.com", ["profiles:read", "lists:read"]),
        ]:
            c = Connection(id=_uid(), tenant_id=tid, vendor=vendor, kind=kind,
                           endpoint=endpoint, auth_ref=f"secret://{tid}/{vendor}",
                           scopes=scopes, status="connected")
            self.connections[c.id] = c

    def default_tenant(self) -> dict[str, Any]:
        return next(iter(self.tenants.values()))

    def tenant(self, tenant_id: str) -> dict[str, Any] | None:
        return self.tenants.get(tenant_id)

    # ---- Connections ----------------------------------------------------
    def list_connections(self, tenant_id: str) -> list[Connection]:
        return [c for c in self.connections.values() if c.tenant_id == tenant_id]

    def get_connection(self, conn_id: str) -> Connection | None:
        return self.connections.get(conn_id)

    def add_connection(self, tenant_id: str, vendor: str, kind: str,
                       endpoint: str, scopes: list[str]) -> Connection:
        c = Connection(id=_uid(), tenant_id=tenant_id, vendor=vendor, kind=kind,
                       endpoint=endpoint, auth_ref=f"secret://{tenant_id}/{vendor}",
                       scopes=scopes, status="pending")
        with self._lock:
            self.connections[c.id] = c
        return c

    def revoke_connection(self, conn_id: str) -> bool:
        with self._lock:
            c = self.connections.get(conn_id)
            if not c:
                return False
            c.status = "revoked"
            self.connections.pop(conn_id, None)
            return True

    # ---- Runs -----------------------------------------------------------
    def create_run(self, tenant_id: str) -> Run:
        r = Run(id=_uid(), tenant_id=tenant_id)
        with self._lock:
            self.runs[r.id] = r
        return r

    def get_run(self, run_id: str) -> Run | None:
        return self.runs.get(run_id)

    def list_runs(self, tenant_id: str) -> list[Run]:
        return sorted([r for r in self.runs.values() if r.tenant_id == tenant_id],
                      key=lambda r: r.created_at, reverse=True)

    # ---- Findings -------------------------------------------------------
    def review_finding(self, run_id: str, finding_id: str, decision: str,
                       note: str, reviewer: str) -> dict[str, Any] | None:
        run = self.runs.get(run_id)
        if not run:
            return None
        for f in run.findings:
            if f["id"] == finding_id:
                f["status"] = decision          # approved|rejected
                f["review_note"] = note
                f["reviewer"] = reviewer
                self.audit.append({
                    "id": len(self.audit) + 1, "tenant_id": run.tenant_id,
                    "actor": reviewer, "action": f"finding_{decision}",
                    "target": finding_id, "at": time.time(),
                })
                return f
        return None

    # ---- Audit ----------------------------------------------------------
    def log(self, tenant_id: str, actor: str, action: str, target: str = "") -> None:
        self.audit.append({"id": len(self.audit) + 1, "tenant_id": tenant_id,
                           "actor": actor, "action": action, "target": target,
                           "at": time.time()})

    def list_audit(self, tenant_id: str) -> list[dict[str, Any]]:
        return [a for a in sorted(self.audit, key=lambda a: a["at"], reverse=True)
                if a["tenant_id"] == tenant_id]


STORE = Store()
