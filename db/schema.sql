-- Spine — Metadata Store & Control Plane
-- Ziel: PostgreSQL 14+
-- Zone A (Tenant-Domain) und Zone B (Control Plane).
-- Tenant-Trennung: schema-per-tenant oder tenant_id-Spalte + RLS (siehe Hinweis unten).

CREATE EXTENSION IF NOT EXISTS "pgcrypto";  -- gen_random_uuid()

-- =========================================================
-- ZONE A — Tenant-Domain (Metadata Store)
-- =========================================================

CREATE TYPE system_kind AS ENUM ('CRM', 'ESP', 'SHOP', 'DWH', 'TAG');
CREATE TYPE pii_class AS ENUM ('none', 'quasi', 'direct', 'sensitive');
CREATE TYPE id_kind AS ENUM ('email', 'device', 'loyalty', 'crm', 'order');
CREATE TYPE edge_status AS ENUM ('proposed', 'confirmed', 'rejected');
CREATE TYPE finding_type AS ENUM ('redundancy', 'id_gap', 'kill_candidate');
CREATE TYPE finding_status AS ENUM ('new', 'reviewed', 'approved', 'rejected');

CREATE TABLE tenant (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL,
    plan        TEXT NOT NULL DEFAULT 'trial',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE sys_connection (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    vendor      TEXT NOT NULL,
    kind        system_kind NOT NULL,
    endpoint    TEXT,
    auth_ref    TEXT,                       -- Verweis auf Secret-Store, KEIN Secret
    status      TEXT NOT NULL DEFAULT 'connected',
    scopes      TEXT[],
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_conn_tenant ON sys_connection(tenant_id);

CREATE TABLE sys_entity (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    connection_id  UUID NOT NULL REFERENCES sys_connection(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    row_estimate   BIGINT,
    discovered_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_entity_conn ON sys_entity(connection_id);

CREATE TABLE sys_field (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_id      UUID NOT NULL REFERENCES sys_entity(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    logical_name   TEXT,
    data_type      TEXT,
    sample_shape   JSONB,                   -- {pattern, min, max, k_anon}  KEIN PII
    pii_class      pii_class NOT NULL DEFAULT 'none',
    coverage_pct   NUMERIC(5,2),
    nullable_pct   NUMERIC(5,2)
);
CREATE INDEX idx_field_entity ON sys_field(entity_id);

CREATE TABLE sys_identifier (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    field_id    UUID NOT NULL REFERENCES sys_field(id) ON DELETE CASCADE,
    kind        id_kind NOT NULL,
    hashing     TEXT,
    confidence  NUMERIC(4,3),
    evidence    JSONB
);
CREATE INDEX idx_identifier_field ON sys_identifier(field_id);

CREATE TABLE identity_edge (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    id_a        UUID NOT NULL REFERENCES sys_identifier(id) ON DELETE CASCADE,
    id_b        UUID NOT NULL REFERENCES sys_identifier(id) ON DELETE CASCADE,
    confidence  NUMERIC(4,3) NOT NULL,
    purpose     TEXT,
    status      edge_status NOT NULL DEFAULT 'proposed',
    evidence    JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE scan_run (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id    UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    started_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at  TIMESTAMPTZ,
    status       TEXT NOT NULL DEFAULT 'running',
    report_ref   TEXT
);
CREATE INDEX idx_run_tenant ON scan_run(tenant_id);

CREATE TABLE redundancy (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    field_a           UUID NOT NULL REFERENCES sys_field(id) ON DELETE CASCADE,
    field_b           UUID NOT NULL REFERENCES sys_field(id) ON DELETE CASCADE,
    similarity        NUMERIC(4,3) NOT NULL,
    sync_direction    TEXT,
    est_annual_cost   NUMERIC(12,2),
    evidence          JSONB
);

CREATE TABLE finding (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id       UUID NOT NULL REFERENCES scan_run(id) ON DELETE CASCADE,
    type         finding_type NOT NULL,
    severity     TEXT,
    title        TEXT NOT NULL,
    narrative    TEXT,
    evidence     JSONB,
    confidence   NUMERIC(4,3),
    status       finding_status NOT NULL DEFAULT 'new'
);
CREATE INDEX idx_finding_run ON finding(run_id);

CREATE TABLE kill_candidate (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    connection_ref  UUID,
    est_savings     NUMERIC(12,2),
    risk            TEXT,
    owner           TEXT,
    status          TEXT NOT NULL DEFAULT 'review',
    evidence        JSONB
);

CREATE TABLE audit_log (
    id          BIGSERIAL PRIMARY KEY,
    tenant_id   UUID,
    actor       TEXT,
    action      TEXT NOT NULL,
    target      TEXT,
    at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- =========================================================
-- ZONE B — Control Plane
-- =========================================================

CREATE TABLE license (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id          UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    seats              INT,
    systems_connected  INT,
    valid_until        DATE
);

CREATE TABLE connector_registry (
    id            TEXT PRIMARY KEY,
    version       TEXT NOT NULL,
    vendor        TEXT NOT NULL,
    kind          system_kind NOT NULL,
    capabilities  JSONB
);

CREATE TABLE deployment (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    mode            TEXT NOT NULL DEFAULT 'docker',  -- docker|k8s|cloud
    last_heartbeat  TIMESTAMPTZ,
    agent_version   TEXT
);

CREATE TABLE finding_summary (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    run_id      UUID,
    type        finding_type NOT NULL,
    count       INT NOT NULL DEFAULT 0,
    est_value   NUMERIC(12,2)
);

CREATE TABLE report_artifact (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    run_id      UUID NOT NULL,
    uri         TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- =========================================================
-- Tenant-Trennung (empfohlen: RLS statt schema-per-tenant)
-- =========================================================
-- ALTER TABLE sys_connection ENABLE ROW LEVEL SECURITY;
-- CREATE POLICY tenant_isolation ON sys_connection
--   USING (tenant_id = current_setting('app.tenant_id')::uuid);
-- (analog fuer alle tenant-gebundenen Zone-A-Tabellen)
