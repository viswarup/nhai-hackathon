from __future__ import annotations

import json
import os
import time
from typing import Any, Optional

from backend.models import DAG_NODES, ExtractedFact, Observation
from backend.extractors.tcs_cad_extractor import extract_tcs_cad
from backend.extractors.pdf_extractor import (
    extract_tcs_schedule_pdf,
    extract_schedule_b,
    extract_schedule_d,
    extract_draft_dpr,
)
from backend.extractors.xlsx_extractor import extract_cost_estimate, extract_curve_reports
from backend.extractors.pptx_extractor import extract_patsc_ppt
from backend.validators.hygiene import run_hygiene_checks
from backend.validators.tcs_audit import run_tcs_audit
from backend.validators.structures import run_structure_checks
from backend.validators.geometry_irc import run_geometry_irc_checks
from backend.validators.cost_land import run_cost_land_checks
from backend.storage import save_audit_to_db


def _find_file(data_dir: str, candidates: list[str]) -> Optional[str]:
    for root, _, files in os.walk(data_dir):
        if "nhai-dpr-inspector" in root:
            continue
        for f in files:
            if f.startswith("~$"):
                continue
            fl = f.lower()
            if all(c.lower() in fl for c in candidates):
                return os.path.join(root, f)
    return None


def _compute_dag_status(observations: list[Observation]) -> list[dict[str, Any]]:
    sev_rank = {"Critical": 3, "Major": 2, "Minor": 1, "Advisory": 0}
    node_obs: dict[str, list[Observation]] = {n["id"]: [] for n in DAG_NODES}
    tainted_by_upstream: set[str] = set()

    for o in observations:
        if o.dag_node in node_obs:
            node_obs[o.dag_node].append(o)
        if o.severity in ("Critical", "Major"):
            for imp in o.impact_nodes:
                if imp != o.dag_node:
                    tainted_by_upstream.add(imp)

    out = []
    for n in DAG_NODES:
        nid = n["id"]
        lst = node_obs[nid]
        max_rank = max((sev_rank.get(o.severity, 0) for o in lst), default=0)
        if max_rank >= 3:
            status = "Fail"
        elif max_rank == 2 or nid in tainted_by_upstream:
            status = "Warn"
        else:
            status = "Pass"
        out.append({
            **n,
            "status": status,
            "direct_count": len(lst),
            "critical_count": sum(1 for o in lst if o.severity == "Critical"),
            "major_count": sum(1 for o in lst if o.severity == "Major"),
            "tainted_downstream": nid in tainted_by_upstream,
        })
    return out


def run_pipeline(data_dir: str, out_dir: str, rules_path: str) -> dict[str, Any]:
    t0 = time.time()
    evidence_dir = os.path.join(out_dir, "evidence")
    os.makedirs(evidence_dir, exist_ok=True)

    with open(rules_path, "r", encoding="utf-8") as f:
        rules = json.load(f)

    # Locate the core DPR files
    p_sched_b = _find_file(data_dir, ["schedule b", ".pdf"])
    p_sched_d = _find_file(data_dir, ["schedule d", ".pdf"])
    p_cost_xls = _find_file(data_dir, ["cost estimate", ".xlsx"])
    p_ppt = _find_file(data_dir, ["patsc ppt", ".pptx"])
    p_tcs_sched = _find_file(data_dir, ["tcs schedule", ".pdf"])
    p_tcs_cad = _find_file(data_dir, ["tcs", ".pdf"])
    if p_tcs_cad == p_tcs_sched:
        # find the drawing PDF specifically
        for root, _, files in os.walk(data_dir):
            if "nhai-dpr-inspector" in root:
                continue
            for f in files:
                if f.lower().endswith(".pdf") and "tcs" in f.lower() and "schedule" not in f.lower():
                    p_tcs_cad = os.path.join(root, f)
    p_curve_xls = _find_file(data_dir, ["curve reports", ".xlsx"])
    p_draft_dpr = _find_file(data_dir, ["draft dpr", ".pdf"])

    missing = [name for name, p in [
        ("Schedule B", p_sched_b), ("Cost Estimate", p_cost_xls), ("PATSC PPT", p_ppt),
        ("TCS Schedule", p_tcs_sched), ("TCS Drawings", p_tcs_cad), ("Curve Reports", p_curve_xls),
        ("Draft DPR", p_draft_dpr),
    ] if not p]
    if missing:
        raise FileNotFoundError(f"Missing core DPR files in '{data_dir}': {missing}")

    # Stage 1: Modality Extraction
    sched_b = extract_schedule_b(p_sched_b, evidence_dir)
    sched_d = extract_schedule_d(p_sched_d, evidence_dir) if p_sched_d else {}
    tcs_sched = extract_tcs_schedule_pdf(p_tcs_sched, evidence_dir)
    tcs_cad = extract_tcs_cad(p_tcs_cad, evidence_dir)
    cost_xls = extract_cost_estimate(p_cost_xls)
    curve_xls = extract_curve_reports(p_curve_xls)
    ppt_data = extract_patsc_ppt(p_ppt)
    draft_dpr = extract_draft_dpr(p_draft_dpr, evidence_dir)

    documents = [
        {"doc_id": "DOC_SCHED_B", "file_name": os.path.basename(p_sched_b), "doc_type": "Schedule PDF", "count": sched_b["total_pages"]},
        {"doc_id": "DOC_SCHED_D", "file_name": os.path.basename(p_sched_d) if p_sched_d else "N/A", "doc_type": "Schedule PDF", "count": sched_d.get("total_pages", 0)},
        {"doc_id": "DOC_COST_XLS", "file_name": os.path.basename(p_cost_xls), "doc_type": "BOQ Workbook", "count": cost_xls["total_sheets"]},
        {"doc_id": "DOC_PATSC_PPT", "file_name": os.path.basename(p_ppt), "doc_type": "PATSC Deck", "count": ppt_data["total_slides"]},
        {"doc_id": "DOC_TCS_SCHED", "file_name": os.path.basename(p_tcs_sched), "doc_type": "Schedule PDF", "count": len(tcs_sched["segments"])},
        {"doc_id": "DOC_TCS_CAD", "file_name": os.path.basename(p_tcs_cad), "doc_type": "CAD Drawings", "count": tcs_cad["total_pages"]},
        {"doc_id": "DOC_CURVE_XLS", "file_name": os.path.basename(p_curve_xls), "doc_type": "Geometry Workbook", "count": len(curve_xls["vertical_curves"])},
        {"doc_id": "DOC_MAIN_DPR", "file_name": os.path.basename(p_draft_dpr), "doc_type": "Main DPR PDF", "count": draft_dpr["total_pages"]},
    ]

    all_facts: list[ExtractedFact] = (
        sched_b["facts"] + tcs_sched["facts"] + tcs_cad["facts"] + cost_xls["facts"] + ppt_data["facts"] + draft_dpr["facts"]
    )

    # Stage 2: Execute 5 Audit Engines along the DAG
    observations: list[Observation] = []
    observations.extend(run_hygiene_checks(ppt_data, sched_d, cost_xls, curve_xls))
    tcs_obs, tcs_matrix = run_tcs_audit(tcs_sched, tcs_cad, sched_b, cost_xls, rules)
    observations.extend(tcs_obs)
    str_obs, str_matrix = run_structure_checks(sched_b, ppt_data, cost_xls)
    observations.extend(str_obs)
    irc_obs, geom_flags = run_geometry_irc_checks(curve_xls, sched_b, rules)
    observations.extend(irc_obs)
    fin_obs, cost_matrix = run_cost_land_checks(cost_xls, ppt_data, draft_dpr)
    observations.extend(fin_obs)

    sev_order = {"Critical": 0, "Major": 1, "Minor": 2, "Advisory": 3}
    observations.sort(key=lambda o: (sev_order.get(o.severity, 9), o.obs_id))

    dag_status = _compute_dag_status(observations)
    elapsed = round(time.time() - t0, 2)

    recap_kpis = cost_xls["recap_ham"]["kpis"]
    bundle = {
        "project": {
            "name": "NH-753B (GJ/MH Border – Sagbara – Dediapada – Netrang)",
            "state": "Gujarat (Narmada & Bharuch Districts)",
            "mode": "Hybrid Annuity Mode (HAM)",
            "design_chainage": "116+670 to 172+900",
            "length_km": 56.23,
            "existing_length_km": 56.355,
            "base_civil_cost_cr": round(recap_kpis.get("base_civil_cost_cr") or 0, 2),
            "total_project_cost_cr": round(recap_kpis.get("total_project_cost_ham_cr") or 0, 2),
            "audit_runtime_sec": elapsed,
            "mode_label": "Live DPR Audit",
        },
        "summary": {
            "total_observations": len(observations),
            "by_severity": {
                s: sum(1 for o in observations if o.severity == s)
                for s in ("Critical", "Major", "Minor", "Advisory")
            },
            "by_suite": {
                su: sum(1 for o in observations if o.suite == su)
                for su in ("Hygiene", "TCS_CAD", "Structures", "Geometry_IRC", "Cost_Land")
            },
            "facts_extracted": len(all_facts),
            "cad_sheets_parsed": len(tcs_cad["tcs_drawings"]),
            "curves_checked": len(curve_xls["horizontal_curves"]) + len(curve_xls["vertical_curves"]),
        },
        "documents": documents,
        "dag_nodes": dag_status,
        "corridor_strip": {
            "start_m": 116670,
            "end_m": 172900,
            "tcs_segments": tcs_sched["segments"],
            "geometry_flags": geom_flags,
        },
        "matrices": {
            "structures": str_matrix,
            "tcs": tcs_matrix,
            "cost_land": cost_matrix,
        },
        "observations": [o.to_dict() for o in observations],
    }

    db_path = os.path.join(out_dir, "dpr_audit.db")
    save_audit_to_db(db_path, documents, all_facts, observations)

    json_path = os.path.join(out_dir, "audit_bundle.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(bundle, f, indent=2)

    return bundle
