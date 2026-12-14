from __future__ import annotations

import os
from typing import Iterable, Optional, Tuple
import fitz


def render_annotated_pdf_region(
    pdf_path: str,
    page_num_1based: int,
    out_path: str,
    highlights: Iterable[Tuple[list[float], tuple[float, float, float], str]] = (),
    dpi: int = 160,
    crop_box: Optional[list[float]] = None,
) -> str:
    """
    Render a PDF page (or cropped region) to PNG with colored highlight boxes.
    `highlights`: iterable of (bbox [x0, y0, x1, y1], rgb_0_1, label)
    Returns relative path to `out_path`.
    """
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    doc = fitz.open(pdf_path)
    page = doc[page_num_1based - 1]
    shape = page.new_shape()

    for bbox, color, _label in highlights:
        if not bbox or len(bbox) != 4:
            continue
        rect = fitz.Rect(bbox) + (-3, -2, 3, 2)
        shape.draw_rect(rect)
        shape.finish(color=color, fill=color, fill_opacity=0.16, width=1.8)

    shape.commit()
    clip = fitz.Rect(crop_box) if crop_box else None
    pix = page.get_pixmap(dpi=dpi, clip=clip)
    pix.save(out_path)
    doc.close()
    return out_path


def find_phrase_bboxes(page: fitz.Page, phrases: list[str], max_hits: int = 12) -> list[list[float]]:
    bboxes: list[list[float]] = []
    for ph in phrases:
        if not ph:
            continue
        rects = page.search_for(ph)
        for r in rects:
            bboxes.append([round(r.x0, 2), round(r.y0, 2), round(r.x1, 2), round(r.y1, 2)])
            if len(bboxes) >= max_hits:
                return bboxes
    return bboxes
