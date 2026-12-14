from __future__ import annotations

import os
import re
from typing import Any
import fitz

from backend.models import ExtractedFact, Provenance
from backend.extractors.evidence_render import render_annotated_pdf_region


def normalize_tcs_id(raw: str) -> str:
    s = re.sub(r"\s+", "", raw.upper())
    m = re.match(r"TCS-(\d+)\(?([A-C])?\)?", s)
    if m:
        num, suf = m.group(1), m.group(2) or ""
        return f"TCS-{num}{suf}"
    return s


def extract_tcs_cad(pdf_path: str, evidence_dir: str) -> dict[str, Any]:
    """
    Extract structured cross-section parameters from native vector CAD drawings
    in NH 753B TCS PDF (title block, mm dimensions, slopes, pavement layers + annotated PNGs).
    """
    doc = fitz.open(pdf_path)
    fname = os.path.basename(pdf_path)
    tcs_records: list[dict[str, Any]] = []
    facts: list[ExtractedFact] = []

    for idx in range(len(doc)):
        page = doc[idx]
        pno = idx + 1
        text = page.get_text("text")
        if pno == 1 and "TCS-" not in text.upper():
            continue  # cover sheet

        words = page.get_text("words")  # (x0, y0, x1, y1, word, block, line, word_no)
        blocks = page.get_text("blocks")

        # 1. Detect TCS ID (search multi-word text first so "TCS-7 (A)" / "TCS- 9 (B)" aren't truncated)
        tcs_id = None
        tcs_bbox = None
        m_full = re.search(r"TCS[ \t]*-[ \t]*\d+(?:[ \t]*\([A-C]\)|[ \t]*[A-C]\b)?", text, re.IGNORECASE)
        if m_full:
            tcs_id = normalize_tcs_id(m_full.group(0))
            rects = page.search_for(m_full.group(0).strip())
            if rects:
                r0 = rects[0]
                tcs_bbox = [r0.x0, r0.y0, r0.x1, r0.y1]
        if not tcs_id:
            for w in words:
                m = re.match(r"^TCS[-\s]*\d+(?:\([A-C]\)|[A-C])?$", w[4].strip(), re.IGNORECASE)
                if m:
                    tcs_id = normalize_tcs_id(w[4])
                    tcs_bbox = [w[0], w[1], w[2], w[3]]
                    break

        if not tcs_id:
            continue

        # 2. Extract Title / Description from title block lines
        title_desc = ""
        for b in blocks:
            btxt = " ".join(b[4].split())
            if any(k in btxt.upper() for k in ["FOUR-LANE", "FOUR LANE", "TWO-LANE", "CUTTING", "APPROACH", "BUILT-UP", "CARRIAGEWAY", "FLYOVER", "SERVICE ROAD"]):
                if len(btxt) > len(title_desc) and len(btxt) < 180:
                    title_desc = btxt

        # 3. Extract dimension callouts in mm (carriageway, paved shoulder, earthen shoulder, median, slip road)
        # Look for standard highway mm numbers: 7000, 7500, 5500, 1500, 1000, 2000, 1610, 610, 500, etc.
        dim_hits: list[dict[str, Any]] = []
        highlights = []
        if tcs_bbox:
            highlights.append((tcs_bbox, (0.15, 0.39, 0.92), tcs_id))

        for w in words:
            val_str = w[4].strip()
            if re.match(r"^(7000|7500|5500|1500|1000|2000|1610|610|500|3500|2500|11000|10000|9000|8500)$", val_str):
                bbox = [round(w[0], 1), round(w[1], 1), round(w[2], 1), round(w[3], 1)]
                dim_hits.append({"mm": int(val_str), "bbox": bbox})
                highlights.append((bbox, (0.05, 0.65, 0.4), f"{val_str}mm"))

        # 4. Extract pavement layer specs (e.g. "40 mm BC", "50 mm DBM", "250 mm REINFORCED WMM", "200 mm GSB")
        layer_patterns = [
            (r"(\d+)\s*mm\s*(?:BC|BITUMINOUS\s*CONCRETE)", "BC_mm"),
            (r"(\d+)\s*mm\s*(?:DBM|DENSE\s*BITUMINOUS)", "DBM_mm"),
            (r"(\d+)\s*mm\s*(?:REINFORCED\s*)?WMM", "WMM_mm"),
            (r"(\d+)\s*mm\s*GSB", "GSB_mm"),
            (r"(\d+)\s*mm\s*PQC", "PQC_mm"),
            (r"(\d+)\s*mm\s*DLC", "DLC_mm"),
            (r"(\d+)\s*mm\s*(?:SUBGRADE|SG)", "Subgrade_mm"),
        ]
        layers: dict[str, int] = {}
        flat_text = " ".join(text.split())
        for pat, key in layer_patterns:
            m = re.search(pat, flat_text, re.IGNORECASE)
            if m:
                layers[key] = int(m.group(1))

        # Highlight pavement layer keywords
        for kw in ["BC", "DBM", "WMM", "GSB", "CARRIAGEWAY", "PAVED", "MEDIAN"]:
            for r in page.search_for(kw)[:3]:
                highlights.append(([r.x0, r.y0, r.x1, r.y1], (0.9, 0.45, 0.05), kw))

        # 5. Extract camber/slopes
        slopes = sorted(set(re.findall(r"\b\d+(?:\.\d+)?%", flat_text)))

        # Render annotated evidence PNG for this CAD drawing
        img_name = f"cad_{tcs_id.lower().replace('-', '_')}.png"
        img_abs = os.path.join(evidence_dir, img_name)
        render_annotated_pdf_region(pdf_path, pno, img_abs, highlights=highlights, dpi=150)

        mm_vals = sorted(set(d["mm"] for d in dim_hits))
        rec = {
            "tcs_id": tcs_id,
            "page": pno,
            "title_desc": title_desc,
            "dimensions_mm": mm_vals,
            "has_7000mm_cw": 7000 in mm_vals,
            "has_1500mm_ps": 1500 in mm_vals,
            "has_1000mm_es": 1000 in mm_vals,
            "has_2000mm_es": 2000 in mm_vals,
            "layers": layers,
            "slopes": slopes,
            "vector_paths": len(page.get_drawings()),
            "evidence_img": f"evidence/{img_name}",
        }
        tcs_records.append(rec)

        facts.append(
            ExtractedFact(
                fact_id=f"cad_{tcs_id}",
                unit_type="corridor_segment",
                entity_key=tcs_id,
                chainage_start_m=None,
                chainage_end_m=None,
                value=rec,
                provenance=Provenance(
                    doc_id="DOC_TCS_CAD",
                    file_name=fname,
                    doc_type="cad_pdf",
                    location={"page": pno, "tcs_id": tcs_id},
                    raw_text=f"{tcs_id} | Dims(mm): {mm_vals} | Layers: {layers} | Slopes: {slopes}",
                    bbox=tcs_bbox,
                    evidence_img=f"evidence/{img_name}",
                ),
            )
        )

    doc.close()
    return {"tcs_drawings": tcs_records, "facts": facts, "total_pages": len(tcs_records) + 1}
