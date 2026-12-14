from __future__ import annotations

from typing import Any
from backend.models import Observation, Provenance


def run_structure_checks(
    sched_b: dict[str, Any],
    ppt_data: dict[str, Any],
    cost_xls: dict[str, Any],
) -> tuple[list[Observation], dict[str, Any]]:
    obs: list[Observation] = []

    sb_counts = sched_b.get("structure_counts", {})
    ppt_counts = ppt_data.get("structure_counts", {})
    xls_counts = cost_xls.get("structure_counts", {})

    structure_types = [
        "Major Bridge",
        "Minor Bridge",
        "Flyover",
        "VUP",
        "LVUP",
        "PUP",
        "FOB",
        "Box Culvert",
        "Pipe Culvert",
    ]

    matrix_rows = []
    conflicts = []
    for st in structure_types:
        v_sb = sb_counts.get(st)
        v_ppt = ppt_counts.get(st)
        # In PPT, Major Bridges (3) + Viaduct (2) = 5 Major Bridges in Schedule B & Bridge sheet
        ppt_note = ""
        if st == "Major Bridge" and ppt_counts.get("Viaduct"):
            ppt_note = f" (+{ppt_counts['Viaduct']} Viaduct)"
        v_xls = xls_counts.get(st) if st in xls_counts else None

        vals = [v for v in (v_sb, v_ppt, v_xls) if v is not None]
        is_match = len(set(vals)) <= 1
        if st == "Major Bridge" and v_sb == 5 and v_xls == 5 and v_ppt == 3 and ppt_counts.get("Viaduct") == 2:
            is_match = False  # classification mismatch worth flagging clearly

        row = {
            "structure_type": st,
            "schedule_b": v_sb,
            "patsc_ppt": f"{v_ppt}{ppt_note}" if v_ppt is not None else None,
            "patsc_ppt_num": v_ppt,
            "cost_estimate": v_xls,
            "status": "Match" if is_match else "Mismatch",
        }
        matrix_rows.append(row)
        if not is_match:
            conflicts.append(row)

    # STR-01: Specific count conflicts across Schedule B, PATSC PPT, Cost Estimate
    for c in conflicts:
        st = c["structure_type"]
        sev = "Critical" if st in ("Box Culvert", "PUP") else "Major"
        obs.append(
            Observation(
                obs_id=f"STR-{st.upper().replace(' ', '_')}",
                suite="Structures",
                dag_node="N4",
                severity=sev,
                discipline="Structures Reconciliation",
                title=f"{st} Count Discrepancy: Schedule B ({c['schedule_b']}) vs PATSC PPT ({c['patsc_ppt']}) vs Cost Estimate ({c['cost_estimate']})",
                description=(
                    f"Cross-document reconciliation for '{st}' shows inconsistent counts: "
                    f"Schedule B §7.7 specifies {c['schedule_b']}, PATSC PPT (Slides 15–16) reports {c['patsc_ppt']}, "
                    f"and Cost Estimate live BOQ tabs bill {c['cost_estimate']}."
                ),
                rule_ref="Schedule B §7.7 vs PATSC Appraisal Deck vs BOQ Structure Sheets",
                suggested_action=f"Reconcile the exact inventory and chainage list of {st} across Schedule B §7.7, PATSC PPT, and Cost Estimate BOQ.",
                chainage_start_m=116670,
                chainage_end_m=172900,
                source_a=Provenance(
                    doc_id="DOC_SCHED_B",
                    file_name="Schedule B (NH-753B).pdf",
                    doc_type="pdf",
                    location={"page": 45 if st in ("Pipe Culvert", "PUP", "FOB") else 44, "section": "7.7"},
                    raw_text=f"Schedule B §7.7: {st} = {c['schedule_b']}",
                    evidence_img="evidence/sched_b_p45_str.png" if st in ("Pipe Culvert", "PUP", "FOB") else "evidence/sched_b_p44_str.png",
                ),
                source_b=Provenance(
                    doc_id="DOC_PATSC_PPT",
                    file_name="PATSC PPT (NH-753B) Netrang-Sagbara (R02).pptx",
                    doc_type="pptx",
                    location={"slide": "15-16"},
                    raw_text=f"PATSC PPT: {st} = {c['patsc_ppt']} | Cost Estimate live sheet: {c['cost_estimate']}",
                    table_preview=[
                        ["Source Document", f"{st} Count"],
                        ["Schedule B §7.7", str(c["schedule_b"])],
                        ["PATSC PPT (Slides 15–16)", str(c["patsc_ppt"])],
                        ["Cost Estimate.xlsx (Live BOQ)", str(c["cost_estimate"])],
                    ],
                ),
                impact_nodes=["N4", "N5", "N6"],
            )
        )

    # STR-02: Schedule B §7.7 numbering skip (5 -> 7)
    sr_nums = sched_b.get("sr_nums_77", [])
    if 5 in sr_nums and 7 in sr_nums and 6 not in sr_nums:
        obs.append(
            Observation(
                obs_id="STR-SEQ-77",
                suite="Structures",
                dag_node="N4",
                severity="Minor",
                discipline="Contract Schedule",
                title="Missing Serial Number (Sr. No. 6) in Schedule B §7.7 Structure Summary Table",
                description="Schedule B §7.7 jumps directly from Sr. No. 5 (ROB) to Sr. No. 7 (VUP), indicating a deleted or omitted row (e.g., Viaduct/Flyover entry).",
                rule_ref="Schedule B §7.7 Table Completeness Check",
                suggested_action="Verify whether a structure category (e.g., Viaduct) was omitted at Sr. No. 6 and renumber cleanly.",
                source_a=Provenance(
                    doc_id="DOC_SCHED_B",
                    file_name="Schedule B (NH-753B).pdf",
                    doc_type="pdf",
                    location={"page": 44, "section": "7.7"},
                    raw_text=f"Observed Sr. Nos in §7.7: {sr_nums}",
                    evidence_img="evidence/sched_b_p44_str.png",
                ),
                impact_nodes=["N4"],
            )
        )

    return obs, {"rows": matrix_rows}
