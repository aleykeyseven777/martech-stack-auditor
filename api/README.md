# Spine API (FastAPI)

```bash
cd spine
pip install fastapi "uvicorn[standard]" pydantic reportlab
uvicorn api.main:app --reload --port 8000
# Docs: http://localhost:8000/docs
```

Endpunkte gemäß `architecture.md` (Zone A API-Spec).
Auth: Demo-JWT (`demo@spine.io`/`demo`); echtes OIDC per `SPINE_AUTH_MODE=oidc` konfigurierbar.
Ohne Postgres nutzt die API einen In-Memory-Demo-Store.
