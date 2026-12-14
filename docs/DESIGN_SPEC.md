# NHAI DPR Appraisal Workbench — Product Spec & Architecture Design Document

> **Project:** Automated DPR Review & Validation Prototype (NHAI Innovation Hackathon 8.0)  
> **Reference Dataset:** NH-753B (GJ/MH Border – Sagbara – Dediapada – Netrang, Gujarat, 56.230 km HAM)  
> **Deployment Philosophy:** 100% On-Premise / Offline-Capable, CPU-First, Evidence-Grounded ("No AI Guesswork")

---

## 1. Executive Summary & Design Goals

This document specifies the architecture, canonical data model, validation DAG, rulebook, storage schema, and user interface for the **NHAI DPR Appraisal Workbench**—an automated, explainable review system for National Highway Detailed Project Reports (DPRs).

### Core Principles
1. **Assisting, Not Replacing NHAI Officers:** All findings are structured as review observations with severity (`Critical`, `Major`, `Minor`, `Advisory`) and officer triage (`Confirm`, `Dismiss`, `Edit Remark`), exportable as an official NHAI Observation Sheet.
2. **Strict Grounding & Traceability:** Every extracted value carries a **Provenance Envelope** (file, page/slide/sheet/cell, bounding box, and pre-rendered PNG evidence highlight). No ungrounded claims or LLM-invented arithmetic.
3. **Zero Mandatory Cloud / GPU Dependency:** Runs locally on standard CPU hardware using deterministic document/CAD parsing + optional local VLM extension hooks for scanned legacy GADs.
4. **NHAI Confidentiality Safe:** Raw DPR documents remain outside public version control (`.gitignore`d or loaded via `--data-dir`), with an optional anonymized/redacted demo bundle for public showcasing.

---

## 2. Scoped Input Corpus (Core Subset)

To maximize precision and demonstrable depth, v1 targets **7 core DPR artifacts** (plus `Schedule D` as the standards reference = ~27 MB total):

| ID | File Name | Format | Role in Appraisal | Key Targets Extracted |
| :--- | :--- | :--- | :--- | :--- |
| `DOC_SCHED_B` | `Technical Schedules (PDF Files)/Schedule B (NH-753B).pdf` | Digital PDF (61 pp) | **Contractual Truth** | Widths (§1.1–1.2), Design speeds & speed-restricted stretches (§2.2–2.3), Underpass clearances (§2.6), Service roads (§2.8), TCS table (§2.10), Structure summary (§7.7) |
| `DOC_SCHED_D` | `Technical Schedules (PDF Files)/Schedule D (NH-753B).pdf` | Digital PDF (12 pp) | **Standards Reference** | Governing IRC/MoRTH manuals (`IRC:SP:84-2019`), circular citations, hygiene check |
| `DOC_COST_XLS` | `PATSC Documents/Cost Estimate - Road works (R4) (15.09.2026).xlsx` | XLSX (74 sheets) | **Financial & BOQ Truth** | `RECAP (HAM/EPC)`, `Forest-LA`, `Normative`, `Lane Configuration`, `TCS Schedule`, `Summary Str.`, `Bridge`, `Culvert`, `Grade Separator`, formula error scan |
| `DOC_PATSC_PPT` | `PATSC Documents/PATSC PPT (NH-753B) Netrang-Sagbara (R02).pptx` | PPTX (39 slides) | **Executive Appraisal Deck** | Project title/corridor, Land/Forest table (Slides 12 & 14), Features & structures (Slides 15–23), MLFF toll plaza (Slide 24), Civil & Normative cost (Slides 25–36) |
| `DOC_TCS_SCHED` | `Typical Cross Sections/TCS Schedule NH-753B (02-09-2026).pdf` | Digital PDF (5 pp) | **Corridor Partition** | Chainage intervals (`116+670` to `172+900`), length, TCS type, description |
| `DOC_TCS_CAD` | `Typical Cross Sections/NH 753B TCS -02-09-2026.pdf` | Vector CAD PDF (20 pp) | **Engineering Drawings** | Title block (`TCS-1` .. `TCS-13(B)`), mm widths (`7000`, `1500`, `1000`), slopes (`2.5%`), pavement crust callouts (`BC`, `DBM`, `WMM`, `GSB`) with exact bounding boxes |
| `DOC_CURVE_XLS` | `Plan & Profile & Alignment Data/Curve Reports NH-753B.xlsx` | XLSX (10 sheets) | **Geometric Design Math** | Horizontal curves (`HCR`, `REF1`), Vertical profile (`VCR`, `Profile Check`), embedded IRC `K Values` & `Widening` tables, Superelevation (`e%`) |
| `DOC_MAIN_DPR` | `Reports/NH 753B Draft DPR (Main Report)-R1.pdf` | Digital PDF (77 pp) | **Narrative Summary** | Key Features (§2.1), Structures (§6.5), Forest & LA (§7.8, §8.2), Project Cost (§10), TCS summary (§15) |

---

## 3. System Architecture & Pipeline

```mermaid
flowchart LR
    subgraph Inputs["1. Raw DPR Inputs"]
        PDF["Digital PDFs (Schedule B/D, Draft DPR, TCS Schedule)"]
        CAD["Vector CAD PDFs (NH 753B TCS Drawings)"]
        XLS["Excel Workbooks (Cost Estimate, Curve Reports)"]
        PPT["Appraisal Deck (PATSC PPTX)"]
    end

    subgraph Extractors["2. Modality Extractors + Provenance"]
        E_PDF["PyMuPDF Parser (Text, Tables, BBoxes)"]
        E_CAD["CAD Zone Extractor (Title Block, mm Dims, Layers + PNG Crops)"]
        E_XLS["OpenPyXL Parser (Values, Formulas, Error Scan)"]
        E_PPT["PPTX XML Parser (Slide Text, Tables, Slide Index)"]
    end

    subgraph Canonical["3. Canonical DPR Model (4 Units)"]
        U1["CorridorSegment (Chainage Intervals)"]
        U2["PointAsset (Bridges, VUP, LVUP, PUP, Culverts, Toll)"]
        U3["GeometricElement (HCR, VCR, Speed, K, e%)"]
        U4["ProjectKPI (Length, Cost, Forest Ha, LA Ha)"]
    end

    subgraph Engine["4. Validation DAG & Rule Engine"]
        RULES["rules/irc_sp84_2019.json + Embedded DPR Rules"]
        DAG["5 Audit Engines (Hygiene, TCS/CAD, Structures, IRC, Cost/LA)"]
    end

    subgraph Storage["5. Local Persistence"]
        DB[("SQLite: dpr_audit.db")]
        JSON["audit_bundle.json"]
        IMG["evidence/*.png"]
    end

    subgraph UI["6. NHAI Appraisal Workbench (React + FastAPI)"]
        DASH["Triage Dashboard & DAG Health"]
        STRIP["Chainage Strip (116+670 to 172+900)"]
        MAT["Reconciliation Matrices"]
        SPLIT["Split-Screen Evidence + .xlsx Export"]
    end

    PDF --> E_PDF --> Canonical
    CAD --> E_CAD --> Canonical
    XLS --> E_XLS --> Canonical
    PPT --> E_PPT --> Canonical
    Canonical --> DAG
    RULES --> DAG
    DAG --> DB
    DAG --> JSON
    E_CAD --> IMG
    E_PDF --> IMG
    DB --> UI
    JSON --> UI
    IMG --> UI
```

---

## 4. DPR Dependency DAG (Validation & Blast-Radius Model)

A highway DPR follows a strict engineering dependency chain. Modeling this as a fixed **6-node Directed Acyclic Graph (DAG)** allows the system to:
1. Execute validations in topological order (upstream specs before downstream aggregates).
2. Trace **blast radius**: flag which downstream deliverables (`Cost Estimate`, `PATSC PPT`) are tainted when an upstream input (`Schedule D`, `TCS`, `Forest-LA`) has defects.

```mermaid
flowchart TD
    N1["Node 1: Standards & Scope (Schedule D, Schedule B s1-s2)"]
    N2["Node 2: Alignment & Geometry (Curve Reports.xlsx)"]
    N3["Node 3: Cross-Sections & CAD (TCS Drawings + TCS Schedule)"]
    N4["Node 4: Structures & Facilities (Schedule B s2.9, s7 + Draft DPR)"]
    N5["Node 5: BOQ & Cost Estimate (Cost Estimate.xlsx)"]
    N6["Node 6: Executive Appraisal (PATSC PPTX)"]

    N1 -->|"Design speed, widths, IRC code"| N2
    N1 -->|"Carriageway/median widths"| N3
    N1 -->|"Clearances & norms"| N4
    N2 -->|"Cut/fill, curve widening"| N3
    N2 -->|"Chainages, skew & FRL clearances"| N4
    N3 -->|"Approach widths & deck continuity"| N4
    N3 -->|"TCS lengths & pavement crust"| N5
    N4 -->|"Structure counts & spans"| N5
    N5 -->|"Civil cost, Forest-LA, Normative"| N6
    N4 -->|"Structure summary tables"| N6
    N1 -->|"Project length & scope"| N6
```

---

## 5. Canonical Data Model & Storage Schema

All extracted facts normalize into **4 Canonical Units** stored in SQLite (`data/dpr_audit.db`) and exported to `audit_bundle.json`.

### Canonical Units (`extracted_facts`)
| `unit_type` | Primary Join Key | Example Fields in `value_json` | Sources Joined |
| :--- | :--- | :--- | :--- |
| `corridor_segment` | `[chainage_start_m, chainage_end_m]` (e.g., `116670`–`117240`) | `tcs_id`, `length_m`, `cw_width_mm`, `paved_shoulder_mm`, `median_type`, `crust_layers` | `TCS Schedule PDF`, `NH 753B TCS CAD`, `Schedule B §2.10`, `Cost Estimate (Lane Configuration)` |
| `point_asset` | `(asset_type, chainage_m)` | `asset_type` (`VUP`, `LVUP`, `PUP`, `FOB`, `Major Bridge`, `Minor Bridge`, `Box Culvert`, `Pipe Culvert`, `Toll`), `span_str`, `length_m`, `count` | `Schedule B`, `PATSC PPT`, `Draft DPR`, `Cost Estimate (Summary Str., Bridge, Culvert, Grade Separator)` |
| `geometric_element` | `(element_type, station_m)` | `curve_no`, `radius_m`, `design_speed_kmph`, `e_pct`, `pvi_station_m`, `grade_in`, `grade_out`, `curve_type` (`Crest`/`Sag`), `k_value`, `curve_len_m` | `Curve Reports.xlsx` (`HCR`, `VCR`, `Profile Check`, `REF1`, `e%`), `Schedule B §2.2–2.3` |
| `project_kpi` | `metric_key` | `design_length_km`, `existing_length_km`, `civil_cost_cr`, `total_cost_ham_cr`, `forest_reserved_ha`, `forest_protected_ha`, `forest_total_ha`, `private_land_ha`, `govt_land_ha` | `PATSC PPT`, `Cost Estimate (RECAP, Forest-LA, Normative)`, `Draft DPR`, `Schedule A/B` |

### Provenance Envelope (Attached to Every Fact)
```json
{
  "doc_id": "DOC_COST_XLS",
  "file_name": "Cost Estimate - Road works (R4) (15.09.2026).xlsx",
  "location": { "sheet": "Forest-LA", "cell": "D5:D6", "page": null, "slide": null },
  "raw_text": "Reserved Forest: 62.76 Ha | Protected Forest: 43.6806 Ha",
  "bbox": null,
  "evidence_img": "evidence/cost_forest_la.png"
}
```

### SQLite Schema (`data/dpr_audit.db`)
1. `documents (doc_id TEXT PK, file_name TEXT, doc_type TEXT, page_or_sheet_count INT, project_identity_ok INT, metadata_json TEXT)`
2. `extracted_facts (fact_id TEXT PK, unit_type TEXT, entity_key TEXT, chainage_start_m INT, chainage_end_m INT, value_json TEXT, provenance_json TEXT)`
3. `observations (obs_id TEXT PK, suite TEXT, dag_node TEXT, severity TEXT, discipline TEXT, title TEXT, description TEXT, rule_ref TEXT, suggested_action TEXT, chainage_start_m INT, chainage_end_m INT, source_a_json TEXT, source_b_json TEXT, impact_nodes_json TEXT)`
4. `officer_reviews (obs_id TEXT PK, status TEXT, remark TEXT, reviewed_by TEXT, updated_at TEXT)` — `status` in `Pending | Confirmed | Dismissed`

---

## 6. Validation Rules & The 5 Audit Suites

### Rule Sources
1. **Self-Contained DPR Rules:** `Curve Reports.xlsx` (`K Values`, `Widening` tabs), `Schedule B` (§1.1–1.2 widths, §2.1 ISD mandate, §2.2–2.3 design speed & `80 km/h` restricted zones, §2.6 underpass clearances).
2. **Published `IRC:SP:84-2019` Rulebook (`rules/irc_sp84_2019.json`):**
   * Clause 2.2 (Plain/Rolling Terrain): Ruling Speed = `100 km/h`, Minimum Speed = `80 km/h`.
   * Clause 2.9.4 / Table 2.6: Desirable Min Radius = `400 m`, Absolute Min Radius = `250 m`.
   * Clause 2.9.3: Max Superelevation = `7%` (`5%` when `R > desirable min` or urban/major junction).
   * Clause 2.12: Ruling Gradient = `2.5%`, Limiting = `3.3%`, Exceptional = `5.0%`.
3. **Mathematical & Cross-Document Invariants:** Zero gaps/overlaps on `116+670`–`172+900`, count/total parity, Excel formula health (`#REF!`, `#VALUE!`, `#N/A`), and project identity hygiene.

### Audit Suite Matrix
| Suite | Rule IDs | Checks Performed | Mapped NHAI Area |
| :--- | :--- | :--- | :--- |
| **1. Document Hygiene & Contamination** | `HYG-01` .. `HYG-04` | Foreign project titles/headers (`NH-20`, `NH-113`, `Six-lane Capital Region`); conflicting standards in `Schedule D` (`IRC:SP:73-2018` 2-lane vs `IRC:SP:84-2019` 4-lane); Excel `#REF!` / `#VALUE!` / `#N/A` formula scan. | `iv. Completeness & Consistency` |
| **2. Cross-Section (CAD) & Corridor Audit** | `TCS-01` .. `TCS-04` | Partition completeness (`116+670`–`172+900` = `56,230 m`, gaps/overlaps); Vector CAD extraction from `NH 753B TCS.pdf` (`TCS-1`..`13B` widths & pavement crust) vs `Schedule B §1.1–1.2`; `TCS Schedule PDF` lengths vs `Cost Estimate (Lane Configuration)` vs `Cost Estimate (TCS Schedule)` tab; `Schedule B §2.8.2` typo check (`285 m` width). | `i. Extraction`, `iii. Schedule Validation` |
| **3. Structure & Asset Reconciliation** | `STR-01` .. `STR-03` | Cross-reconciles counts & chainages for `Major Bridges`, `Minor Bridges`, `VUP`, `LVUP`, `PUP`, `FOB`, `Box Culverts`, `Pipe Culverts`, `MLFF Toll Plaza` across `Schedule B §7.7`, `PATSC PPT`, `Draft DPR`, and `Cost Estimate`. | `iii. Schedule Validation`, `iv. Consistency` |
| **4. Geometric Design Validation (IRC)** | `IRC-01` .. `IRC-05` | Evaluates every horizontal curve in `HCR`/`REF1` against `400 m` / `250 m` radii; checks every vertical curve in `Profile Check` against `Curve Reports!K Values` (`ISD` required by `Schedule B §2.1`); checks gradients against `2.5%` / `3.3%` / `5.0%`; verifies `80 km/h` speed zones match `Schedule B §2.3.1`. | `ii. Technical Validation` |
| **5. Cost, Land & Forest Audit** | `FIN-01` .. `FIN-04` | Reconciles Reserved/Protected/Total Forest Ha and Private/Govt LA Ha across `PATSC PPT` (Slides 12 & 14), `Cost Estimate (Forest-LA)`, and `Draft DPR`; verifies `RECAP (HAM)` / `RECAP (EPC)` sub-estimate sums and normative cost/km vs `PATSC PPT` Slides 25–36. | `iv. Consistency`, `v. Observations` |

---

## 7. User Interface Specification (4 Focused Views)

The frontend is a **React + Vite + Tailwind** single-page application compiled into `frontend/dist` and served directly by FastAPI on `http://localhost:8000` (so evaluators need **only Python** to run the entire stack).

1. **Top Health Scorecard & Interactive DAG Bar:**
   * Project banner (`NH-753B | 56.230 km | HAM | ₹1,252.58 Cr`) + Severity counters (`Critical`, `Major`, `Minor`, `Advisory`).
   * Clickable 6-node **DPR Dependency DAG** showing node status (`Pass / Warn / Fail`) and downstream impact highlighting.
2. **Corridor Chainage Strip (`116+670` → `172+900`):**
   * Interactive horizontal timeline with tracks for **TCS Segments**, **IRC Geometry Flags**, and **Audit Discrepancy Pins**. Clicking/brushing a chainage range filters the observation table.
3. **Reconciliation Matrices Tab:**
   * Side-by-side comparison tables (*Structures Count Matrix*, *TCS Length Matrix*, *Land, Forest & Cost Matrix*) with automated mismatch highlighting (`Red` = conflict, `Green` = matched).
4. **Observation Queue + Split-Screen Evidence Inspector:**
   * Left: Filterable observation list + Officer Triage controls (`Confirm` / `Dismiss` / `Remark`) + **1-Click Export to NHAI Observation Sheet (`.xlsx`)**.
   * Right: **Source A vs. Source B Dual Viewer** displaying side-by-side evidence (pre-rendered PDF/CAD PNGs with colored bounding boxes, structured Excel sheet/cell snapshots, or PPTX slide excerpts).

---

## 8. Repository Layout & Evaluator Workflow

```text
nhai-dpr-inspector/
├── README.md
├── requirements.txt
├── run.py                         # One-command CLI: runs pipeline + starts FastAPI server
├── rules/
│   └── irc_sp84_2019.json         # Declarative, clause-cited IRC rulebook
├── backend/
│   ├── extractors/                # pdf_extractor.py, tcs_cad_extractor.py, xlsx_extractor.py, pptx_extractor.py
│   ├── validators/                # hygiene.py, tcs_audit.py, structures.py, geometry_irc.py, cost_land.py
│   ├── models.py                  # Canonical data classes & provenance schema
│   ├── pipeline.py                # Orchestrates DAG execution -> SQLite + JSON + evidence PNGs
│   └── server.py                  # FastAPI app (API + static React dist + .xlsx Memo export)
├── frontend/                      # React + Vite + Tailwind source + pre-built dist/
├── docs/
│   ├── DESIGN_SPEC.md             # Technical architecture & validation spec
│   └── CONCEPT_NOTE.md            # Hackathon Deliverable #1
└── .gitignore                     # Excludes raw DPR files if published publicly
```

### Target Evaluator Experience
```bash
pip install -r requirements.txt
python run.py --data-dir "/path/to/NH753B Sagbara Netrang"
# -> Extracts, runs 5 audit suites (~10-15s), writes SQLite + evidence PNGs, opens http://localhost:8000
```

---

## 9. Open Decisions Before Implementation
1. **Repository Location & Raw Files:** Create the new project at `/Users/viswarup/Downloads/nhai-dpr-inspector`? And should we copy the 7 core files (~27 MB) into `sample_data/` (for private repo / direct submission) or keep them external via `--data-dir` (for public GitHub)?
2. **Evidence Rendering:** Use PyMuPDF high-DPI page/region PNG rendering with drawn bounding boxes for PDF & CAD (`NH 753B TCS.pdf`, `Schedule B`, `TCS Schedule`), plus structured HTML/table snapshots for Excel & PPTX slides?
