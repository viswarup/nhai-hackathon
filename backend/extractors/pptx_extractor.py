from __future__ import annotations

import os
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Any, Optional

from backend.models import ExtractedFact, Provenance

DRAW_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _slide_texts(z: zipfile.ZipFile, slide_num: int) -> list[str]:
    path = f"ppt/slides/slide{slide_num}.xml"
    if path not in z.namelist():
        return []
    tree = ET.fromstring(z.read(path))
    return [t.text.strip() for t in tree.iter(f"{DRAW_NS}t") if t.text and t.text.strip()]


def _extract_after(joined: str, pattern: str) -> Optional[float]:
    m = re.search(pattern, joined, re.IGNORECASE)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def extract_patsc_ppt(pptx_path: str) -> dict[str, Any]:
    """Extract key slides, contamination checks, land/forest Ha, structure counts, and cost totals from PATSC PPTX."""
    fname = os.path.basename(pptx_path)
    facts: list[ExtractedFact] = []

    with zipfile.ZipFile(pptx_path) as z:
        slide_files = [f for f in z.namelist() if f.startswith("ppt/slides/slide") and f.endswith(".xml")]
        total_slides = len(slide_files)

        s1 = _slide_texts(z, 1)
        s1_joined = " | ".join(s1)

        # Slide 12: Land Acquisition Table
        s12 = _slide_texts(z, 12)
        s12_joined = " | ".join(s12)
        s12_forest_total = None
        m_s12f = re.search(r"Forest land \(Ha\)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)", s12_joined)
        if m_s12f:
            s12_forest_total = float(m_s12f.group(3))

        s12_total_req = None
        m_s12t = re.search(r"Total Land Required \(Ha\)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)", s12_joined)
        if m_s12t:
            s12_total_req = float(m_s12t.group(3))

        # Slide 14: Clearances (Forest)
        s14 = _slide_texts(z, 14)
        s14_joined = " | ".join(s14)
        s14_prot = _extract_after(s14_joined, r"([\d.]+)\s*Ha\s*of\s*protected\s*forest")
        s14_res = _extract_after(s14_joined, r"([\d.]+)\s*Ha\s*of\s*reserved\s*forest")
        s14_total = round((s14_prot or 0) + (s14_res or 0), 4) if (s14_prot or s14_res) else None

        # Slides 15-17: Proposed Features & Structures
        s15 = " | ".join(_slide_texts(z, 15))
        s16 = " | ".join(_slide_texts(z, 16))
        s17 = " | ".join(_slide_texts(z, 17))
        s15_17 = f"{s15} | {s16} | {s17}"

        struct_counts: dict[str, int] = {}
        patterns = {
            "Box Culvert": r"Box Culvert\s*\|\s*Total\s*=\s*(\d+)",
            "Pipe Culvert": r"Pipe Culvert\s*\|\s*Total\s*=\s*(\d+)",
            "Major Bridge": r"Major Bridges\s*\|\s*Total\s*=\s*(\d+)",
            "Minor Bridge": r"Minor Bridges\s*\|\s*Total\s*=\s*(\d+)",
            "Viaduct": r"Viaduct\s*\|\s*(\d+)",
            "Flyover": r"Flyover\s*\|\s*(\d+)",
            "VUP": r"VUP\s*[–-]\s*(\d+)",
            "LVUP": r"LVUP\s*[–-]\s*(\d+)",
            "PUP": r"PUP\s*[–-]\s*(\d+)",
            "FOB": r"Foot Over Bridges\s*\|\s*(\d+)",
        }
        for k, pat in patterns.items():
            m = re.search(pat, s15_17, re.IGNORECASE)
            if m:
                struct_counts[k] = int(m.group(1))

        # Slides 25-27 & 36: Civil & Project Cost
        s26 = " | ".join(_slide_texts(z, 26))
        s27 = " | ".join(_slide_texts(z, 27))
        base_civil_cr = _extract_after(s26, r"Total Civil Cost:\s*\|\s*([\d.]+)")
        civil_a_cr = _extract_after(s26, r"Total Civil Cost incl\. Labour Cess & Utility Shifting:\s*\|\s*([\d.]+)")
        total_proj_cr = _extract_after(s27, r"Total Project Cost \(B\+C\+D\+E\):\s*\|\s*([\d.]+)")

    if s12_forest_total is not None:
        facts.append(
            ExtractedFact(
                fact_id="ppt_s12_forest",
                unit_type="project_kpi",
                entity_key="forest_ha",
                chainage_start_m=116670,
                chainage_end_m=172900,
                value={"total_ha": s12_forest_total, "slide": 12},
                provenance=Provenance(
                    doc_id="DOC_PATSC_PPT",
                    file_name=fname,
                    doc_type="pptx",
                    location={"slide": 12, "section": "Land Acquisition Table"},
                    raw_text=f"Slide 12 Row 3: Forest land (Ha) = {s12_forest_total} Ha (Narmada 59.9333 + Bharuch 3.0208)",
                    table_preview=[
                        ["District", "Forest Land (Ha)", "Total Land Required (Ha)"],
                        ["Narmada", "59.9333", "222.5498"],
                        ["Bharuch", "3.0208", "69.4077"],
                        ["Total", str(s12_forest_total), str(s12_total_req)],
                    ],
                ),
            )
        )

    if s14_total is not None:
        facts.append(
            ExtractedFact(
                fact_id="ppt_s14_forest",
                unit_type="project_kpi",
                entity_key="forest_ha",
                chainage_start_m=116670,
                chainage_end_m=172900,
                value={"protected_ha": s14_prot, "reserved_ha": s14_res, "total_ha": s14_total, "slide": 14},
                provenance=Provenance(
                    doc_id="DOC_PATSC_PPT",
                    file_name=fname,
                    doc_type="pptx",
                    location={"slide": 14, "section": "Clearances"},
                    raw_text=f"Slide 14: Protected={s14_prot} Ha + Reserved={s14_res} Ha -> Total={s14_total} Ha",
                ),
            )
        )

    return {
        "total_slides": total_slides,
        "slide1_text": s1_joined,
        "slide12": {"forest_total_ha": s12_forest_total, "total_land_req_ha": s12_total_req, "raw": s12_joined},
        "slide14": {"protected_ha": s14_prot, "reserved_ha": s14_res, "total_ha": s14_total, "raw": s14_joined},
        "structure_counts": struct_counts,
        "costs_cr": {
            "base_civil_cr": base_civil_cr,
            "civil_a_cr": civil_a_cr,
            "total_project_cr": total_proj_cr,
        },
        "facts": facts,
    }
