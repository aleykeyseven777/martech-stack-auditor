export type Me = {
  user: string;
  tenant_id: string;
  tenant_name: string;
  plan: string;
};

export type Connection = {
  id: string;
  vendor: string;
  kind: string;
  endpoint: string;
  scopes: string[];
  status: string;
  created_at: number;
};

export type Run = {
  id: string;
  status: string;
  created_at: number;
  finished_at: number | null;
  counts: Record<string, number>;
  report_ref: string | null;
};

export type Finding = {
  id: string;
  run_id: string;
  type: string;
  severity: string;
  title: string;
  narrative: string;
  evidence: { source: string; detail: string; meta: Record<string, unknown> };
  confidence: number;
  status: string;
};

export type KillCandidate = {
  connection: string;
  est_savings: number;
  risk: string;
  owner: string;
  evidence: { source: string; detail: string; meta: Record<string, unknown> };
};

export type AuditEntry = {
  id: number;
  actor: string;
  action: string;
  target: string;
  at: number;
};
