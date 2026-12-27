# MarTech Stack Auditor & OAuth Connector Kit

Read-only metadata auditing platform and API connector architecture for MarTech/CRM stacks — designed around **strict PII separation**, **OAuth 2.0 + PKCE**, **deterministic agent guardrails**, and automated verification.

## Core Design Principles

- **Zone A (Read-Only Metadata Only):** Connectors (`connectors/salesforce.py`, `connectors/klaviyo.py`) inspect schemas, flows, fields, and configurations in read-only mode — never pulling raw customer PII tables.
- **Zone B (Control Plane & FastAPI BFF):** Auth, tenant onboarding, OAuth 2.0 PKCE token lifecycle (`connectors/oauth.py`), background job orchestration, and PDF executive report generation (`orchestrator/report.py`).
- **Deterministic Guardrails:** Every agent run enforces strict read-only tool boundaries and budget/step caps verified via `orchestrator/test_guardrails.py`.
- **Stub & Live Modes:** Runs completely offline in `stub` mode for reproducible testing, with clean dependency-injected HTTP clients (`connectors/http.py`) for live API mode.

## Architecture

```mermaid
flowchart TB
    Web["Next.js 14 Dashboard (TypeScript / Tailwind)"] --> API["FastAPI BFF (api/)"]
    API --> Auth["JWT Auth & OAuth 2.0 PKCE (connectors/oauth.py)"]
    API --> Orch["Guardrailed Orchestrator (orchestrator/)"]
    Orch --> Tools["Read-Only Tool Layer (tools/readonly_tools.py)"]
    Tools --> SF["Salesforce REST Connector"]
    Tools --> KL["Klaviyo JSON:API Connector"]
    Orch --> DB["PostgreSQL (db/schema.sql)"]
    Orch --> PDF["ReportLab PDF Generator"]
```

## Project Structure

- `api/` — FastAPI BFF, Pydantic schemas, JWT auth, E2E smoke test (`test_smoke.py`)
- `connectors/` — OAuth 2.0 PKCE engine (`oauth.py`), HTTP client abstraction, Salesforce & Klaviyo read-only connectors, unit tests (`test_oauth.py`)
- `orchestrator/` — Pipeline, guardrailed agents, job runner, ReportLab PDF reporting, guardrail tests (`test_guardrails.py`)
- `tools/` — Read-only tool boundary enforcement (`readonly_tools.py`)
- `db/` — PostgreSQL schema & migration runner
- `web/` — Next.js 14 TypeScript frontend (dashboard, onboarding OAuth callback, findings, kill-list, report views)

## Running Tests

```bash
pip install fastapi uvicorn pydantic httpx reportlab pytest
pytest -v connectors/test_oauth.py orchestrator/test_guardrails.py api/test_smoke.py
```

## Local Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

## Author

**Ali Kemal Seven** — [alikemalseven.com](https://alikemalseven.com)
