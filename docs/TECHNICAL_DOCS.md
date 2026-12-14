# Technical Documentation — Architecture, Validation Logic & Assessment

**Built by Grokking (`https://www.grokking.in/`) — Co-Founders: Viswarup Misra & Viswapriya Misra**  
*Built on on-premise Document Intelligence & Computer Vision pipelines currently being piloted with Indian PSUs and manufacturing clients for complex engineering diagrams, tender evaluations, and long-document understanding with interactive source traceability.*

---

## 1. System Architecture & Engineering Philosophy

The **NHAI DPR Appraisal Workbench** replaces black-box summarization with a deterministic, audit-grade 4-stage pipeline engineered around **Traceability**, **Deterministic Math**, **Zero Hallucination ("Missing = Flagged")**, and **100% On-Premise Execution**:

```text
Raw DPR Inputs (Schedule B/D, Draft DPR, Cost Estimate XLSX, Curve Reports XLSX, PATSC PPTX, TCS CAD PDF)
   │
   ▼
[Layer 1: Modality Extractors & Provenance]
   PyMuPDF (PDF + Native Vector CAD BBoxes & PNG Crops) | OpenPyXL (Values + Formulas) | PPTX XML
   │
   ▼
[Layer 2: Canonical Data Model & Unit Normalization]
   4 Canonical Units: Project KPI | Corridor Segment | TCS Template | Point Asset / Curve
   Integer-meter chainage normalization (116+670 -> 116670) + Uniform Provenance Envelope
   │
   ▼
[Layer 3: 6-Node Engineering Dependency DAG]
   N1 (Standards/Scope) -> N2 (Alignment) -> N3 (Cross-Sections/CAD) -> N4 (Structures) -> N5 (BOQ/Cost) -> N6 (PATSC)
   with N2 -> N4 (chainages/FRL clearance) and N3 -> N4 (approach width continuity)
   │
   ▼
[Layer 4: 5 Validation Suites + Declarative Rulebook (rules/irc_sp84_2019.json)]
   Hygiene/Contamination | TCS & CAD Audit | Structures Parity | IRC Geometry | Cost & Forest
   │
   ▼
[Layer 5: Local Storage & Officer-in-the-Loop Workbench UI]
   SQLite (dpr_audit.db) + audit_bundle.json + evidence/*.png -> FastAPI + Interactive UI + .xlsx Memo Export
```

### Key Architectural Highlights
* **Coordinate & Provenance Retention:** Every extracted entity preserves `(doc_id, file_name, page/slide/sheet/cell, bbox, evidence_img)` so officers verify findings in one click inside the Split-Screen Evidence Viewer.
* **DPR Dependency DAG & Blast-Radius Tracing:** Models upstream-to-downstream highway engineering causality (`N1` through `N6`). When upstream specs (`Schedule D`, `Curve Reports`) or BOQ inputs (`Forest-LA`) fail, downstream deliverables (`PATSC PPT`) are automatically marked `Warn (Upstream impact)`.
* **Live BOQ Sheet Formula Tracing:** In multi-tab workbooks like `Cost Estimate - Road works (R4).xlsx` (74 sheets), the extractor traces `RECAP (HAM)` formulas to isolate live sheets (`Bridge`, `Culvert`, `Grade Separator`, `Lane Configuration`) from stale unlinked template tabs (`Summary Str.`, `TCS Schedule`, `Major Bridge`, `Grade Seperator`), preventing false count corruption while flagging the stale tabs under Hygiene.

---

## 2. Validation Logic & Declarative Rule Sources

### A. Rule Sources (Zero Unverified Magic Numbers)
1. **Embedded DPR Commitments:**
   * `Schedule B`: Ruling design speed (`100 km/h`), restricted sharp-curve stretches (`80 km/h` in §2.3.1), mandatory Intermediate Sight Distance (§2.1), carriageway/shoulder/median widths (§1.1–1.2, §2.5.5), underpass clearances (§2.6.2).
   * `Curve Reports NH-753B.xlsx`: Embedded `K Values` table (Summit SSD/ISD & Valley HSD across `20–100 km/h`).
2. **Declarative IRC Rulebook (`rules/irc_sp84_2019.json`):**
   * `IRC:SP:84-2019 Clause 2.2`: Plain & Rolling Terrain speed (`100 km/h` ruling, `80 km/h` minimum).
   * `IRC:SP:84-2019 Clause 2.9.4, Table 2.6`: Horizontal Curve Radius (`400 m` desirable minimum, `250 m` absolute minimum).
   * `IRC:SP:84-2019 Clause 2.12`: Vertical Gradients (`2.5%` ruling, `3.3%` limiting).
   * Decoupling thresholds from code lets NHAI engineers update rules as circulars evolve without retraining models.
3. **Mathematical & Cross-Document Invariants:** Continuous `56,230 m` partition (`116+670` to `172+900`), structure/cost/forest parity, Excel formula health (`#REF!`, `#VALUE!`, `#N/A`), and foreign-project contamination forensics.

---

## 3. Performance & Accuracy Assessment (NH-753B Benchmark)
Evaluated end-to-end on the NHAI NH-753B core dataset (7 files, ~27 MB):
* **Total End-to-End Runtime:** **19.5–20.0 seconds** on standard laptop CPU (including rendering 25+ annotated PNG evidence crops).
* **Extraction Coverage:** `162` canonical facts, `19/19` CAD cross-section sheets (`TCS-1` through `TCS-13B`), `230` horizontal/vertical curves, `74` Excel sheets scanned, `39` PPTX slides parsed, and `155+` PDF pages across `Schedule B`, `Schedule D`, `TCS Schedule`, and `Draft DPR`.
* **Audit Yield:** **18 structured observations** (`Critical=8`, `Major=7`, `Minor=2`, `Advisory=1`), every one verified directly against raw source files with **0 arithmetic hallucinations**:
  * **3-Way Forest Area Conflict (`FIN-01`):** `62.9541 Ha` (PPT Slide 12) vs `80.6479 Ha` (PPT Slide 14 / DPR) vs `106.4406 Ha` (`Cost Estimate -> Forest-LA`).
  * **Contamination & Standards Conflicts (`HYG-01`, `HYG-02`, `HYG-03`):** Leftover `NH-20 Bijni–Mandi Tunnel` title on PPT Slide 1; `Schedule D` p.1 citing 2-lane `IRC:SP:73-2018` vs p.2 4-lane `IRC:SP:84-2019`; stale 6-lane tabs in Excel.
  * **Formula Integrity (`HYG-04`):** `1,361` error cells (`#REF!`, `#VALUE!`, `#N/A`) across `37` Excel sheets.
  * **Structure Mismatches (`STR`):** `Box Culvert` (`92` vs `94` vs `95`), `PUP` (`12` vs `13` vs `12`), `Major Bridge` (`5` vs `3 + 2 Viaduct` vs `5`), missing Sr. No. 6 in `Schedule B §7.7`.
  * **IRC Geometry Flags (`IRC-01`–`IRC-05`):** `4` curves `< 250 m` absolute min, `24` curves `< 400 m` desirable min, `13` vertical curves failing SSD/HSD `K`, `3` failing Schedule B §2.1 ISD `K`, `52` PVIs `> 2.5%` ruling grade.
  * **Schedule & CAD Verification (`TCS-03`, `TCS-04`):** `19/19` (`100%`) CAD sheets verified against `Schedule B`; `285.0 m` service road width typo caught in `Schedule B §2.8.2 Row 6`.

---

## 4. Current Prototype Limitations & Next Steps (Phase 2 Roadmap)

### Current Prototype Limitations (v1 PoC)
1. **Native Vector PDFs Assumed for v1 CAD Extraction:** `tcs_cad_extractor.py` parses selectable vector text and geometry paths; degraded/skewed raster scans without embedded text require VLM/OCR routing.
2. **Large Full-Corridor Sheets Scoped Out of v1 Runtime:** `NH 753B - Plan & Profile.pdf` (`356 MB`) and `Netrang Road Furniture Drawing.pdf` (`280 MB`) plus Bridge GADs are scoped for tiled Phase-2 batch processing.
3. **Single-Submission Snapshot & Aggregated BOQ Attribution:** Audits one submission at a time (`R1`) and checks category-level BOQ roll-ups where individual culvert/bridge IDs are absent.

### Next Steps & Enterprise Roadmap
1. **Formal Rulebook Consistency Verification (Lean / Z3):** Apply formal logic / SMT verification (`Lean` / `Z3`) to the digitized IRC/MoRTH/NHAI rule library itself—ensuring that when new NHAI policy circulars are digitized and added, they do not introduce logical contradictions, circular overrides, or blind spots against existing IRC clauses.
2. **Intelligent Scanned-Document Routing, Image Processing & Specialized VLMs:** While v1 uses `PyMuPDF` for native digital/vector PDFs, Phase 2 introduces automatic page-type routing: scanned/raster pages and legacy GADs are routed through an image-processing pipeline (deskewing, denoising, adaptive thresholding, resolution normalization, region cropping) and read by specialized on-premise open-weight Vision-Language Models (VLMs) to ensure high extraction accuracy with bounding-box provenance.
3. **Long-Document Multi-Page Table Stitching & Grounded Q&A:** Upgrade narrative/table ingestion to the full `Triage → Stitch → Windowed Extract` pipeline—stitching 4–15 page `Schedule B` continuation tables via column x-coordinate alignment, and adding hierarchy-aware chunking (`Chapter → Section → Paragraph`) with hybrid search (BM25 + vector embeddings) for a citation-only Officer Q&A drawer.
4. **Full-Corridor Drawings, Statistical Outliers & `R1 → R2` Diffing:** Extend CV extraction to Bridge/VUP GADs, `Plan & Profile`, and `Road Furniture` with GIS/KMZ overlay; add statistical unit-rate outlier screening against regional SoR benchmarks; and implement `R1 vs R2` multi-revision diffing to verify consultant closure of prior PATSC remarks.
