"""
Spine API — FastAPI-App (Zone B / BFF fuer die SPA).

Start (im spine/-Ordner):
    uvicorn api.main:app --reload --port 8000
oder:
    python -m api.main

Endpunkte folgen der API-Spec in architecture.md.
"""

from __future__ import annotations

import os

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from api.auth import create_token, current_user
from api.schemas import (AuditEntryOut, ConnectStart, ConnectStartOut,
                         ConnectionOut, FindingOut, KillCandidateOut,
                         LoginRequest, MeResponse, ReviewRequest, RunOut,
                         TokenResponse)
from api.service import run_scan
from api.store import STORE
from connectors.oauth import PROVIDERS, OAuthClient, provider_credentials

app = FastAPI(title="Spine API", version="0.1.0",
              description="Kontrollpult ueber den MarTech-Stack — Scan/Graph/Contract")

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("SPINE_CORS_ORIGINS",
                                 "http://localhost:3000").split(","),
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

# Demo-Credentials (im Demo-Modus). In Prod: OIDC.
DEMO_EMAIL = os.environ.get("SPINE_DEMO_EMAIL", "demo@spine.io")
DEMO_PASSWORD = os.environ.get("SPINE_DEMO_PASSWORD", "demo")


# ---- Auth -------------------------------------------------------------

@app.post("/v1/auth/login", response_model=TokenResponse, tags=["auth"])
def login(body: LoginRequest) -> TokenResponse:
    if body.email != DEMO_EMAIL or body.password != DEMO_PASSWORD:
        raise HTTPException(401, "Ungueltige Zugangsdaten")
    tenant = STORE.default_tenant()
    STORE.log(tenant["id"], body.email, "login", "session")
    return TokenResponse(access_token=create_token(body.email, tenant["id"]))


@app.get("/v1/me", response_model=MeResponse, tags=["auth"])
def me(user=Depends(current_user)) -> MeResponse:
    tenant = STORE.tenant(user["tenant_id"]) or STORE.default_tenant()
    return MeResponse(user=user["sub"], tenant_id=tenant["id"],
                      tenant_name=tenant["name"], plan=tenant["plan"])


# ---- Connections ------------------------------------------------------

@app.get("/v1/connections", response_model=list[ConnectionOut], tags=["connections"])
def list_connections(user=Depends(current_user)):
    return [c.to_dict() for c in STORE.list_connections(user["tenant_id"])]


@app.post("/v1/connections", response_model=ConnectStartOut, tags=["connections"])
def start_connection(body: ConnectStart, user=Depends(current_user)):
    if body.vendor not in PROVIDERS:
        raise HTTPException(400, f"Unbekannter Vendor: {body.vendor}")
    p = PROVIDERS[body.vendor]
    conn = STORE.add_connection(user["tenant_id"], body.vendor, p.kind,
                                p.authorize_url.split("/services")[0], list(p.scopes))
    redirect = os.environ.get("SPINE_OAUTH_REDIRECT",
                              "http://localhost:3000/onboarding/callback")
    try:
        cid, csec = provider_credentials(body.vendor)
    except Exception:  # noqa: BLE001 - ohne Credentials: Demo-Authorize-URL
        cid, csec = "demo-client-id", "demo-client-secret"
    client = OAuthClient(p, cid, csec)
    url, state = client.start(redirect)
    STORE.log(user["tenant_id"], user["sub"], "connect_start", conn.id)
    return ConnectStartOut(connection_id=conn.id, authorize_url=url, state=state)


@app.get("/v1/connections/{conn_id}/callback", response_model=ConnectionOut,
         tags=["connections"])
def callback(conn_id: str, code: str = "demo-code", state: str = "",
             user=Depends(current_user)):
    conn = STORE.get_connection(conn_id)
    if not conn:
        raise HTTPException(404, "Connection nicht gefunden")
    conn.status = "connected"
    STORE.log(user["tenant_id"], user["sub"], "connect_done", conn.id)
    return conn.to_dict()


@app.delete("/v1/connections/{conn_id}", tags=["connections"])
def revoke(conn_id: str, user=Depends(current_user)):
    if not STORE.get_connection(conn_id):
        raise HTTPException(404, "Connection nicht gefunden")
    STORE.revoke_connection(conn_id)
    STORE.log(user["tenant_id"], user["sub"], "revoke", conn_id)
    return {"ok": True}


# ---- Runs / Scan ------------------------------------------------------

def _run_scan_bg(run_id: str, tenant_id: str) -> None:
    conns = STORE.list_connections(tenant_id)
    try:
        run_scan(run_id, conns)
        STORE.log(tenant_id, "orchestrator", "scan_completed", run_id)
    except Exception:  # noqa: BLE001
        run = STORE.get_run(run_id)
        if run:
            run.status = "failed"


@app.post("/v1/runs", response_model=RunOut, tags=["runs"])
def start_run(bg: BackgroundTasks, user=Depends(current_user)):
    run = STORE.create_run(user["tenant_id"])
    run.status = "running"
    STORE.log(user["tenant_id"], user["sub"], "scan_started", run.id)
    bg.add_task(_run_scan_bg, run.id, user["tenant_id"])
    return run.to_dict()


@app.get("/v1/runs", response_model=list[RunOut], tags=["runs"])
def list_runs(user=Depends(current_user)):
    return [r.to_dict() for r in STORE.list_runs(user["tenant_id"])]


@app.get("/v1/runs/{run_id}", response_model=RunOut, tags=["runs"])
def get_run(run_id: str, user=Depends(current_user)):
    run = STORE.get_run(run_id)
    if not run or run.tenant_id != user["tenant_id"]:
        raise HTTPException(404, "Run nicht gefunden")
    return run.to_dict()


@app.get("/v1/runs/{run_id}/findings", response_model=list[FindingOut], tags=["runs"])
def findings(run_id: str, type: str | None = None, severity: str | None = None,
             user=Depends(current_user)):
    run = STORE.get_run(run_id)
    if not run or run.tenant_id != user["tenant_id"]:
        raise HTTPException(404, "Run nicht gefunden")
    out = run.findings
    if type:
        out = [f for f in out if f["type"] == type]
    if severity:
        out = [f for f in out if f["severity"] == severity]
    return out


@app.get("/v1/runs/{run_id}/kill-list", response_model=list[KillCandidateOut],
         tags=["runs"])
def kill_list(run_id: str, user=Depends(current_user)):
    run = STORE.get_run(run_id)
    if not run or run.tenant_id != user["tenant_id"]:
        raise HTTPException(404, "Run nicht gefunden")
    return run.kill_candidates


@app.get("/v1/runs/{run_id}/report.pdf", tags=["runs"])
def report_pdf(run_id: str, user=Depends(current_user)):
    run = STORE.get_run(run_id)
    if not run or run.tenant_id != user["tenant_id"]:
        raise HTTPException(404, "Run nicht gefunden")
    if not run.report_ref or not os.path.exists(run.report_ref):
        raise HTTPException(404, "Report noch nicht erzeugt")
    return FileResponse(run.report_ref, media_type="application/pdf",
                        filename=os.path.basename(run.report_ref))


# ---- Review (Human-in-the-loop) --------------------------------------

@app.post("/v1/runs/{run_id}/findings/{finding_id}/review", response_model=FindingOut,
          tags=["governance"])
def review(run_id: str, finding_id: str, body: ReviewRequest,
           user=Depends(current_user)):
    run = STORE.get_run(run_id)
    if not run or run.tenant_id != user["tenant_id"]:
        raise HTTPException(404, "Run nicht gefunden")
    out = STORE.review_finding(run_id, finding_id, body.decision, body.note,
                               body.reviewer or user["sub"])
    if out is None:
        raise HTTPException(404, "Finding nicht gefunden")
    return out


@app.get("/v1/audit", response_model=list[AuditEntryOut], tags=["governance"])
def audit(user=Depends(current_user)):
    return STORE.list_audit(user["tenant_id"])


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
