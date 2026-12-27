"""
Spine — Migrations-Runner (Sprint 0 / S0-1).

Fuehrt db/schema.sql gegen PostgreSQL aus (idempotent ueber CREATE ... IF NOT EXISTS
fuer Extensions; Tabellen werden nur angelegt, wenn die DB leer ist) und legt
optional einen Demo-Tenant an, damit man sofort testen kann.

Nutzung:
    python db/migrate.py                 # schema + demo tenant
    python db/migrate.py --no-demo       # nur schema
    python db/migrate.py --check         # nur verbinden, Tabellen zaehlen

Verbindung via Umgebungsvariable:
    SPINE_DB_URL=postgresql://spine:spine_local_dev@localhost:5432/spine
oder Standard (siehe DEFAULT_DSN).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

DEFAULT_DSN = os.environ.get(
    "SPINE_DB_URL",
    "postgresql://spine:spine_local_dev@localhost:5432/spine",
)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

EXPECTED_TABLES = [
    "tenant", "sys_connection", "sys_entity", "sys_field", "sys_identifier",
    "identity_edge", "scan_run", "redundancy", "finding", "kill_candidate",
    "audit_log", "license", "connector_registry", "deployment",
    "finding_summary", "report_artifact",
]


def connect(dsn: str):
    try:
        import psycopg  # psycopg 3
    except ImportError:
        try:
            import psycopg2 as psycopg  # Fallback
        except ImportError:
            sys.exit("FEHLER: psycopg (3) oder psycopg2 nicht installiert. "
                     "Install: pip install 'psycopg[binary]'")
    return psycopg.connect(dsn)


def run_schema(conn) -> None:
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()
    print("Schema angewendet.")


def count_tables(conn) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = ANY(%s)",
            (EXPECTED_TABLES,),
        )
        return cur.fetchone()[0]


def upsert_demo_tenant(conn) -> str:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO tenant (name, plan) VALUES (%s, %s) "
            "ON CONFLICT DO NOTHING RETURNING id",
            ("Demo Retailer", "trial"),
        )
        row = cur.fetchone()
        if row:
            tenant_id = row[0]
        else:
            cur.execute("SELECT id FROM tenant WHERE name = %s", ("Demo Retailer",))
            tenant_id = cur.fetchone()[0]
        # Zwei Demo-Connections (Salesforce + ESP) als Startpunkt
        cur.execute(
            "INSERT INTO sys_connection (tenant_id, vendor, kind, endpoint, auth_ref, scopes) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (tenant_id, "salesforce", "CRM", "https://login.salesforce.com",
             "secret://demo/salesforce", ["api", "refresh_token"]),
        )
        cur.execute(
            "INSERT INTO sys_connection (tenant_id, vendor, kind, endpoint, auth_ref, scopes) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (tenant_id, "klaviyo", "ESP", "https://a.klaviyo.com",
             "secret://demo/klaviyo", ["profiles:read"]),
        )
        # Connector-Registry-Grundbestand
        cur.execute(
            "INSERT INTO connector_registry (id, version, vendor, kind, capabilities) "
            "VALUES ('salesforce', '0.1.0', 'salesforce', 'CRM', %s) "
            "ON CONFLICT (id) DO NOTHING",
            ('{"read_only": true, "entities": ["Contact", "Account", "Lead"]}',),
        )
        cur.execute(
            "INSERT INTO connector_registry (id, version, vendor, kind, capabilities) "
            "VALUES ('klaviyo', '0.1.0', 'klaviyo', 'ESP', %s) "
            "ON CONFLICT (id) DO NOTHING",
            ('{"read_only": true, "entities": ["Profile", "List"]}',),
        )
    conn.commit()
    print(f"Demo-Tenant angelegt: {tenant_id}")
    return str(tenant_id)


def main() -> None:
    ap = argparse.ArgumentParser(description="Spine DB-Migration")
    ap.add_argument("--no-demo", action="store_true", help="keinen Demo-Tenant anlegen")
    ap.add_argument("--check", action="store_true", help="nur Tabellen zaehlen")
    ap.add_argument("--dsn", default=DEFAULT_DSN, help="DB-Connection-String")
    args = ap.parse_args()

    conn = connect(args.dsn)
    try:
        if args.check:
            n = count_tables(conn)
            print(f"Vorhandene Tabellen: {n}/{len(EXPECTED_TABLES)}")
            return
        run_schema(conn)
        n = count_tables(conn)
        print(f"Tabellen vorhanden: {n}/{len(EXPECTED_TABLES)}")
        if n < len(EXPECTED_TABLES):
            missing = set(EXPECTED_TABLES)
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public'"
                )
                missing -= {r[0] for r in cur.fetchall()}
            sys.exit(f"FEHLER: fehlende Tabellen: {sorted(missing)}")
        if not args.no_demo:
            upsert_demo_tenant(conn)
        print("Migration OK.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
