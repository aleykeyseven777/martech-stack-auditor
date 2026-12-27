"""Spine API — Pydantic-Schemas (Request/Response)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(examples=["demo@spine.io"])
    password: str = Field(examples=["demo"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600


class MeResponse(BaseModel):
    user: str
    tenant_id: str
    tenant_name: str
    plan: str


class ConnectionOut(BaseModel):
    id: str
    tenant_id: str
    vendor: str
    kind: str
    endpoint: str
    scopes: list[str]
    status: str
    created_at: float


class ConnectStart(BaseModel):
    vendor: str


class ConnectStartOut(BaseModel):
    connection_id: str
    authorize_url: str
    state: str


class RunOut(BaseModel):
    id: str
    tenant_id: str
    status: str
    created_at: float
    finished_at: float | None = None
    counts: dict[str, int] = {}
    report_ref: str | None = None


class FindingOut(BaseModel):
    id: str
    run_id: str
    type: str
    severity: str
    title: str
    narrative: str
    evidence: dict[str, Any]
    confidence: float
    status: str
    review_note: str | None = None
    reviewer: str | None = None


class KillCandidateOut(BaseModel):
    connection: str
    est_savings: float
    risk: str
    owner: str
    evidence: dict[str, Any]


class ReviewRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = ""
    reviewer: str = ""


class AuditEntryOut(BaseModel):
    id: int
    tenant_id: str
    actor: str
    action: str
    target: str
    at: float
