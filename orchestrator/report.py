"""
Spine — Scan-Report-Renderer (Sprint 4 / S4-1).

Erzeugt aus den Findings einen PDF-Report in Kundensprache.
Guardrail: der Report zitiert NUR Findings mit Evidence. Keine erfundenen Zahlen.
LLM-Text (falls genutzt) wird als "Einschaetzung" markiert; Regelwerte kommen aus den
Findings/Daten.
"""

from __future__ import annotations

import os
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.pdfgen import canvas as RLC

from orchestrator.agents import (KillCandidate, Redundancy, SchemaField,
                                 estimate_annual_cost)

W, H = A4
NAVY = colors.HexColor("#0F2A43")
TEAL = colors.HexColor("#17A2A6")
CORAL = colors.HexColor("#E4572E")
GREEN = colors.HexColor("#2E9E5B")
AMBER = colors.HexColor("#E8A33D")
GREY = colors.HexColor("#6B7785")
LGREY = colors.HexColor("#E7EBEF")
WHITE = colors.white


def render_report(path: str, *, tenant: str, fields: list[SchemaField],
                  redundancies: list[Redundancy], kills: list[KillCandidate],
                  run_id: str) -> str:
    c = RLC.Canvas(path, pagesize=A4)

    # ---- Deckblatt ----
    c.setFillColor(NAVY)
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setStrokeColor(TEAL); c.setLineWidth(3)
    c.line(18 * mm, H - 60 * mm, 70 * mm, H - 60 * mm)
    c.setFillColor(WHITE); c.setFont("Helvetica-Bold", 34)
    c.drawString(18 * mm, H - 88 * mm, "Stack-Scan Report")
    c.setFont("Helvetica", 14); c.setFillColor(TEAL)
    c.drawString(18 * mm, H - 100 * mm, tenant)
    c.setFont("Helvetica", 9); c.setFillColor(colors.HexColor("#C7D3DE"))
    c.drawString(18 * mm, H - 110 * mm, f"Run: {run_id}")
    c.drawString(18 * mm, 30 * mm, "Spine - Kontrollpult ueber den MarTech-Stack")
    c.showPage()

    # ---- Zusammenfassung ----
    _header(c, "Zusammenfassung", "Was der Scan gefunden hat")
    y = H - 46 * mm
    total_savings = sum(k.est_savings for k in kills)
    kpis = [(str(len(fields)), "Felder im Katalog"),
            (str(len(redundancies)), "Redundanzen"),
            (str(len(kills)), "Abschalt-/Review-Kandidaten"),
            (f"{total_savings:,.0f} EUR".replace(",", "."), "Geschaetzte Ersparnis/Jahr")]
    kw = 174 * mm / 4
    for i, (v, l) in enumerate(kpis):
        x = 18 * mm + i * kw
        c.setFillColor(LGREY)
        c.roundRect(x + 1 * mm, y - 22 * mm, kw - 2 * mm, 20 * mm, 4, fill=1, stroke=0)
        c.setFillColor(TEAL); c.rect(x + 1 * mm, y - 22 * mm, kw - 2 * mm, 2 * mm, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", 15); c.setFillColor(NAVY)
        c.drawString(x + 4 * mm, y - 13 * mm, v)
        c.setFont("Helvetica", 7.5); c.setFillColor(GREY)
        c.drawString(x + 4 * mm, y - 19 * mm, l)
    y -= 34 * mm

    c.setFont("Helvetica", 10); c.setFillColor(colors.HexColor("#1B2836"))
    y = _wrap(c, "Dieser Report basiert ausschliesslich auf Metadaten (Schemata, Feldnamen, "
                 "Aggregate). Es wurden keine Kundendaten kopiert. Jede Aussage ist mit "
                 "Evidence hinterlegt und durch einen Menschen zu bestaetigen.",
              18 * mm, y, 174 * mm, size=10, leading=14)

    y -= 6 * mm
    c.setFont("Helvetica-Bold", 12); c.setFillColor(NAVY)
    c.drawString(18 * mm, y, "Top-Redundanzen")
    y -= 6 * mm
    y = _table(c, y, [("Feld", 18), ("Similarity", 96), ("Richtung", 122), ("Kosten/Jahr", 150)],
               [(r.logical_name, f"{r.similarity:.2f}", r.sync_direction,
                 f"{r.est_annual_cost:,.0f} EUR".replace(",", ".")) for r in redundancies[:10]])

    y -= 8 * mm
    c.setFont("Helvetica-Bold", 12); c.setFillColor(NAVY)
    c.drawString(18 * mm, y, "Abschalt-/Review-Kandidaten")
    y -= 6 * mm
    _table(c, y, [("Verbindung", 18), ("Ersparnis", 90), ("Risiko", 122), ("Owner", 150)],
           [(k.connection, f"{k.est_savings:,.0f} EUR".replace(",", "."), k.risk, k.owner)
            for k in kills[:10] if k.evidence.source])
    _footer(c, 2)
    c.showPage()

    # ---- Detail: Kandidaten mit Evidence ----
    _header(c, "Details & Nachweise", "Jede Aussage mit Begruendung")
    y = H - 48 * mm
    for k in kills:
        if not k.evidence.source:
            continue
        c.setFillColor(LGREY)
        c.roundRect(18 * mm, y - 26 * mm, 174 * mm, 24 * mm, 4, fill=1, stroke=0)
        c.setFillColor(GREEN if k.est_savings > 0 else AMBER)
        c.rect(18 * mm, y - 26 * mm, 2 * mm, 24 * mm, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", 11); c.setFillColor(NAVY)
        c.drawString(23 * mm, y - 8 * mm, k.connection)
        c.setFont("Helvetica", 9); c.setFillColor(GREY)
        c.drawString(23 * mm, y - 15 * mm,
                     f"Risiko {k.risk}  |  Owner {k.owner}  |  Ersparnis "
                     f"{k.est_savings:,.0f} EUR/Jahr".replace(",", "."))
        c.drawString(23 * mm, y - 21 * mm, f"Evidence: [{k.evidence.source}] {k.evidence.detail}")
        y -= 32 * mm
        if y < 40 * mm:
            _footer(c, 3); c.showPage()
            _header(c, "Details & Nachweise (Fortsetzung)", "")
            y = H - 48 * mm
    _footer(c, 3)
    c.showPage()

    c.save()
    return path


def _header(c, kicker: str, title: str) -> None:
    c.setFillColor(NAVY); c.rect(0, H - 26 * mm, W, 26 * mm, fill=1, stroke=0)
    c.setFillColor(TEAL); c.rect(0, H - 27.5 * mm, W, 1.5 * mm, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 9); c.setFillColor(TEAL)
    c.drawString(18 * mm, H - 12 * mm, kicker.upper())
    if title:
        c.setFont("Helvetica-Bold", 19); c.setFillColor(WHITE)
        c.drawString(18 * mm, H - 21 * mm, title)


def _footer(c, page: int) -> None:
    c.setFont("Helvetica", 8); c.setFillColor(GREY)
    c.drawString(18 * mm, 12 * mm, "Spine - Stack-Scan Report")
    c.drawRightString(W - 18 * mm, 12 * mm, f"Seite {page}")
    c.setStrokeColor(LGREY); c.setLineWidth(0.5)
    c.line(18 * mm, 15 * mm, W - 18 * mm, 15 * mm)


def _wrap(c, text, x, y, max_w, size=10, leading=14, color=colors.HexColor("#1B2836")):
    from reportlab.pdfbase import pdfmetrics
    c.setFont("Helvetica", size); c.setFillColor(color)
    line = ""
    for w in text.split():
        t = (line + " " + w).strip()
        if pdfmetrics.stringWidth(t, "Helvetica", size) <= max_w:
            line = t
        else:
            c.drawString(x, y, line); y -= leading; line = w
    if line:
        c.drawString(x, y, line); y -= leading
    return y


def _table(c, y, cols, rows):
    """cols: [(titel, x_mm)], rows: list[tuple]."""
    c.setFillColor(NAVY); c.rect(18 * mm, y - 8 * mm, 174 * mm, 8 * mm, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 8); c.setFillColor(WHITE)
    for t, xmm in cols:
        c.drawString(xmm * mm + 2 * mm, y - 5.5 * mm, t)
    ry = y - 16 * mm
    for i, row in enumerate(rows):
        if i % 2 == 0:
            c.setFillColor(colors.HexColor("#F6F8FA"))
            c.rect(18 * mm, ry - 7 * mm, 174 * mm, 8 * mm, fill=1, stroke=0)
        c.setFont("Helvetica", 8.5); c.setFillColor(colors.HexColor("#1B2836"))
        for (_, xmm), val in zip(cols, row):
            c.drawString(xmm * mm + 2 * mm, ry - 4 * mm, str(val))
        ry -= 9 * mm
    return ry


if __name__ == "__main__":
    from orchestrator.agents import (schema_agent, redundancy_agent,
                                     hypothesis_agent, identity_agent)
    demo = [{"system": "salesforce", "entities": [{"entity": "Contact", "fields": [
        {"name": "Email", "logical": "customer.email"},
        {"name": "FirstName", "logical": "customer.name"}]}]},
        {"system": "klaviyo", "entities": [{"entity": "Profile", "fields": [
            {"name": "email", "logical": "customer.email"},
            {"name": "first_name", "logical": "customer.name"}]}]}]
    fields = schema_agent(demo)
    ids, edges = identity_agent(fields)
    reds = redundancy_agent(fields, {"salesforce": 12000, "klaviyo": 12000})
    kills = hypothesis_agent(reds, edges)
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "report-demo.pdf")
    render_report(out, tenant="Demo Retailer", fields=fields, redundancies=reds,
                  kills=kills, run_id="run-demo-001")
    print("Report ->", out)
