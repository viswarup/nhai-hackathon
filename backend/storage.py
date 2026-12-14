from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from backend.models import ExtractedFact, Observation


def init_db(db_path: str) -> None:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS documents (
            doc_id TEXT PRIMARY KEY,
            file_name TEXT NOT NULL,
            doc_type TEXT NOT NULL,
            page_or_sheet_count INTEGER,
            metadata_json TEXT
        );
        CREATE TABLE IF NOT EXISTS extracted_facts (
            fact_id TEXT PRIMARY KEY,
            unit_type TEXT NOT NULL,
            entity_key TEXT NOT NULL,
            chainage_start_m INTEGER,
            chainage_end_m INTEGER,
            value_json TEXT NOT NULL,
            provenance_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS observations (
            obs_id TEXT PRIMARY KEY,
            suite TEXT NOT NULL,
            dag_node TEXT NOT NULL,
            severity TEXT NOT NULL,
            discipline TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            rule_ref TEXT NOT NULL,
            suggested_action TEXT NOT NULL,
            chainage_start_m INTEGER,
            chainage_end_m INTEGER,
            source_a_json TEXT,
            source_b_json TEXT,
            impact_nodes_json TEXT
        );
        CREATE TABLE IF NOT EXISTS officer_reviews (
            obs_id TEXT PRIMARY KEY,
            status TEXT NOT NULL DEFAULT 'Pending',
            remark TEXT NOT NULL DEFAULT '',
            reviewed_by TEXT NOT NULL DEFAULT 'PATSC Reviewing Officer',
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()


def save_audit_to_db(
    db_path: str,
    documents: list[dict[str, Any]],
    facts: list[ExtractedFact],
    observations: list[Observation],
) -> None:
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("DELETE FROM documents")
    cur.execute("DELETE FROM extracted_facts")
    cur.execute("DELETE FROM observations")

    for d in documents:
        cur.execute(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?)",
            (d["doc_id"], d["file_name"], d["doc_type"], d.get("count", 0), json.dumps(d.get("meta", {}))),
        )

    for f in facts:
        cur.execute(
            "INSERT OR REPLACE INTO extracted_facts VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                f.fact_id,
                f.unit_type,
                f.entity_key,
                f.chainage_start_m,
                f.chainage_end_m,
                json.dumps(f.value),
                json.dumps(f.provenance.to_dict()),
            ),
        )

    now = datetime.now(timezone.utc).isoformat()
    for o in observations:
        cur.execute(
            "INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                o.obs_id,
                o.suite,
                o.dag_node,
                o.severity,
                o.discipline,
                o.title,
                o.description,
                o.rule_ref,
                o.suggested_action,
                o.chainage_start_m,
                o.chainage_end_m,
                json.dumps(o.source_a.to_dict()) if o.source_a else None,
                json.dumps(o.source_b.to_dict()) if o.source_b else None,
                json.dumps(o.impact_nodes),
            ),
        )
        cur.execute(
            "INSERT OR IGNORE INTO officer_reviews (obs_id, status, remark, updated_at) VALUES (?, 'Pending', '', ?)",
            (o.obs_id, now),
        )

    conn.commit()
    conn.close()


def get_reviews_map(db_path: str) -> dict[str, dict[str, str]]:
    if not os.path.exists(db_path):
        return {}
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT obs_id, status, remark, reviewed_by, updated_at FROM officer_reviews")
    rows = cur.fetchall()
    conn.close()
    return {
        r[0]: {"status": r[1], "remark": r[2], "reviewed_by": r[3], "updated_at": r[4]}
        for r in rows
    }


def upsert_review(db_path: str, obs_id: str, status: str, remark: str, reviewed_by: str = "PATSC Reviewing Officer") -> dict[str, str]:
    now = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO officer_reviews (obs_id, status, remark, reviewed_by, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(obs_id) DO UPDATE SET status=excluded.status, remark=excluded.remark, reviewed_by=excluded.reviewed_by, updated_at=excluded.updated_at
        """,
        (obs_id, status, remark, reviewed_by, now),
    )
    conn.commit()
    conn.close()
    return {"status": status, "remark": remark, "reviewed_by": reviewed_by, "updated_at": now}


def export_observation_memo_xlsx(bundle: dict[str, Any], reviews: dict[str, dict[str, str]], out_xlsx: str, only_confirmed: bool = False) -> str:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "NHAI Observation Memo"

    proj = bundle.get("project", {})
    ws.merge_cells("A1:J1")
    ws["A1"] = f"NHAI DPR Appraisal Observation Sheet — {proj.get('name', 'Highway DPR')} ({proj.get('length_km', '')} km)"
    ws["A1"].font = Font(bold=True, size=13, color="FFFFFF")
    ws["A1"].fill = PatternFill("solid", fgColor="0F2942")
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28

    headers = [
        "Sr. No.",
        "Obs ID",
        "Severity",
        "Discipline",
        "Chainage",
        "Observation & Discrepancy",
        "Source Evidence",
        "IRC / Schedule Clause",
        "Suggested Compliance Action",
        "Officer Status & Remark",
    ]
    ws.append(headers)
    hdr_fill = PatternFill("solid", fgColor="1E40AF")
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=2, column=c)
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    sev_colors = {
        "Critical": "FEE2E2",
        "Major": "FEF3C7",
        "Minor": "DBEAFE",
        "Advisory": "DCFCE7",
    }

    sr = 1
    for o in bundle.get("observations", []):
        rev = reviews.get(o["obs_id"], {"status": "Pending", "remark": ""})
        if only_confirmed and rev["status"] != "Confirmed":
            continue
        if rev["status"] == "Dismissed" and not only_confirmed:
            continue

        src_parts = []
        if o.get("source_a"):
            src_parts.append(f"A: {o['source_a']['file_name']} ({o['source_a'].get('location', {})})")
        if o.get("source_b"):
            src_parts.append(f"B: {o['source_b']['file_name']} ({o['source_b'].get('location', {})})")

        status_str = f"[{rev['status']}] {rev.get('remark', '')}".strip()
        row_vals = [
            sr,
            o["obs_id"],
            o["severity"],
            o["discipline"],
            o.get("chainage_label", "Project-Wide"),
            f"{o['title']}\n{o['description']}",
            "\n".join(src_parts),
            o["rule_ref"],
            o["suggested_action"],
            status_str,
        ]
        ws.append(row_vals)
        r_idx = ws.max_row
        fill_hex = sev_colors.get(o["severity"], "FFFFFF")
        ws.cell(row=r_idx, column=3).fill = PatternFill("solid", fgColor=fill_hex)
        for c in range(1, len(headers) + 1):
            ws.cell(row=r_idx, column=c).alignment = Alignment(vertical="top", wrap_text=True)
        sr += 1

    widths = [8, 13, 11, 20, 18, 46, 36, 26, 38, 24]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = w

    os.makedirs(os.path.dirname(out_xlsx), exist_ok=True)
    wb.save(out_xlsx)
    return out_xlsx
