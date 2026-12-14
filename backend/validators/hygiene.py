from __future__ import annotations

from typing import Any
from backend.models import Observation, Provenance


def run_hygiene_checks(
    ppt_data: dict[str, Any],
    sched_d: dict[str, Any],
    cost_xls: dict[str, Any],
    curve_xls: dict[str, Any],
) -> list[Observation]:
    obs: list[Observation] = []

    # HYG-01: PATSC PPT Slide 1 foreign highway contamination
    s1 = ppt_data.get("slide1_text", "")
    if "Bijni" in s1 or "NH-20" in s1 or "Twin Tube Tunnel" in s1:
        obs.append(
            Observation(
                obs_id="HYG-01",
                suite="Hygiene",
                dag_node="N6",
                severity="Critical",
                discipline="Document Hygiene",
                title="Leftover Title from Unrelated Project (NH-20 Bijni–Mandi Tunnel) on PATSC PPT Slide 1",
                description=(
                    "Slide 1 of the PATSC Appraisal Deck contains leftover project text referencing "
                    "'4-L+PS of Bijni to Mandi section ... NH-20 (New NH-154) ... Twin Tube Tunnel (3.500 Km)' "
                    "alongside the NH-753B Gujarat project title."
                ),
                rule_ref="DPR Completeness & Document Identity Hygiene",
                suggested_action="Remove all template text from NH-20 (Bijni–Mandi) on Slide 1 and verify all slide headers/footers belong exclusively to NH-753B.",
                source_a=Provenance(
                    doc_id="DOC_PATSC_PPT",
                    file_name="PATSC PPT (NH-753B) Netrang-Sagbara (R02).pptx",
                    doc_type="pptx",
                    location={"slide": 1, "element": "Title / Subtitle"},
                    raw_text=s1[:380],
                ),
                source_b=Provenance(
                    doc_id="DOC_SCHED_B",
                    file_name="Schedule B (NH-753B).pdf",
                    doc_type="pdf",
                    location={"page": 1, "element": "Project Title"},
                    raw_text="Upgradation of Existing 2-Lane to 4-Lane of GJ/MH Border-Sagbara-Dediapada-Netrang Section (Design Ch. 116+670 to Design Ch. 172+900) of NH-753B",
                ),
                impact_nodes=["N6"],
            )
        )

    # HYG-02: Schedule D Page 1 cites 2-lane IRC:SP:73-2018 vs Page 2 4-lane IRC:SP:84-2019
    if sched_d.get("has_two_lane_manual_p1") and sched_d.get("has_four_lane_manual_p2"):
        obs.append(
            Observation(
                obs_id="HYG-02",
                suite="Hygiene",
                dag_node="N1",
                severity="Critical",
                discipline="Technical Standards",
                title="Schedule D Cites Conflicting Two-Lane Standard (IRC:SP:73-2018) on Page 1 vs Four-Lane (IRC:SP:84-2019) on Page 2",
                description=(
                    "Clause 2(a) on Page 1 of Schedule D states the project shall conform to 'Two Laning with Paved Shoulder "
                    "(IRC:SP:73-2018)', directly contradicting the project scope (4-Laning) and Annexure-I on Page 2 which mandates IRC:SP:84-2019."
                ),
                rule_ref="Schedule D Clause 2(a) vs Annexure-I Clause 1 (IRC:SP:84-2019)",
                suggested_action="Amend Schedule D Clause 2(a) on Page 1 to reference IRC:SP:84-2019 (Four Laning with Paved Shoulders) prior to bid/contract finalization.",
                source_a=Provenance(
                    doc_id="DOC_SCHED_D",
                    file_name="Schedule D (NH-753B).pdf",
                    doc_type="pdf",
                    location={"page": 1, "clause": "2(a)"},
                    raw_text=sched_d.get("p1_snippet", ""),
                    evidence_img="evidence/sched_d_p1_2lane.png",
                ),
                source_b=Provenance(
                    doc_id="DOC_SCHED_D",
                    file_name="Schedule D (NH-753B).pdf",
                    doc_type="pdf",
                    location={"page": 2, "clause": "Annexure-I Clause 1"},
                    raw_text=sched_d.get("p2_snippet", ""),
                    evidence_img="evidence/sched_d_p2_4lane.png",
                ),
                impact_nodes=["N1", "N2", "N3", "N4", "N6"],
            )
        )

    # HYG-03: Foreign project templates inside Cost Estimate.xlsx
    f_markers = cost_xls.get("foreign_markers", [])
    if f_markers:
        preview_rows = [["Sheet", "Row", "Detected Contamination", "Snippet"]]
        for fm in f_markers[:8]:
            preview_rows.append([fm["sheet"], str(fm["row"]), fm["marker"], fm["snippet"][:70]])
        obs.append(
            Observation(
                obs_id="HYG-03",
                suite="Hygiene",
                dag_node="N5",
                severity="Major",
                discipline="BOQ & Cost Estimate",
                title=f"Template Contamination from Other Projects Detected in {len({m['sheet'] for m in f_markers})} Excel Tabs",
                description=(
                    "Multiple sheets in 'Cost Estimate - Road works (R4)' contain leftover titles/items from unrelated highway projects: "
                    "'Six-lane Access Controlled Capital Region' (Mes-Toll), 'Widening of existing 4-lane to 6-lane / Six lane VUP' (TCS Schedule), "
                    "and '2-lane with paved shoulder' items in Normative."
                ),
                rule_ref="DPR BOQ Audit & Template Hygiene Check",
                suggested_action="Purge all unused/template tabs and replace stale project headers with verified NH-753B (4-Lane) descriptions.",
                source_a=Provenance(
                    doc_id="DOC_COST_XLS",
                    file_name="Cost Estimate - Road works (R4) (15.09.2026).xlsx",
                    doc_type="xlsx",
                    location={"sheet": ", ".join(sorted({m["sheet"] for m in f_markers}))},
                    raw_text="; ".join(f"{m['sheet']}!R{m['row']}: {m['marker']}" for m in f_markers[:4]),
                    table_preview=preview_rows,
                ),
                impact_nodes=["N5", "N6"],
            )
        )

    # HYG-04: Broken Excel Formulas (#REF!, #VALUE!, #N/A)
    cost_errs = cost_xls.get("sheet_errors", {})
    curve_errs = curve_xls.get("sheet_errors", {})
    if cost_errs or curve_errs:
        total_err_cells = sum(len(v) for v in cost_errs.values()) + sum(curve_errs.values())
        preview_rows = [["Workbook", "Sheet", "Error Count", "Sample Cell / Token"]]
        for sname, lst in list(cost_errs.items())[:10]:
            preview_rows.append(["Cost Estimate.xlsx", sname, str(len(lst)), f"R{lst[0]['row']}C{lst[0]['col']}: {lst[0]['error']}"])
        for sname, cnt in curve_errs.items():
            preview_rows.append(["Curve Reports.xlsx", sname, str(cnt), "#VALUE! / #N/A"])

        obs.append(
            Observation(
                obs_id="HYG-04",
                suite="Hygiene",
                dag_node="N5",
                severity="Critical",
                discipline="Arithmetic & Formulas",
                title=f"Broken Spreadsheet Formulas Detected ({total_err_cells} Error Cells Across {len(cost_errs) + len(curve_errs)} Sheets)",
                description=(
                    f"Formula evaluation errors (#REF!, #VALUE!, #N/A) were found in {len(cost_errs)} sheets of Cost Estimate "
                    f"(including Normative, Fill Volume Quantity, Net Cut Fill Volume., Abs-Toll, Summary Str.) and {len(curve_errs)} sheets of Curve Reports (e%, REF1)."
                ),
                rule_ref="MoRTH / NHAI Cost Estimate Arithmetic & Traceability Check",
                suggested_action="Restore broken formula references (#REF! / #VALUE!) in Normative, Cut-Fill, Toll, and Superelevation sheets before PATSC appraisal.",
                source_a=Provenance(
                    doc_id="DOC_COST_XLS",
                    file_name="Cost Estimate - Road works (R4) (15.09.2026).xlsx",
                    doc_type="xlsx",
                    location={"sheets_with_errors": list(cost_errs.keys())[:10]},
                    raw_text=", ".join(f"{k} ({len(v)} errs)" for k, v in list(cost_errs.items())[:8]),
                    table_preview=preview_rows,
                ),
                source_b=Provenance(
                    doc_id="DOC_CURVE_XLS",
                    file_name="Curve Reports NH-753B.xlsx",
                    doc_type="xlsx",
                    location={"sheets_with_errors": list(curve_errs.keys())},
                    raw_text=", ".join(f"{k} ({v} errs)" for k, v in curve_errs.items()),
                ),
                impact_nodes=["N2", "N5", "N6"],
            )
        )

    return obs
