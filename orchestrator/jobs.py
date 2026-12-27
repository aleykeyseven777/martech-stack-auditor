"""
Spine — Agent-Orchestrator / Job-Bus (Sprint 2 / S2-1).

Async Jobs mit Polling (siehe API-Spec /v1/jobs, /v1/runs).
Backend-Wahl: Redis, falls erreichbar; sonst In-Memory (fuer lokale Tests).

Job-Lifecycle: queued -> running -> done | failed
Jeder Job hat einen Handler (z. B. "discover", "scan") und ein Payload-Dict.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Callable


class JobState(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass
class Job:
    id: str
    kind: str
    payload: dict[str, Any]
    state: JobState = JobState.QUEUED
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["state"] = self.state.value
        return d


Handler = Callable[[dict[str, Any]], dict[str, Any]]


class JobBus:
    """Einfacher Job-Bus.

    Default In-Memory (kein Redis noetig). `from_env()` nutzt Redis, falls
    SPINE_REDIS_URL gesetzt und erreichbar, sonst Fallback In-Memory.
    """

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._handlers: dict[str, Handler] = {}

    # ---- Registrierung --------------------------------------------------
    def handler(self, kind: str) -> Callable[[Handler], Handler]:
        def deco(fn: Handler) -> Handler:
            self._handlers[kind] = fn
            return fn
        return deco

    # ---- Jobs -----------------------------------------------------------
    def submit(self, kind: str, payload: dict[str, Any] | None = None) -> Job:
        if kind not in self._handlers:
            raise KeyError(f"Kein Handler fuer Job-Art: {kind}")
        job = Job(id=str(uuid.uuid4()), kind=kind, payload=payload or {})
        self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def run_once(self, job_id: str) -> Job:
        """Fuehrt einen Job synchron aus (Worker-Pendant)."""
        job = self._jobs[job_id]
        job.state = JobState.RUNNING
        job.updated_at = time.time()
        try:
            job.result = self._handlers[job.kind](job.payload)
            job.state = JobState.DONE
        except Exception as exc:  # noqa: BLE001 - bewusst breit fuer Job-Isolation
            job.error = f"{type(exc).__name__}: {exc}"
            job.state = JobState.FAILED
        job.updated_at = time.time()
        return job

    @classmethod
    def from_env(cls) -> "JobBus":
        url = os.environ.get("SPINE_REDIS_URL")
        bus = cls()
        if url:
            try:
                import redis  # noqa: F401
                # In Prod: persistente Queue. Hier nur Kennzeichnung.
                bus._backend = "redis"  # type: ignore[attr-defined]
                return bus
            except ImportError:
                pass
        bus._backend = "memory"  # type: ignore[attr-defined]
        return bus


# ---- Beispiel-Handler (Discovery) -------------------------------------

def make_discover_handler(connector) -> Handler:
    def _discover(payload: dict[str, Any]) -> dict[str, Any]:
        connector.connect()
        entities = connector.list_entities()
        out = []
        for e in entities:
            fields = connector.list_fields(e)
            out.append({
                "entity": e.name,
                "row_estimate": e.row_estimate,
                "fields": [
                    {"name": f.name, "logical": f.logical_name,
                     "pii": f.pii_class.value}
                    for f in fields
                ],
            })
        return {"system": connector.info.id, "entities": out}
    return _discover


if __name__ == "__main__":
    # Smoke-Test: Job-Lifecycle ohne Redis.
    bus = JobBus()
    bus.handler("echo")(lambda p: {"echo": p.get("msg", "")})
    job = bus.submit("echo", {"msg": "hello"})
    assert job.state == JobState.QUEUED
    bus.run_once(job.id)
    assert job.state == JobState.DONE, job.error
    print(json.dumps(job.to_dict(), indent=2))
    print("JobBus OK")
