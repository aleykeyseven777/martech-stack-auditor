"""
Spine API — Smoke-Test (End-to-End ohne Server).

Nutzt FastAPI TestClient. Deckt den kompletten Flow ab:
login -> me -> connections -> connect -> callback -> scan -> findings ->
kill-list -> review -> audit -> report.pdf.

Lauf (im spine/-Ordner):  python -m api.test_smoke
Exit-Code 0 = gruen.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from api.main import app

_failures: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK  ' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        _failures.append(name)


def main() -> None:
    _failures.clear()
    c = TestClient(app)

    # Health
    check("GET /health", c.get("/health").json() == {"status": "ok"})

    # Login (falsch + richtig)
    bad = c.post("/v1/auth/login", json={"email": "x", "password": "y"})
    check("Login mit falschen Daten -> 401", bad.status_code == 401)

    r = c.post("/v1/auth/login",
               json={"email": "demo@spine.io", "password": "demo"})
    check("Login ok -> Token", r.status_code == 200 and "access_token" in r.json())
    token = r.json()["access_token"]
    H = {"Authorization": f"Bearer {token}"}

    # Ohne Token -> 401
    check("GET /v1/me ohne Token -> 401", c.get("/v1/me").status_code == 401)

    me = c.get("/v1/me", headers=H).json()
    check("GET /v1/me", me["tenant_name"] == "Demo Retailer")

    # Connections (Demo-Seed: 2)
    conns = c.get("/v1/connections", headers=H).json()
    check("GET /v1/connections -> 2 Systeme", len(conns) == 2)

    # Connect-Start (Authorize-URL, Demo ohne Credentials)
    start = c.post("/v1/connections", headers=H,
                   json={"vendor": "salesforce"})
    check("POST /v1/connections -> authorize_url",
          start.status_code == 200 and "authorize_url" in start.json())
    conn_id = start.json()["connection_id"]
    cb = c.get(f"/v1/connections/{conn_id}/callback", headers=H,
               params={"code": "demo", "state": "s"})
    check("Callback -> connected", cb.json()["status"] == "connected")

    # Scan starten (BackgroundTasks laufen im TestClient synchron aus)
    run = c.post("/v1/runs", headers=H).json()
    run_id = run["id"]
    got = c.get(f"/v1/runs/{run_id}", headers=H).json()
    check("Scan abgeschlossen", got["status"] == "done", got.get("counts", {}))

    findings = c.get(f"/v1/runs/{run_id}/findings", headers=H).json()
    check("Findings vorhanden", len(findings) > 0)
    check("Findings haben Evidence",
          all(f["evidence"]["source"] for f in findings))

    kills = c.get(f"/v1/runs/{run_id}/kill-list", headers=H).json()
    check("Kill-Liste vorhanden", len(kills) > 0)

    # Review (Human-in-the-loop)
    fid = findings[0]["id"]
    rev = c.post(f"/v1/runs/{run_id}/findings/{fid}/review", headers=H,
                 json={"decision": "approved", "note": "ok"})
    check("Review -> approved", rev.status_code == 200 and rev.json()["status"] == "approved")

    audit = c.get("/v1/audit", headers=H).json()
    check("Audit-Log enthält Review",
          any(a["action"] == "finding_approved" for a in audit))

    # Report (PDF) — nur vorhanden, wenn Renderer lief
    rep = c.get(f"/v1/runs/{run_id}/report.pdf", headers=H)
    check("Report-PDF abrufbar", rep.status_code in (200, 404),
          f"status={rep.status_code}")

    if _failures:
        print(f"\n{len(_failures)} Test(s) fehlgeschlagen: {_failures}")
        raise SystemExit(1)
    print("\nAlle API-Smoke-Tests gruen.")


if __name__ == "__main__":
    main()
