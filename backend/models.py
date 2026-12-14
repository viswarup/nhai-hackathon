from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Any, Optional


def parse_chainage_m(val: Any) -> Optional[int]:
    """Normalize highway chainage representations (e.g. '116+670', '116/670', '116.670 km', 116670) to integer meters."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        v = float(val)
        if v < 1000:  # likely km decimal like 116.670
            return int(round(v * 1000))
        return int(round(v))
    s = str(val).strip()
    if not s:
        return None
    s_clean = s.lower().replace("km", "").replace("ch.", "").replace("ch", "").replace("m", "").strip()
    m = re.match(r"^(\d+)\s*[+/]\s*(\d+(?:\.\d+)?)$", s_clean)
    if m:
        km = int(m.group(1))
        meters = float(m.group(2))
        return int(round(km * 1000 + meters))
    m2 = re.match(r"^(\d+(?:\.\d+)?)$", s_clean)
    if m2:
        v = float(m2.group(1))
        if "." in m2.group(1) and v < 1000:
            return int(round(v * 1000))
        return int(round(v))
    return None


def fmt_chainage(meters: Optional[int]) -> str:
    if meters is None:
        return "N/A"
    km = meters // 1000
    rem = meters % 1000
    return f"{km}+{rem:03d}"


@dataclass
class Provenance:
    doc_id: str
    file_name: str
    doc_type: str  # pdf | cad_pdf | xlsx | pptx
    location: dict[str, Any] = field(default_factory=dict)  # page / slide / sheet / cell / row
    raw_text: str = ""
    bbox: Optional[list[float]] = None
    evidence_img: Optional[str] = None
    table_preview: Optional[list[list[str]]] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExtractedFact:
    fact_id: str
    unit_type: str  # corridor_segment | point_asset | geometric_element | project_kpi
    entity_key: str
    chainage_start_m: Optional[int]
    chainage_end_m: Optional[int]
    value: dict[str, Any]
    provenance: Provenance

    def to_dict(self) -> dict[str, Any]:
        return {
            "fact_id": self.fact_id,
            "unit_type": self.unit_type,
            "entity_key": self.entity_key,
            "chainage_start_m": self.chainage_start_m,
            "chainage_end_m": self.chainage_end_m,
            "value": self.value,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class Observation:
    obs_id: str
    suite: str          # Hygiene | TCS_CAD | Structures | Geometry_IRC | Cost_Land
    dag_node: str       # N1..N6
    severity: str       # Critical | Major | Minor | Advisory
    discipline: str
    title: str
    description: str
    rule_ref: str
    suggested_action: str
    chainage_start_m: Optional[int] = None
    chainage_end_m: Optional[int] = None
    source_a: Optional[Provenance] = None
    source_b: Optional[Provenance] = None
    impact_nodes: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "obs_id": self.obs_id,
            "suite": self.suite,
            "dag_node": self.dag_node,
            "severity": self.severity,
            "discipline": self.discipline,
            "title": self.title,
            "description": self.description,
            "rule_ref": self.rule_ref,
            "suggested_action": self.suggested_action,
            "chainage_start_m": self.chainage_start_m,
            "chainage_end_m": self.chainage_end_m,
            "chainage_label": (
                f"{fmt_chainage(self.chainage_start_m)} - {fmt_chainage(self.chainage_end_m)}"
                if self.chainage_start_m is not None and self.chainage_end_m is not None and self.chainage_end_m != self.chainage_start_m
                else (fmt_chainage(self.chainage_start_m) if self.chainage_start_m is not None else "Project-Wide")
            ),
            "source_a": self.source_a.to_dict() if self.source_a else None,
            "source_b": self.source_b.to_dict() if self.source_b else None,
            "impact_nodes": self.impact_nodes,
            "metrics": self.metrics,
        }


DAG_NODES = [
    {
        "id": "N1",
        "label": "Standards & Scope",
        "docs": ["Schedule D", "Schedule B (§1–§2)"],
        "downstream": ["N2", "N3", "N4", "N6"],
    },
    {
        "id": "N2",
        "label": "Alignment & Geometry",
        "docs": ["Curve Reports.xlsx"],
        "downstream": ["N3", "N4"],
    },
    {
        "id": "N3",
        "label": "Cross-Sections (CAD & Schedule)",
        "docs": ["NH 753B TCS.pdf", "TCS Schedule.pdf"],
        "downstream": ["N4", "N5"],
    },
    {
        "id": "N4",
        "label": "Structures & Facilities",
        "docs": ["Schedule B (§2.9, §7)", "Draft DPR (§6.5)"],
        "downstream": ["N5", "N6"],
    },
    {
        "id": "N5",
        "label": "BOQ & Cost Estimate",
        "docs": ["Cost Estimate.xlsx (74 tabs)"],
        "downstream": ["N6"],
    },
    {
        "id": "N6",
        "label": "Executive Appraisal",
        "docs": ["PATSC PPT (39 slides)"],
        "downstream": [],
    },
]
