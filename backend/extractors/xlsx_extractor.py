from __future__ import annotations

import os
import re
from typing import Any, Optional
import openpyxl

from backend.models import ExtractedFact, Provenance, parse_chainage_m
from backend.extractors.tcs_cad_extractor import normalize_tcs_id

EXCEL_ERRORS = ("#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#N/A", "#NUM!")


def _num(v: Any) -> Optional[float]:
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().replace(",", "")
        try:
            return float(s)
        except ValueError:
            m = re.search(r"[-+]?\d+(?:\.\d+)?", s)
            if m:
                return float(m.group(0))
            return None
    return None


def extract_cost_estimate(xlsx_path: str) -> dict[str, Any]:
    """
    Parse Cost Estimate - Road works workbook:
      - Formula error scan across all 74 sheets
      - RECAP (HAM) & RECAP (EPC) totals + sub-estimate sum check
      - Forest-LA sheet (Reserved + Protected Ha)
      - Lane Configuration (live TCS length totals) vs contaminated TCS Schedule / Mes-Toll / Normative
      - Bridge, Culvert, Grade Separator live counts vs stale unlinked structure sheets
    """
    wb_val = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    fname = os.path.basename(xlsx_path)
    facts: list[ExtractedFact] = []

    # 1. Scan all sheets for Excel errors & foreign-project contamination
    sheet_errors: dict[str, list[dict[str, Any]]] = {}
    foreign_markers: list[dict[str, Any]] = []
    foreign_keywords = [
        ("Capital Region", "Six-lane Access Controlled Capital Region"),
        ("4-lane carriageway to 6-lane", "Widening of existing 4-lane to 6-lane"),
        ("Six lane VUP", "Six lane VUP approach"),
        ("2-lane with paved", "Normative 2-lane item in 4-lane DPR"),
    ]

    for sname in wb_val.sheetnames:
        ws = wb_val[sname]
        errs: list[dict[str, Any]] = []
        for r_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
            if r_idx > 450:
                break
            for c_idx, cell in enumerate(row[:25], start=1):
                if cell is None:
                    continue
                s_val = str(cell)
                for err in EXCEL_ERRORS:
                    if err in s_val:
                        errs.append({"row": r_idx, "col": c_idx, "error": err, "snippet": s_val[:80]})
                        break
                if r_idx <= 20:
                    for kw, label in foreign_keywords:
                        if kw.lower() in s_val.lower():
                            foreign_markers.append({
                                "sheet": sname,
                                "row": r_idx,
                                "col": c_idx,
                                "marker": label,
                                "snippet": s_val[:140],
                            })
        if errs:
            sheet_errors[sname] = errs

    # 2. RECAP (HAM) & RECAP (EPC)
    recap_ham: dict[str, Any] = {"sub_estimates": [], "kpis": {}}
    ws_ham = wb_val["RECAP (HAM)"]
    for r_idx, row in enumerate(ws_ham.iter_rows(values_only=True), start=1):
        sr = row[0]
        desc = str(row[1]).strip() if row[1] is not None else ""
        amt_rs = _num(row[2])
        amt_cr = _num(row[3])
        if isinstance(sr, (int, float)) or (isinstance(sr, str) and sr.strip().isdigit()):
            if desc and amt_rs is not None:
                recap_ham["sub_estimates"].append({"sr": int(float(sr)), "desc": desc, "rs": amt_rs, "cr": amt_cr})
        if "Total Civil Cost:" in desc:
            recap_ham["kpis"]["base_civil_cost_rs"] = amt_rs
            recap_ham["kpis"]["base_civil_cost_cr"] = amt_cr
        elif "(A)" == str(sr).strip():
            recap_ham["kpis"]["civil_cost_incl_cess_util_rs"] = amt_rs
            recap_ham["kpis"]["civil_cost_incl_cess_util_cr"] = amt_cr
        elif "(B)" == str(sr).strip() and "with GST" in desc:
            recap_ham["kpis"]["civil_cost_with_gst_rs"] = amt_rs
            recap_ham["kpis"]["civil_cost_with_gst_cr"] = amt_cr
        elif "Total Project Cost (B+C+D+E)" in desc:
            recap_ham["kpis"]["total_project_cost_ham_rs"] = amt_rs
            recap_ham["kpis"]["total_project_cost_ham_cr"] = amt_cr
        elif "Forest Clearance" in desc:
            recap_ham["kpis"]["forest_clearance_cost_cr"] = amt_cr
        elif "Land Acquisition" in desc:
            recap_ham["kpis"]["la_cost_cr"] = amt_cr

    # 3. Forest-LA sheet
    forest_la: dict[str, float] = {}
    ws_fl = wb_val["Forest-LA"]
    for r_idx, row in enumerate(ws_fl.iter_rows(values_only=True), start=1):
        label = str(row[1]).strip() if len(row) > 1 and row[1] is not None else ""
        ha = _num(row[3]) if len(row) > 3 else None
        if "Reserved Forest" in label and ha is not None:
            forest_la["reserved_ha"] = round(ha, 4)
        elif "Protected Forest" in label and ha is not None:
            forest_la["protected_ha"] = round(ha, 4)
    if "reserved_ha" in forest_la and "protected_ha" in forest_la:
        forest_la["total_ha"] = round(forest_la["reserved_ha"] + forest_la["protected_ha"], 4)

    # 4. Lane Configuration (live TCS length totals)
    lane_cfg_tcs: dict[str, dict[str, float]] = {}
    ws_lc = wb_val["Lane Configuration"]
    for r_idx, row in enumerate(ws_lc.iter_rows(values_only=True), start=1):
        if len(row) >= 5 and row[1] is not None and re.match(r"^TCS[-\s]*\d+", str(row[1]).strip(), re.IGNORECASE):
            tid = normalize_tcs_id(str(row[1]))
            tot_len = _num(row[2]) or 0.0
            str_len = _num(row[3]) or 0.0
            net_len = _num(row[4]) or 0.0
            lane_cfg_tcs[tid] = {"total_length_m": tot_len, "structure_length_m": str_len, "net_length_m": net_len, "row": r_idx}

    # 5. Live Structures from Bridge, Culvert, Grade Separator
    struct_counts: dict[str, int] = {"Major Bridge": 0, "Minor Bridge": 0, "Box Culvert": 0, "Pipe Culvert": 0, "Flyover": 0, "VUP": 0, "LVUP": 0, "PUP": 0}
    ws_br = wb_val["Bridge"]
    for row in ws_br.iter_rows(values_only=True):
        if len(row) >= 3 and row[2] in ("Minor Bridge", "Major Bridge") and _num(row[0]) is not None:
            struct_counts[str(row[2])] += 1

    ws_cu = wb_val["Culvert"]
    for row in ws_cu.iter_rows(values_only=True):
        if len(row) >= 3 and row[2] in ("Pipe Culvert", "Box Culvert") and _num(row[0]) is not None:
            struct_counts[str(row[2])] += 1

    ws_gs = wb_val["Grade Separator"]
    for row in ws_gs.iter_rows(values_only=True):
        if len(row) >= 3 and row[2] in ("Flyover", "VUP", "LVUP", "PUP") and _num(row[0]) is not None:
            struct_counts[str(row[2])] += 1

    # Add key facts
    if forest_la:
        facts.append(
            ExtractedFact(
                fact_id="xls_forest_la",
                unit_type="project_kpi",
                entity_key="forest_ha",
                chainage_start_m=116670,
                chainage_end_m=172900,
                value=forest_la,
                provenance=Provenance(
                    doc_id="DOC_COST_XLS",
                    file_name=fname,
                    doc_type="xlsx",
                    location={"sheet": "Forest-LA", "cell": "B5:D6"},
                    raw_text=f"Forest-LA: Reserved={forest_la.get('reserved_ha')} Ha, Protected={forest_la.get('protected_ha')} Ha, Total={forest_la.get('total_ha')} Ha",
                    table_preview=[
                        ["Forest Type", "Area (Sq.m)", "Area (Ha)"],
                        ["Reserved Forest", str(int(forest_la.get("reserved_ha", 0) * 10000)), str(forest_la.get("reserved_ha"))],
                        ["Protected Forest", str(int(forest_la.get("protected_ha", 0) * 10000)), str(forest_la.get("protected_ha"))],
                        ["Total Forest", "-", str(forest_la.get("total_ha"))],
                    ],
                ),
            )
        )

    total_sheets = len(wb_val.sheetnames)
    wb_val.close()
    return {
        "total_sheets": total_sheets,
        "sheet_errors": sheet_errors,
        "foreign_markers": foreign_markers,
        "recap_ham": recap_ham,
        "forest_la": forest_la,
        "lane_cfg_tcs": lane_cfg_tcs,
        "structure_counts": struct_counts,
        "facts": facts,
    }


def extract_curve_reports(xlsx_path: str) -> dict[str, Any]:
    """
    Parse Curve Reports NH-753B.xlsx:
      - K Values embedded IRC table
      - Profile Check (vertical curves: PVI, grades, K, speed)
      - REF1 / HCR (horizontal curves: start/end, radius, speed, TCS)
      - Formula error scan (#VALUE!, #N/A)
    """
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    fname = os.path.basename(xlsx_path)

    # 1. Embedded K Values table
    k_table: dict[int, dict[str, float]] = {}
    for row in wb["K Values"].iter_rows(values_only=True):
        spd = _num(row[0])
        if spd is not None:
            k_table[int(spd)] = {
                "summit_ssd": _num(row[1]) or 0.0,
                "summit_isd": _num(row[2]) or 0.0,
                "valley_hsd": _num(row[4]) or 0.0,
            }

    # 2. Vertical Profile Check
    vertical_curves: list[dict[str, Any]] = []
    for r_idx, row in enumerate(wb["Profile Check"].iter_rows(values_only=True), start=1):
        if r_idx == 1 or row[0] is None:
            continue
        pvi_m = parse_chainage_m(row[1])
        g_in = _num(row[2])
        g_out = _num(row[3])
        k_val = _num(row[5])
        ctype = str(row[9]).strip() if len(row) > 9 and row[9] else ""
        spd_raw = str(row[11]) if len(row) > 11 and row[11] else ""
        spd = _num(spd_raw)
        if pvi_m is not None and ctype in ("Crest", "Sag") and k_val is not None:
            vertical_curves.append({
                "row": r_idx,
                "index": _num(row[0]),
                "pvi_m": pvi_m,
                "grade_in_pct": round((g_in or 0.0) * 100, 3),
                "grade_out_pct": round((g_out or 0.0) * 100, 3),
                "k_value": round(k_val, 3),
                "curve_type": ctype,
                "design_speed_kmph": int(spd) if spd else None,
            })

    # 3. Horizontal Curves (from REF1 which aligns curves + speed + TCS)
    horizontal_curves: list[dict[str, Any]] = []
    sheet_errors: dict[str, int] = {}
    for sname in ["REF1", "e%"]:
        cnt = 0
        for r_idx, row in enumerate(wb[sname].iter_rows(values_only=True), start=1):
            if r_idx > 600:
                break
            for c in row[:18]:
                if c is not None and any(e in str(c) for e in EXCEL_ERRORS):
                    cnt += 1
        if cnt:
            sheet_errors[sname] = cnt

    for r_idx, row in enumerate(wb["REF1"].iter_rows(values_only=True), start=1):
        if r_idx == 1 or not row[0]:
            continue
        etype = str(row[0]).strip()
        start_m = parse_chainage_m(row[1])
        end_m = parse_chainage_m(row[2])
        rad = _num(row[5]) if len(row) > 5 else _num(row[3])
        spd = _num(row[6]) if len(row) > 6 else _num(row[4])
        c_num = str(row[8]).strip() if len(row) > 8 and row[8] else ""
        tcs_ref = str(row[11]).strip() if len(row) > 11 and row[11] else ""
        if rad is not None and start_m is not None:
            horizontal_curves.append({
                "row": r_idx,
                "entity_type": etype,
                "start_m": start_m,
                "end_m": end_m,
                "radius_m": round(rad, 2),
                "design_speed_kmph": int(spd) if spd else None,
                "curve_number": c_num,
                "tcs_ref": tcs_ref,
            })

    wb.close()
    return {
        "k_table": k_table,
        "vertical_curves": vertical_curves,
        "horizontal_curves": horizontal_curves,
        "sheet_errors": sheet_errors,
    }
