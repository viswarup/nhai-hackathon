from __future__ import annotations

import os
import re
from typing import Any, Optional
import fitz

from backend.models import ExtractedFact, Provenance, parse_chainage_m
from backend.extractors.evidence_render import render_annotated_pdf_region, find_phrase_bboxes
from backend.extractors.tcs_cad_extractor import normalize_tcs_id


def _clean_int(s: Any) -> Optional[int]:
    if s is None:
        return None
    m = re.search(r"\d+", str(s).replace(",", ""))
    return int(m.group(0)) if m else None


def _clean_float(s: Any) -> Optional[float]:
    if s is None:
        return None
    m = re.search(r"[\d,]+(?:\.\d+)?", str(s))
    if not m:
        return None
    return float(m.group(0).replace(",", ""))


def extract_tcs_schedule_pdf(pdf_path: str, evidence_dir: str) -> dict[str, Any]:
    """Parse all chainage-to-TCS interval rows from TCS Schedule PDF."""
    doc = fitz.open(pdf_path)
    fname = os.path.basename(pdf_path)
    segments: list[dict[str, Any]] = []
    facts: list[ExtractedFact] = []

    for idx, page in enumerate(doc):
        pno = idx + 1
        lines = [ln.strip() for ln in page.get_text("text").splitlines() if ln.strip()]
        # Pattern: sr_no, From (XXX+XXX), To (XXX+XXX), Length (int), TCS-XX, Description
        i = 0
        while i < len(lines) - 4:
            if re.match(r"^\d+$", lines[i]) and re.match(r"^\d+\+\d+$", lines[i + 1]) and re.match(r"^\d+\+\d+$", lines[i + 2]):
                sr = int(lines[i])
                ch_from = parse_chainage_m(lines[i + 1])
                ch_to = parse_chainage_m(lines[i + 2])
                length_m = _clean_int(lines[i + 3]) or 0
                tcs_raw = lines[i + 4]
                tcs_id = normalize_tcs_id(tcs_raw)
                desc = lines[i + 5] if i + 5 < len(lines) and not re.match(r"^\d+$", lines[i + 5]) else ""
                seg = {
                    "sr_no": sr,
                    "from_raw": lines[i + 1],
                    "to_raw": lines[i + 2],
                    "from_m": ch_from,
                    "to_m": ch_to,
                    "length_m": length_m,
                    "tcs_id": tcs_id,
                    "description": desc,
                    "page": pno,
                }
                segments.append(seg)
                facts.append(
                    ExtractedFact(
                        fact_id=f"tcs_sched_{sr}",
                        unit_type="corridor_segment",
                        entity_key=tcs_id,
                        chainage_start_m=ch_from,
                        chainage_end_m=ch_to,
                        value=seg,
                        provenance=Provenance(
                            doc_id="DOC_TCS_SCHED",
                            file_name=fname,
                            doc_type="pdf",
                            location={"page": pno, "row": sr},
                            raw_text=f"Row {sr}: {lines[i+1]} to {lines[i+2]} ({length_m}m) -> {tcs_id} ({desc})",
                            evidence_img="evidence/tcs_sched_p1.png" if pno == 1 else None,
                        ),
                    )
                )
                i += 6 if desc else 5
            else:
                i += 1

    # Render page 1 evidence
    render_annotated_pdf_region(pdf_path, 1, os.path.join(evidence_dir, "tcs_sched_p1.png"), dpi=140)
    doc.close()
    return {"segments": segments, "facts": facts, "total_pages": idx + 1 if len(segments) else 0}


def extract_schedule_b(pdf_path: str, evidence_dir: str) -> dict[str, Any]:
    """Extract contractual parameters, restricted speed zones, service roads, TCS table, and structure counts from Schedule B."""
    doc = fitz.open(pdf_path)
    fname = os.path.basename(pdf_path)
    facts: list[ExtractedFact] = []

    # 1. Widths & Speed Policy (pages 3-6)
    p3_txt = doc[2].get_text("text")
    p4_txt = doc[3].get_text("text")
    isd_mandatory = "Intermediate Sight distance" in p4_txt or "Intermediate Sight Distance" in p4_txt
    design_speed_ruling = 100 if "100 kmph" in p4_txt or "100 km/h" in p4_txt else None

    # 2. Restricted 80 kmph sharp-curve stretches on p.5
    p5 = doc[4]
    p5_txt = p5.get_text("text")
    restricted_zones: list[dict[str, Any]] = []
    for m in re.finditer(r"(\d+\+\d+)\s+(\d+\+\d+)\s+Sharp Curve[^\n]*?(\d+)\s*kmph", " ".join(p5_txt.split()), re.IGNORECASE):
        restricted_zones.append({
            "from_raw": m.group(1),
            "to_raw": m.group(2),
            "from_m": parse_chainage_m(m.group(1)),
            "to_m": parse_chainage_m(m.group(2)),
            "min_speed_kmph": int(m.group(3)),
        })

    # Render p.4 and p.5 evidence
    render_annotated_pdf_region(
        pdf_path, 4, os.path.join(evidence_dir, "sched_b_p4_speed.png"),
        highlights=[(b, (0.15, 0.39, 0.92), "Design Speed/ISD") for b in find_phrase_bboxes(doc[3], ["Intermediate Sight", "100 kmph"])],
        dpi=140,
    )
    render_annotated_pdf_region(
        pdf_path, 5, os.path.join(evidence_dir, "sched_b_p5_curves.png"),
        highlights=[(b, (0.9, 0.45, 0.05), "80 kmph") for b in find_phrase_bboxes(p5, ["80 kmph", "Sharp Curve"])],
        dpi=140,
    )

    # 3. Service road table anomaly on p.7 (width = 285 m typo)
    p7 = doc[6]
    p7_txt = p7.get_text("text")
    sr_anomalies: list[dict[str, Any]] = []
    # Find rows in 2.8.2 Service road table
    for m in re.finditer(r"(\d+)\s+(\d+\+\d+)\s+(\d+\+\d+)\s+([\d-]+)\s+([\d-]+)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(TCS-[\w()]+)", " ".join(p7_txt.split())):
        width_val = float(m.group(6))
        if width_val > 25.0:  # physically impossible service road carriageway width
            sr_anomalies.append({
                "sr_no": int(m.group(1)),
                "from_raw": m.group(2),
                "to_raw": m.group(3),
                "from_m": parse_chainage_m(m.group(2)),
                "to_m": parse_chainage_m(m.group(3)),
                "width_reported_m": width_val,
                "total_len_m": float(m.group(7)),
                "tcs_id": m.group(8),
                "page": 7,
            })
    render_annotated_pdf_region(
        pdf_path, 7, os.path.join(evidence_dir, "sched_b_p7_sr.png"),
        highlights=[(b, (0.86, 0.15, 0.15), "285m typo") for b in find_phrase_bboxes(p7, ["161+145", "285"])],
        dpi=140,
    )

    # 4. Schedule B §2.10 TCS table (pages 14-20)
    tcs_rows: list[dict[str, Any]] = []
    for pno in range(14, 21):
        lines = [ln.strip() for ln in doc[pno - 1].get_text("text").splitlines() if ln.strip()]
        # In Schedule B, "from to" can be on the same line like "120+200 120+620"
        flat = " \n ".join(lines)
        for m in re.finditer(r"(\d+)\s*\n\s*(\d+\+\d+)\s+(\d+\+\d+)\s*\n\s*(\d+)\s*\n\s*(TCS-[A-Za-z0-9()]+)", flat):
            tcs_rows.append({
                "sr_no": int(m.group(1)),
                "from_m": parse_chainage_m(m.group(2)),
                "to_m": parse_chainage_m(m.group(3)),
                "length_m": int(m.group(4)),
                "tcs_id": normalize_tcs_id(m.group(5)),
                "page": pno,
            })

    # 5. Schedule B §7.7 Summary of Culverts, Bridges and Structures (pages 44-45)
    p44_txt = doc[43].get_text("text")
    p45_txt = doc[44].get_text("text")
    struct_counts: dict[str, int] = {}
    alias_map = {
        "Flyover": "Flyover",
        "Major Bridge": "Major Bridge",
        "Minor Bridge": "Minor Bridge",
        "Canal Syphon": "Canal Syphon",
        "ROB": "ROB",
        "VUP": "VUP",
        "EUP": "EUP",
        "LVUP": "LVUP",
        "SVUP": "SVUP",
        "Box Culverts": "Box Culvert",
        "Pipe Culverts": "Pipe Culvert",
        "PUP": "PUP",
        "FOB": "FOB",
    }
    combined_77 = p44_txt.split("7.7")[-1] + "\n" + p45_txt.split("8\nTraffic")[0]
    lines_77 = [ln.strip() for ln in combined_77.splitlines() if ln.strip()]
    for idx_l, ln in enumerate(lines_77):
        if ln in alias_map and idx_l + 1 < len(lines_77):
            nxt = lines_77[idx_l + 1]
            val = 0 if nxt == "-" else (_clean_int(nxt) or 0)
            struct_counts[alias_map[ln]] = val

    # Check numbering skip in 7.7 (Sr. No. 5 -> 7)
    sr_nums_77 = [int(ln.rstrip(".")) for ln in lines_77 if re.match(r"^\d+\.?$", ln) and int(ln.rstrip(".")) <= 15]

    render_annotated_pdf_region(
        pdf_path, 44, os.path.join(evidence_dir, "sched_b_p44_str.png"),
        highlights=[(b, (0.15, 0.39, 0.92), "7.7 Summary") for b in find_phrase_bboxes(doc[43], ["Box Culverts", "92", "Major Bridge"])],
        dpi=140,
    )
    render_annotated_pdf_region(
        pdf_path, 45, os.path.join(evidence_dir, "sched_b_p45_str.png"),
        highlights=[(b, (0.86, 0.15, 0.15), "PUP 12") for b in find_phrase_bboxes(doc[44], ["PUP", "12", "Pipe Culverts"])],
        dpi=140,
    )

    for k, cnt in struct_counts.items():
        facts.append(
            ExtractedFact(
                fact_id=f"sched_b_str_{k.lower().replace(' ', '_')}",
                unit_type="point_asset",
                entity_key=k,
                chainage_start_m=116670,
                chainage_end_m=172900,
                value={"asset_type": k, "count": cnt, "source": "Schedule B §7.7"},
                provenance=Provenance(
                    doc_id="DOC_SCHED_B",
                    file_name=fname,
                    doc_type="pdf",
                    location={"page": 45 if k in ("Pipe Culvert", "PUP", "FOB") else 44, "section": "7.7"},
                    raw_text=f"Schedule B §7.7: {k} = {cnt}",
                    evidence_img="evidence/sched_b_p45_str.png" if k in ("Pipe Culvert", "PUP", "FOB") else "evidence/sched_b_p44_str.png",
                ),
            )
        )

    total_pages = len(doc)
    doc.close()
    return {
        "total_pages": total_pages,
        "design_speed_ruling": design_speed_ruling,
        "isd_mandatory": isd_mandatory,
        "restricted_speed_zones": restricted_zones,
        "service_road_anomalies": sr_anomalies,
        "tcs_rows": tcs_rows,
        "structure_counts": struct_counts,
        "sr_nums_77": sr_nums_77,
        "facts": facts,
    }


def extract_schedule_d(pdf_path: str, evidence_dir: str) -> dict[str, Any]:
    """Check Schedule D for conflicting 2-lane vs 4-lane manual citations."""
    doc = fitz.open(pdf_path)
    fname = os.path.basename(pdf_path)
    p1_txt = doc[0].get_text("text")
    p2_txt = doc[1].get_text("text")

    has_two_lane_manual_p1 = "Two Laning" in p1_txt or "IRC: SP: 73" in p1_txt or "IRC:SP:73" in p1_txt
    has_four_lane_manual_p2 = "IRC:SP:84-2019" in p2_txt or "Four Laning" in p2_txt

    render_annotated_pdf_region(
        pdf_path, 1, os.path.join(evidence_dir, "sched_d_p1_2lane.png"),
        highlights=[(b, (0.86, 0.15, 0.15), "2-Lane Conflict") for b in find_phrase_bboxes(doc[0], ["Two Laning", "IRC: SP: 73"])],
        dpi=140,
    )
    render_annotated_pdf_region(
        pdf_path, 2, os.path.join(evidence_dir, "sched_d_p2_4lane.png"),
        highlights=[(b, (0.05, 0.65, 0.4), "4-Lane Manual") for b in find_phrase_bboxes(doc[1], ["IRC:SP:84-2019", "Four Laning"])],
        dpi=140,
    )
    total_pages = len(doc)
    doc.close()
    return {
        "total_pages": total_pages,
        "has_two_lane_manual_p1": has_two_lane_manual_p1,
        "has_four_lane_manual_p2": has_four_lane_manual_p2,
        "p1_snippet": " ".join(p1_txt.split())[:600],
        "p2_snippet": " ".join(p2_txt.split())[:600],
    }


def extract_draft_dpr(pdf_path: str, evidence_dir: str) -> dict[str, Any]:
    """Extract key KPIs (existing/design length, forest Ha, LA Ha, cost summary, structures) from Draft DPR."""
    doc = fitz.open(pdf_path)
    fname = os.path.basename(pdf_path)
    facts: list[ExtractedFact] = []

    p11_txt = doc[10].get_text("text")
    p12_txt = doc[11].get_text("text")
    p40_txt = doc[39].get_text("text")
    p43_txt = doc[42].get_text("text")
    p46_txt = doc[45].get_text("text")
    p47_txt = doc[46].get_text("text")
    p51_txt = doc[50].get_text("text")
    p52_txt = doc[51].get_text("text")

    # Protected Forest on p.43
    prot_ha = None
    m_pf = re.search(r"approx\.\s*([\d.]+)\s*Ha\s*of\s*protected\s*forest", p43_txt, re.IGNORECASE)
    if m_pf:
        prot_ha = float(m_pf.group(1))

    # Reserved forest / total forest in Ch 7.8 (search pages 40-44)
    res_ha = None
    for pno in range(39, 44):
        t = " ".join(doc[pno].get_text("text").split())
        m_rf = re.search(r"([\d.]+)\s*Ha\s*of\s*reserved\s*forest", t, re.IGNORECASE)
        if m_rf:
            res_ha = float(m_rf.group(1))

    # Land Acquisition in Ch 8.2 (p.46-47)
    la_text = " ".join((p46_txt + " " + p47_txt).split())

    # Cost on p.51-52
    civil_incl_cess_util = None
    m_a = re.search(r"Total Civil Cost incl\. labour cess & utility shifting:\s*Rs\.\s*([\d,]+)", " ".join(p52_txt.split()))
    if m_a:
        civil_incl_cess_util = int(m_a.group(1).replace(",", ""))

    total_proj_cost = None
    m_tot = re.search(r"Total Project Cost[^:]*:\s*Rs\.\s*([\d,]+)", " ".join(p52_txt.split()))
    if m_tot:
        total_proj_cost = int(m_tot.group(1).replace(",", ""))

    # Render evidence for p.43 & p.52
    render_annotated_pdf_region(
        pdf_path, 43, os.path.join(evidence_dir, "dpr_p43_forest.png"),
        highlights=[(b, (0.9, 0.45, 0.05), "Protected Forest") for b in find_phrase_bboxes(doc[42], ["35.3848", "protected forest"])],
        dpi=140,
    )
    render_annotated_pdf_region(
        pdf_path, 52, os.path.join(evidence_dir, "dpr_p52_cost.png"),
        highlights=[(b, (0.15, 0.39, 0.92), "Total Cost") for b in find_phrase_bboxes(doc[51], ["8,40,42,67,873", "Total Project Cost"])],
        dpi=140,
    )

    kpis = {
        "existing_length_km": 56.355 if "56.355" in p11_txt else None,
        "forest_protected_ha": prot_ha,
        "forest_reserved_ha": res_ha,
        "civil_cost_incl_cess_util_rs": civil_incl_cess_util,
        "total_project_cost_rs": total_proj_cost,
        "la_snippet": la_text[:500],
    }

    if civil_incl_cess_util:
        facts.append(
            ExtractedFact(
                fact_id="dpr_civil_cost_a",
                unit_type="project_kpi",
                entity_key="civil_cost_incl_cess_util_cr",
                chainage_start_m=116670,
                chainage_end_m=172900,
                value={"value_cr": round(civil_incl_cess_util / 1e7, 4), "value_rs": civil_incl_cess_util},
                provenance=Provenance(
                    doc_id="DOC_MAIN_DPR",
                    file_name=fname,
                    doc_type="pdf",
                    location={"page": 52, "section": "10. Project Cost Estimates"},
                    raw_text=f"(A) Total Civil Cost incl. labour cess & utility shifting: Rs. {civil_incl_cess_util:,} ({civil_incl_cess_util/1e7:.2f} Cr)",
                    evidence_img="evidence/dpr_p52_cost.png",
                ),
            )
        )

    total_pages = len(doc)
    doc.close()
    return {"total_pages": total_pages, "kpis": kpis, "facts": facts}
