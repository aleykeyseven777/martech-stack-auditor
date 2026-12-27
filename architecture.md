# Spine — Architektur, Datenmodell & API-Spec

**Version:** 0.2 (Phase-1-fähig)
**Scope:** Bestandsaufnahme (Scan) über fremde Systeme, read-only, metadaten-basiert.
**Leitsatz:** Daten bleiben beim Kunden, der Agent sieht nur Struktur, jede Entscheidung ist begründet statt behauptet.

---

## 1. Zwei Datenzonen

```
ZONE A — Tenant-Domain (läuft im Kunden-Land: VPC / on-prem)
   Connector-Runner · Metadata Store · Agent-Orchestrator · Lokales LLM
   Hier liegen Schema, Counts, gehashte Sample-Shapes. NIE Klartext-PII.

ZONE B — Spine Control Plane (unsere Cloud)
   Tenants · Licenses · Connector-Registry · Findings-Metadaten (aggregiert)
   · Report-Blobs · Billing · Audit der Auslieferung
   Hier KEINE Kundendaten, nur Findings/Artefakte.
```

Übertrag A → B nur **abgeleitete Findings** (Redundanz, ID-Lücken, Kill-Kandidaten),
nicht Schema-Rohdaten.

---

## 2. Metadata Store (Zone A)

```sql
-- Verbundene Systeme
sys_connection(
  id UUID PK, tenant_id UUID, vendor TEXT,           -- salesforce, klaviyo...
  kind TEXT,                                          -- CRM|ESP|SHOP|DWH|TAG
  endpoint TEXT, auth_ref TEXT,                       -- Verweis auf Secret-Store
  status TEXT,                                        -- connected|error|revoked
  scopes TEXT[], created_at TIMESTAMPTZ)

-- Entitäten je System (Kunde, Order, Product)
sys_entity(
  id UUID PK, connection_id UUID FK, name TEXT,
  row_estimate BIGINT, discovered_at TIMESTAMPTZ)

-- Felder je Entität (der Kern-Katalog)
sys_field(
  id UUID PK, entity_id UUID FK, name TEXT, logical_name TEXT,
  data_type TEXT, sample_shape JSONB,                 -- {pattern, min, max, k_anon}
  pii_class TEXT,                                     -- none|quasi|direct|sensitive
  coverage_pct NUMERIC, nullable_pct NUMERIC)

-- Identifier-Kandidaten (identity relevant)
sys_identifier(
  id UUID PK, field_id UUID FK, kind TEXT,            -- email|device|loyalty|crm|order
  hashing TEXT, confidence NUMERIC, evidence JSONB)

-- Kanten zwischen Identifern (Vorschläge + bestätigt)
identity_edge(
  id UUID PK, id_a UUID FK, id_b UUID FK,
  confidence NUMERIC, purpose TEXT,
  status TEXT,                                        -- proposed|confirmed|rejected
  evidence JSONB, created_at TIMESTAMPTZ)

-- Redundanzen (gleiches Feld in N Systemen)
redundancy(
  id UUID PK, field_a UUID FK, field_b UUID FK,
  similarity NUMERIC, sync_direction TEXT,
  est_annual_cost NUMERIC, evidence JSONB)

-- Einzelne Ergebnis-Bausteine
finding(
  id UUID PK, run_id UUID FK, type TEXT,              -- redundancy|id_gap|kill_candidate
  severity TEXT, title TEXT, narrative TEXT,
  evidence JSONB, confidence NUMERIC,
  status TEXT)                                        -- new|reviewed|approved|rejected

-- Abschaltkandidaten
kill_candidate(
  id UUID PK, connection_ref UUID, est_savings NUMERIC,
  risk TEXT, owner TEXT, status TEXT, evidence JSONB)

-- Ein Scan-Lauf (Versionierung!)
scan_run(
  id UUID PK, tenant_id UUID, started_at TIMESTAMPTZ,
  finished_at TIMESTAMPTZ, status TEXT, report_ref TEXT)

-- Audit: wer hat was gesehen/ausgeliefert
audit_log(
  id BIGSERIAL PK, tenant_id UUID, actor TEXT,
  action TEXT, target TEXT, at TIMESTAMPTZ)
```

**Begründung:** `scan_run` erlaubt Vergleiche über Zeit. `evidence` an jeder Finding ist
die Grundlage für „begründet statt behauptet".

---

## 3. Control Plane (Zone B)

```sql
tenant(id UUID PK, name TEXT, plan TEXT, created_at TIMESTAMPTZ)
license(id UUID PK, tenant_id UUID FK, seats INT, systems_connected INT,
        valid_until DATE)
connector_registry(id TEXT PK, version TEXT, vendor TEXT, kind TEXT,
                   capabilities JSONB)
deployment(id UUID PK, tenant_id UUID FK, mode TEXT,   -- docker|k8s|cloud
           last_heartbeat TIMESTAMPTZ, agent_version TEXT)
finding_summary(id UUID PK, tenant_id UUID, run_id UUID,
                type TEXT, count INT, est_value NUMERIC)  -- aggregiert
report_artifact(id UUID PK, tenant_id UUID, run_id UUID,
                uri TEXT, created_at TIMESTAMPTZ)
```

---

## 4. API-Spec (Zone A)

**Auth:** mTLS zwischen Runner und Control Plane; UI über OIDC.

```
# Connections
POST   /v1/connections                -> OAuth-Start (vendor-spezifisch)
GET    /v1/connections                -> Liste + Status
DELETE /v1/connections/{id}           -> revoke

# Discovery
POST   /v1/connections/{id}/discover  -> startet Discovery-Agent (async Job)
GET    /v1/jobs/{job_id}              -> Job-Status

# Katalog (read)
GET    /v1/entities?connection=...    -> Entitäten
GET    /v1/fields?entity=...          -> Feldkatalog
GET    /v1/identifiers                -> ID-Kandidaten
GET    /v1/edges?status=proposed      -> Identity-Kantenvorschläge
PATCH  /v1/edges/{id}                 -> {status: confirmed|rejected}

# Analyse
POST   /v1/runs                       -> startet Scan (Agenten-Kette)
GET    /v1/runs/{run_id}              -> Lauf-Status
GET    /v1/runs/{run_id}/findings     -> Findings (paginiert, filterbar)
GET    /v1/runs/{run_id}/kill-list    -> Abschaltkandidaten
GET    /v1/runs/{run_id}/report.pdf   -> Report-Download

# Governance
POST   /v1/findings/{id}/review       -> {decision, note, reviewer}
GET    /v1/audit?tenant=...&from=...  -> Audit-Log
```

**Design-Regeln**
- Agenten-Auslösung ist immer ein **async Job** mit Polling (`/jobs`, `/runs`).
- Schreibzugriff auf Findings nur über `/review` (Human-in-the-loop).
- Report ist **idempotent je run_id** (Reproduzierbarkeit).
