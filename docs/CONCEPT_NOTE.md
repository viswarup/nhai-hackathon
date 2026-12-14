# Concept Note — NHAI DPR Appraisal Workbench

**NHAI Innovation Hackathon 8.0 Submission**  
*Automated Detailed Project Report (DPR) Review, Technical Validation & Evidence-Linked Observation Workbench*

---

## 1. Executive Summary & Problem Statement
Reviewing a National Highway Detailed Project Report (DPR) requires auditing hundreds to thousands of pages of narrative reports, technical schedules, Bills of Quantities (BOQs), geometric tables, appraisal presentations, and CAD engineering drawings against evolving IRC Codes, MoRTH Specifications, and NHAI circulars. Manual review is inherently sample-based, vulnerable to reviewer workload, and prone to letting cross-document inconsistencies, template contamination, and arithmetic errors slip into bidding and execution—triggering costly Change-of-Scope (CoS) claims and delays.

Built on foundational **on-premise Document Intelligence and Computer Vision pipelines currently being piloted with Indian PSUs and manufacturing enterprises**, this solution is an **AI-Assisted DPR Appraisal & Validation Workbench** engineered around four strict principles:

1. **Auditability & Traceability Over Black-Box AI:** Every finding links directly to its source document, page/slide/sheet/row, or drawing bounding box alongside the conflicting artifact or IRC/MoRTH clause—never an unexplained score.
2. **Deterministic Math, Targeted AI:** Programmatic layout parsers and Vision-Language pipelines handle unstructured PDFs and CAD drawings; deterministic Python rules and relational joins handle all counting, chainage math, arithmetic checks, and threshold validation.
3. **Zero Hallucination ("Missing = Flagged"):** Outputs are strictly confined to extracted source evidence. Absent clearances, broken formulas, or missing parameters are explicitly flagged rather than inferred.
4. **Officer-in-the-Loop & 100% On-Premise:** All findings carry an explicit `Pending / Confirmed / Dismissed` officer triage workflow to assist—never replace—NHAI Domain Experts and Appraisal Committees, running 100% behind corporate/NIC firewalls with zero external cloud API calls.

---

## 2. Team & Prior On-Premise Document AI Experience (`grokking.in`)
The prototype is developed by the team behind **Grokking (`https://www.grokking.in/`)**, an enterprise Document AI company building 100% on-premise extraction and evaluation systems for complex industrial workflows:

* **Viswarup Misra — Co-Founder (AI Research & Engineering):** IIT engineer with a Master's degree from the US and an ex-Amazon data scientist. Leads the document extraction, layout parsing, and evaluation pipelines at the core of every product (`viswarup@grokking.in`).
* **Viswapriya Misra — Co-Founder (Product & Enterprise Workflows):** Master's in Data Science from NJIT and ex-NIH data scientist focused on analytics and data pipelines. Shapes product workflows around how enterprise appraisal and engineering teams operate (`viswapriya@grokking.in`).

### Relevant Capabilities Being Piloted with PSUs & Manufacturing Clients
*(Client identities kept confidential; all systems run strictly on-premise inside client networks.)*
* **Complex Tender & RFP Evaluation Pilots (Indian PSUs):** Automated multi-document ingestion and pre-qualification evaluation across hundreds of vendor pages per bid pack (digital and scanned), cutting multi-month manual reviews to days with **one-click bounding-box traceability** and strict DPDP Act / CERT-In on-premise data residency.
* **Engineering Drawing & CAD Extraction Pilots (Manufacturing Clients):** Spatial extraction of title blocks, Bill of Materials (BOM) tables, revision histories, and rotated/vertical callouts from complex CAD sheets and legacy archives—running air-gapped on standard CPU hardware with every value traced back to its exact drawing location.
* **Long-Document Understanding & Quotation Pipelines (Enterprise Teams):** Parsing unstructured inquiries, multi-page specifications, and catalogs with fuzzy semantic matching and "flag, never guess" exception handling.

---

## 3. Proposed Solution & Methodology (NH-753B Proof of Concept)
Rather than a generic document chatbot, our platform decomposes the **6 core NH-753B DPR artifacts** (`Schedule B`, `Cost Estimate R4`, `PATSC PPT R02`, `TCS Schedule + CAD Drawings`, `Curve Reports`, `Draft DPR Main Report`, plus `Schedule D` standards reference) into **4 Canonical Audit Units** (`Project KPI`, `Corridor Segment`, `TCS Template`, `Point Asset / Curve`) linked across a **6-Node Highway Engineering Dependency DAG**:

`N1 Standards & Scope → N2 Alignment & Geometry → N3 Cross-Sections (CAD & Schedule) → N4 Structures & Facilities → N5 BOQ & Cost Estimate → N6 Executive Appraisal`

### Five Validation & Forensic Suites (All 5 NHAI Problem Areas Addressed)
| Audit Suite | NHAI Area | Automated Logic & Verification Tag |
| :--- | :--- | :--- |
| **1. Hygiene, Template & Formula Forensics** | `iv. Completeness & Consistency` | Detects foreign project contamination (`NH-20 Bijni–Mandi`, `Six-lane Capital Region`), conflicting standards (`Schedule D` citing 2-lane `IRC:SP:73-2018` vs 4-lane `IRC:SP:84-2019`), and broken Excel formulas (`#REF!`, `#VALUE!`, `#N/A`). |
| **2. CAD Cross-Section & Corridor Audit** | `i. Extraction`, `iii. Schedule Validation` | Parses vector CAD sheets (`NH 753B TCS.pdf`) for mm widths & pavement layers with bounding-box overlays; validates `56,230 m` continuity (`116+670`–`172+900`), `Schedule B` widths, and `Lane Configuration` parity. |
| **3. Technical Schedule & Structure Parity** | `iii. Schedule Validation` | Reconciles structure counts across `Schedule B §7.7`, `PATSC PPT`, and live `Cost Estimate` BOQ tabs while isolating stale unlinked Excel tabs. |
| **4. Geometric Design Validation (IRC)** | `ii. Technical Validation` | Evaluates horizontal radii, vertical `K`-values (SSD/ISD/HSD), and gradients in `Curve Reports.xlsx` deterministically against a declarative `rules/irc_sp84_2019.json` rulebook and `Schedule B §2.1`. |
| **5. Cost, Land & Forest Reconciliation** | `iv. Consistency`, `v. Observations` | Reconciles Reserved/Protected Forest areas, district-wise LA breakdowns, Civil/Project costs (`Draft DPR` vs `RECAP (HAM)` vs `PATSC PPT`), and RECAP arithmetic. |

---

## 4. Technology Stack & Intended Application in NHAI
* **Tech Stack (100% On-Premise & CPU-First):** Python 3, `PyMuPDF` (PDF & vector CAD extraction + bounding-box PNG rendering), `OpenPyXL` (BOQ & formula inspection + `.xlsx` export), XML (`PPTX`), `SQLite` (`dpr_audit.db`), `FastAPI` + `Uvicorn`, and an offline glassmorphic HTML5/CSS3/ES6 Appraisal Workbench UI with interactive Chainage Scrubber, 6-Node DAG, Split-Screen Evidence Comparator, Reconciliation Matrices, and CAD Gallery.
* **Intended Application:** Pre-PATSC automated DPR screening within 20 seconds, standardized officer triage with 1-click **`NHAI_Observation_Memo.xlsx`** export, and strict on-premise deployment inside NHAI/NIC infrastructure.

---

## 5. Next Steps & Enterprise Roadmap
1. **Formal Rulebook Consistency Verification (Lean / Z3):** Apply formal verification using SMT/theorem-proving (`Lean` / `Z3`) to the digitized IRC/MoRTH/NHAI rule library itself—mathematically guaranteeing that newly digitized NHAI circulars never introduce logical contradictions or blind spots against existing IRC clauses.
2. **Scanned-Document Routing, Image Processing & Specialized VLMs:** Add automated page-level routing that detects rasterized/scanned annexures or legacy GADs and routes them through image pre-processing (deskewing, denoising, adaptive thresholding, region tiling) into specialized on-premise open-weight VLMs for high-accuracy extraction.
3. **Long-Document Multi-Page Table Stitching & Grounded Q&A:** Extend extraction with `Triage → Stitch → Windowed Extract` across 4–15 page `Schedule B` continuation tables and hierarchy-aware chunking (`Chapter → Section → Paragraph`) with hybrid BM25 + vector search for a strictly citation-only Q&A drawer.
4. **Full-Corridor Drawings, Statistical Cost Outliers & `R1 → R2` Diffing:** Expand CV extraction to Bridge GADs, `Plan & Profile` (`356 MB`), and `Road Furniture` (`280 MB`) with GIS/KMZ overlay, normative cost/km outlier screening, and automated revision-to-revision closure tracking.
