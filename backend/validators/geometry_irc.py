from __future__ import annotations

from typing import Any
from backend.models import Observation, Provenance, fmt_chainage


def _in_restricted_zone(ch_m: int, zones: list[dict[str, Any]]) -> bool:
    for z in zones:
        if z.get("from_m") is not None and z.get("to_m") is not None:
            if z["from_m"] - 100 <= ch_m <= z["to_m"] + 100:
                return True
    return False


def run_geometry_irc_checks(
    curve_xls: dict[str, Any],
    sched_b: dict[str, Any],
    rules: dict[str, Any],
) -> tuple[list[Observation], list[dict[str, Any]]]:
    obs: list[Observation] = []
    irc = rules["rules"]
    r_des = irc["horizontal_curve_radius"]["plain_rolling_desirable_min_m"]
    r_abs = irc["horizontal_curve_radius"]["plain_rolling_absolute_min_m"]
    g_ruling = irc["gradient"]["plain_rolling_ruling_pct"]
    g_limit = irc["gradient"]["plain_rolling_limiting_pct"]
    k_by_spd = curve_xls.get("k_table") or {int(k): v for k, v in irc["vertical_k_values"]["by_speed_kmph"].items()}
    restricted_zones = sched_b.get("restricted_speed_zones", [])

    geometry_flags: list[dict[str, Any]] = []

    # 1. Horizontal Curve Checks (IRC:SP:84-2019 Clause 2.9.4)
    horiz_below_des = []
    horiz_below_abs = []
    for hc in curve_xls.get("horizontal_curves", []):
        r = hc["radius_m"]
        spd = hc["design_speed_kmph"] or 100
        if r < r_abs:
            horiz_below_abs.append(hc)
            geometry_flags.append({"type": "H_ABS", "chainage_m": hc["start_m"], "detail": f"R={r}m < {r_abs}m"})
        elif r < r_des:
            horiz_below_des.append(hc)
            geometry_flags.append({"type": "H_DES", "chainage_m": hc["start_m"], "detail": f"R={r}m < {r_des}m"})

    if horiz_below_abs:
        preview = [["Curve #", "Chainage", "Radius (m)", "Abs Min (m)", "Speed (km/h)", "Excel Row"]]
        for h in horiz_below_abs[:10]:
            preview.append([h["curve_number"], fmt_chainage(h["start_m"]), str(h["radius_m"]), str(r_abs), str(h["design_speed_kmph"]), str(h["row"])])
        obs.append(
            Observation(
                obs_id="IRC-01",
                suite="Geometry_IRC",
                dag_node="N2",
                severity="Critical",
                discipline="Geometric Design (IRC)",
                title=f"{len(horiz_below_abs)} Horizontal Curves Below IRC:SP:84-2019 Absolute Minimum Radius ({r_abs} m)",
                description=(
                    f"IRC:SP:84-2019 Clause 2.9.4 (Table 2.6) mandates Desirable Min Radius = {r_des} m and Absolute Min Radius = {r_abs} m "
                    f"for Plain/Rolling terrain. {len(horiz_below_abs)} curves fall below {r_abs} m (lowest: {min(h['radius_m'] for h in horiz_below_abs)} m)."
                ),
                rule_ref=irc["horizontal_curve_radius"]["clause"],
                suggested_action="Realign curves below 250 m or document explicit site-constraint exemption & speed-restriction signage in Schedule B §2.3.",
                chainage_start_m=horiz_below_abs[0]["start_m"],
                chainage_end_m=horiz_below_abs[-1]["start_m"],
                source_a=Provenance(
                    doc_id="DOC_CURVE_XLS",
                    file_name="Curve Reports NH-753B.xlsx",
                    doc_type="xlsx",
                    location={"sheet": "REF1", "count": len(horiz_below_abs)},
                    raw_text="; ".join(f"{h['curve_number']}@{fmt_chainage(h['start_m'])} R={h['radius_m']}m" for h in horiz_below_abs[:6]),
                    table_preview=preview,
                ),
                source_b=Provenance(
                    doc_id="DOC_SCHED_B",
                    file_name="Schedule B (NH-753B).pdf",
                    doc_type="pdf",
                    location={"page": 5, "section": "2.3.1"},
                    raw_text="Schedule B §2.3.1 permits 80 kmph restricted design speed only in designated sharp-curve stretches.",
                    evidence_img="evidence/sched_b_p5_curves.png",
                ),
                impact_nodes=["N2", "N3", "N4"],
            )
        )

    if horiz_below_des:
        preview = [["Curve #", "Chainage", "Radius (m)", "Desirable Min (m)", "Speed (km/h)", "In Sched B §2.3?"]]
        for h in horiz_below_des[:12]:
            in_sb = "Yes" if _in_restricted_zone(h["start_m"], restricted_zones) else "No"
            preview.append([h["curve_number"], fmt_chainage(h["start_m"]), str(h["radius_m"]), str(r_des), str(h["design_speed_kmph"]), in_sb])
        obs.append(
            Observation(
                obs_id="IRC-02",
                suite="Geometry_IRC",
                dag_node="N2",
                severity="Major",
                discipline="Geometric Design (IRC)",
                title=f"{len(horiz_below_des)} Horizontal Curves Between Absolute ({r_abs} m) and Desirable ({r_des} m) Minimum Radius",
                description=(
                    f"{len(horiz_below_des)} horizontal curves have radii between {r_abs} m and {r_des} m. "
                    f"Per IRC:SP:84-2019 Table 2.6, radii below {r_des} m require restrictive justification in Schedule B and max 7% superelevation."
                ),
                rule_ref=irc["horizontal_curve_radius"]["clause"],
                suggested_action="Verify each curve < 400 m is listed in Schedule B §2.3.1 speed-restriction table with appropriate transition length & signage.",
                chainage_start_m=horiz_below_des[0]["start_m"],
                chainage_end_m=horiz_below_des[-1]["start_m"],
                source_a=Provenance(
                    doc_id="DOC_CURVE_XLS",
                    file_name="Curve Reports NH-753B.xlsx",
                    doc_type="xlsx",
                    location={"sheet": "REF1", "count": len(horiz_below_des)},
                    raw_text="; ".join(f"{h['curve_number']}@{fmt_chainage(h['start_m'])} R={h['radius_m']}m" for h in horiz_below_des[:6]),
                    table_preview=preview,
                ),
                impact_nodes=["N2", "N3"],
            )
        )

    # 2. Vertical Curve K-Value Checks (Schedule B §2.1 mandates Intermediate Sight Distance!)
    k_isd_fails = []
    k_ssd_fails = []
    for vc in curve_xls.get("vertical_curves", []):
        spd = vc["design_speed_kmph"] or 100
        kt = k_by_spd.get(spd) or k_by_spd.get(100)
        if not kt:
            continue
        if vc["curve_type"] == "Crest":
            req_isd = kt["summit_isd"]
            req_ssd = kt["summit_ssd"]
            if vc["k_value"] < req_ssd - 0.05:
                k_ssd_fails.append({**vc, "req": req_ssd, "criterion": "Summit SSD"})
                geometry_flags.append({"type": "V_SSD", "chainage_m": vc["pvi_m"], "detail": f"K={vc['k_value']} < {req_ssd}"})
            elif vc["k_value"] < req_isd - 0.05:
                k_isd_fails.append({**vc, "req": req_isd, "criterion": "Summit ISD (Sched B §2.1)"})
                geometry_flags.append({"type": "V_ISD", "chainage_m": vc["pvi_m"], "detail": f"K={vc['k_value']} < {req_isd}"})
        elif vc["curve_type"] == "Sag":
            req_hsd = kt["valley_hsd"]
            if vc["k_value"] < req_hsd - 0.05:
                k_ssd_fails.append({**vc, "req": req_hsd, "criterion": "Valley HSD"})
                geometry_flags.append({"type": "V_HSD", "chainage_m": vc["pvi_m"], "detail": f"K={vc['k_value']} < {req_hsd}"})

    if k_ssd_fails:
        preview = [["PVI Ch.", "Type", "Speed", "Observed K", "Required K", "Criterion"]]
        for v in k_ssd_fails[:10]:
            preview.append([fmt_chainage(v["pvi_m"]), v["curve_type"], str(v["design_speed_kmph"]), str(v["k_value"]), str(v["req"]), v["criterion"]])
        obs.append(
            Observation(
                obs_id="IRC-03",
                suite="Geometry_IRC",
                dag_node="N2",
                severity="Critical",
                discipline="Geometric Design (IRC)",
                title=f"{len(k_ssd_fails)} Vertical Curves Fail Minimum Stopping/Headlight Sight Distance (K-Value)",
                description=(
                    f"{len(k_ssd_fails)} vertical curves in 'Profile Check' fall below even the absolute minimum SSD/HSD K-value "
                    f"in 'Curve Reports!K Values' for their stated design speed."
                ),
                rule_ref=irc["vertical_k_values"]["clause"],
                suggested_action="Increase vertical curve lengths at the flagged PVIs so K meets or exceeds minimum SSD/HSD (and Schedule B §2.1 ISD).",
                chainage_start_m=k_ssd_fails[0]["pvi_m"],
                chainage_end_m=k_ssd_fails[-1]["pvi_m"],
                source_a=Provenance(
                    doc_id="DOC_CURVE_XLS",
                    file_name="Curve Reports NH-753B.xlsx",
                    doc_type="xlsx",
                    location={"sheet": "Profile Check", "count": len(k_ssd_fails)},
                    raw_text="; ".join(f"{fmt_chainage(v['pvi_m'])} K={v['k_value']} < {v['req']}" for v in k_ssd_fails[:6]),
                    table_preview=preview,
                ),
                source_b=Provenance(
                    doc_id="DOC_SCHED_B",
                    file_name="Schedule B (NH-753B).pdf",
                    doc_type="pdf",
                    location={"page": 4, "clause": "2.1"},
                    raw_text="Schedule B §2.1: Intermediate Sight distance (Desirable minimum sight distance) shall be followed for design of all vertical curves.",
                    evidence_img="evidence/sched_b_p4_speed.png",
                ),
                impact_nodes=["N2", "N4"],
            )
        )

    if k_isd_fails:
        preview = [["PVI Ch.", "Speed (km/h)", "Observed K", "Required ISD K", "Deficit", "Excel Row"]]
        for v in k_isd_fails[:10]:
            preview.append([fmt_chainage(v["pvi_m"]), str(v["design_speed_kmph"]), str(v["k_value"]), str(v["req"]), f"{v['req']-v['k_value']:.1f}", str(v["row"])])
        obs.append(
            Observation(
                obs_id="IRC-04",
                suite="Geometry_IRC",
                dag_node="N2",
                severity="Major",
                discipline="Geometric Design (IRC)",
                title=f"{len(k_isd_fails)} Summit Curves Satisfy SSD but Fail Schedule B §2.1 Mandatory Intermediate Sight Distance (ISD)",
                description=(
                    f"Schedule B Clause 2.1 explicitly mandates Intermediate Sight Distance (K=135 at 100 km/h, K=70.4 at 80 km/h) "
                    f"for all vertical curves. {len(k_isd_fails)} Crest curves fall below the ISD K-value."
                ),
                rule_ref="Schedule B Clause 2.1 & IRC:SP:84-2019",
                suggested_action="Lengthen summit curves to meet ISD K-values (135 / 70.4) or obtain specific authority approval for SSD-only stretches.",
                chainage_start_m=k_isd_fails[0]["pvi_m"],
                chainage_end_m=k_isd_fails[-1]["pvi_m"],
                source_a=Provenance(
                    doc_id="DOC_CURVE_XLS",
                    file_name="Curve Reports NH-753B.xlsx",
                    doc_type="xlsx",
                    location={"sheet": "Profile Check", "count": len(k_isd_fails)},
                    raw_text="; ".join(f"{fmt_chainage(v['pvi_m'])} K={v['k_value']} < ISD {v['req']}" for v in k_isd_fails[:5]),
                    table_preview=preview,
                ),
                source_b=Provenance(
                    doc_id="DOC_SCHED_B",
                    file_name="Schedule B (NH-753B).pdf",
                    doc_type="pdf",
                    location={"page": 4, "clause": "2.1"},
                    raw_text="Schedule B §2.1: Intermediate Sight distance (Desirable minimum sight distance) shall be followed for design of all vertical curves.",
                    evidence_img="evidence/sched_b_p4_speed.png",
                ),
                impact_nodes=["N2", "N4"],
            )
        )

    # 3. Gradient Check (IRC:SP:84-2019 Clause 2.12: Ruling 2.5%, Limiting 3.3%)
    grad_exceed = []
    for vc in curve_xls.get("vertical_curves", []):
        max_g = max(abs(vc["grade_in_pct"]), abs(vc["grade_out_pct"]))
        if max_g > g_limit:
            grad_exceed.append({**vc, "max_g": max_g, "limit": g_limit, "cat": "Exceeds Limiting (3.3%)"})
        elif max_g > g_ruling:
            grad_exceed.append({**vc, "max_g": max_g, "limit": g_ruling, "cat": "Exceeds Ruling (2.5%)"})

    if grad_exceed:
        limiting_cnt = sum(1 for g in grad_exceed if g["max_g"] > g_limit)
        preview = [["PVI Ch.", "Grade In (%)", "Grade Out (%)", "Max |Grade| (%)", "Threshold"]]
        for g in grad_exceed[:10]:
            preview.append([fmt_chainage(g["pvi_m"]), str(g["grade_in_pct"]), str(g["grade_out_pct"]), str(g["max_g"]), g["cat"]])
        obs.append(
            Observation(
                obs_id="IRC-05",
                suite="Geometry_IRC",
                dag_node="N2",
                severity="Major" if limiting_cnt > 0 else "Minor",
                discipline="Geometric Design (IRC)",
                title=f"Vertical Gradients Exceed IRC Plain/Rolling Ruling Limit (2.5%) at {len(grad_exceed)} PVIs ({limiting_cnt} > Limiting 3.3%)",
                description=(
                    f"IRC:SP:84-2019 Clause 2.12 specifies 2.5% ruling gradient and 3.3% limiting gradient for Plain & Rolling terrain. "
                    f"{len(grad_exceed)} PVI stations exceed 2.5% (max observed: {max(g['max_g'] for g in grad_exceed):.3f}%)."
                ),
                rule_ref=irc["gradient"]["clause"],
                suggested_action="Review vertical profile grades > 3.3% for hilly-terrain justification or adjust FRL to stay within 2.5%–3.3%.",
                chainage_start_m=grad_exceed[0]["pvi_m"],
                chainage_end_m=grad_exceed[-1]["pvi_m"],
                source_a=Provenance(
                    doc_id="DOC_CURVE_XLS",
                    file_name="Curve Reports NH-753B.xlsx",
                    doc_type="xlsx",
                    location={"sheet": "Profile Check"},
                    raw_text="; ".join(f"{fmt_chainage(g['pvi_m'])} ({g['max_g']}%)" for g in grad_exceed[:6]),
                    table_preview=preview,
                ),
                impact_nodes=["N2", "N3", "N5"],
            )
        )

    return obs, geometry_flags
