# NHAI DPR Appraisal Workbench (`nhai-dpr-inspector`)

> **Automated, evidence-grounded review & cross-document validation for National Highway Detailed Project Reports (DPRs).**  
> Built for **NHAI Innovation Hackathon 8.0** · **100% On-Premise & CPU-Only** · **Zero Cloud APIs**

---

## 1. What Is This Repo About?

Before building or widening a National Highway, engineering consultants submit a **Detailed Project Report (DPR)** spanning hundreds of pages across PDF contracts (`Schedule B`, `Schedule D`), narrative reports, multi-tab Cost Estimates (`.xlsx`), geometric Curve Reports (`.xlsx`), executive presentations (`.pptx`), and CAD cross-section drawings.

Today, NHAI officers review these manually on a sample basis—meaning **copy-paste mistakes from old highways, broken Excel formulas (`#REF!`), IRC safety violations, and conflicting structure/forest counts** across documents often slip through until bidding or construction.

**NHAI DPR Appraisal Workbench** automates that review end-to-end:
* **Not a generic chatbot:** Every issue is verified deterministically or via explicit IRC rules and tied to **exact page/sheet/cell/bounding-box evidence**.
* **Officer-in-the-loop:** Built to assist—not replace—NHAI Reviewing Officers and PATSC Committees, ending in a 1-click **`NHAI_Observation_Memo.xlsx`** export.

---

## 2. How It Works (System Flow)

```text
  1. Multi-Modal Inputs          2. Canonical Units            3. 6-Node Dependency DAG        4. Appraisal Workbench
┌───────────────────────┐     ┌───────────────────────┐     ┌───────────────────────────┐     ┌──────────────────────────┐
│ • Schedule B / D (PDF)│     │ • Project KPIs        │     │ N1 Standards & Scope      │     │ • Interactive Corridor   │
│ • Draft DPR (PDF)     │ ──► │ • Corridor Segments   │ ──► │   └─► N2 Geometry (IRC)   │ ──► │   Scrubber & Click Pins  │
│ • Cost BOQ (XLSX)     │     │ • TCS Templates (CAD) │     │   └─► N3 Cross-Sections   │     │ • Split-Screen Evidence  │
│ • Curve Reports (XLSX)│     │ • Point Assets/Curves │     │   └─► N4 Structures       │     │ • Reconciliation Matrices│
│ • PATSC Deck (PPTX)   │     │                       │     │   └─► N5 BOQ & Cost       │     │ • Officer Triage + .xlsx │
│ • TCS CAD Drawings    │     │ (+ Provenance BBoxes) │     │   └─► N6 PATSC Appraisal  │     │   Observation Memo Export│
└───────────────────────┘     └───────────────────────┘     └───────────────────────────┘     └──────────────────────────┘
```

---

## 3. UI Tour & Visual Walkthrough

*(Screenshots captured from `--demo` mode using synthetic corridor data—zero proprietary NHAI DPR files are exposed publicly.)*

### A. Findings, Corridor Explorer & Split-Screen Evidence Inspector
![Appraisal Workbench Overview](docs/screenshots/01_workbench_overview.png)

**What you're looking at:**
1. **Topbar & Severity Chips:** Instant count of `Critical`, `Major`, `Minor`, and `Advisory` findings—click any pill to filter, or click **Export Memo (`.xlsx`)** to download a formal NHAI Observation Sheet.
2. **6-Node Dependency DAG (Top Left):** Shows engineering causality from Standards (`N1`) down to the PATSC Deck (`N6`). Red/amber nodes highlight both direct errors and downstream **blast-radius impact**.
3. **Interactive Corridor Explorer (Top Right):** Scrub the **chainage slider** across the highway (`Start → End`) or click any **colored TCS stretch**, **red discrepancy pin**, or **amber IRC geometry dot** to jump straight to findings at that kilometer.
4. **Split-Screen Evidence Comparator (Bottom Right):** Every observation opens **Source A vs. Source B side-by-side**—showing highlighted PDF/CAD bounding-box crops (with full-size zoom) next to structured Excel/PPTX comparison tables, plus **Confirm / Dismiss / Remark** controls saved in SQLite.

---

### B. Cross-Document Reconciliation Matrices
![Cross-Document Reconciliation Matrices](docs/screenshots/02_reconciliation_matrices.png)

**What you're looking at:**
During PATSC committee meetings, reviewers manually flip across 4–5 files to verify if counts and budgets match. This view builds those reconciliation tables automatically:
* **Structure Count Reconciliation:** Compares `Major/Minor Bridges`, `VUPs`, `LVUPs`, `PUPs`, and `Culverts` across `Schedule B`, `PATSC PPT`, and `Cost Estimate (Live BOQ)`, flagging mismatches in red.
* **Cost, Land & Forest Reconciliation:** Catches conflicting Civil Costs and Forest Diversion Areas (`Ha`) across Excel, PPTX, and Draft DPR.
* **TCS Corridor Length Reconciliation:** Verifies every meter of every Typical Cross Section (`TCS-1`, `TCS-7A`, etc.) matches between the `TCS Schedule PDF` and `Cost Estimate (Lane Configuration)`.

---

### C. CAD Cross-Section Gallery (Vector Drawing Extraction)
![CAD Cross-Section Gallery](docs/screenshots/03_cad_cross_sections.png)

**What you're looking at:**
* Parses native vector CAD cross-section sheets (`NH 753B TCS.pdf`) directly—extracting **TCS IDs**, **millimeter dimensions** (`7000 mm` carriageway, `1500 mm` paved shoulder), and **pavement crust thicknesses** (`BC`, `DBM`, `WMM`, `GSB`).
* Renders **annotated bounding-box overlays** on every sheet so officers can verify extracted CAD dimensions visually in one click against `Schedule B` specifications.

---

## 4. The 5 Validation Suites

| Audit Suite | NHAI Problem Area | What It Checks |
| :--- | :--- | :--- |
| **1. Document Hygiene & Contamination** | `iv. Completeness & Consistency` | Foreign project titles/headers, conflicting IRC editions (`IRC:SP:73-2018` 2-lane vs `IRC:SP:84-2019` 4-lane), and broken Excel formula cells (`#REF!`, `#VALUE!`, `#N/A`). |
| **2. Cross-Section (CAD) & Corridor Audit** | `i. Extraction`, `iii. Schedule Validation` | Continuous chainage partitioning (`56.23 km` with zero gaps/overlaps), CAD drawing dimensions vs `Schedule B`, and impossible width typos. |
| **3. Technical Schedule & Structure Parity** | `iii. Schedule Validation` | Cross-checks structure counts across `Schedule B §7.7`, `PATSC PPT`, and live `RECAP`-linked BOQ sheets (ignoring stale unlinked template tabs). |
| **4. Geometric Design Validation (IRC)** | `ii. Technical Validation` | Checks every horizontal curve (`R_min`), vertical curve (`K`-value for SSD/ISD/HSD), and gradient (`2.5%` / `3.3%`) against `rules/irc_sp84_2019.json` and `Schedule B §2.1`. |
| **5. Cost, Land & Forest Audit** | `iv. Consistency`, `v. Observations` | Reconciles Forest Ha, Land Acquisition district totals, Civil/Project costs (`HAM`/`EPC`), and RECAP sub-estimate arithmetic. |

---

## 5. Quick Start (Run Locally in 60 Seconds)

**Prerequisites:** Python 3.10+ *(no GPU, no Node.js, no Docker, and no cloud API keys required)*.

### Option A — Instant Synthetic Demo (No DPR Files Needed)
```bash
git clone https://github.com/viswarup/nhai-hackathon.git
cd nhai-hackathon

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python3 run.py --demo
```
Opens **`http://127.0.0.1:8000`** (or next free port) automatically with synthetic sample data and evidence crops.

### Option B — Run Live Audit on an NHAI Sample DPR Folder
*(Per NHAI Hackathon Terms & Notes, raw sample DPR files are not hosted in this public repository.)*

```bash
python3 run.py --data-dir "/path/to/NH753B Sagbara Netrang"
```
* Parses all 7 core files in ~20 seconds on CPU, populates SQLite (`data/dpr_audit.db`) + annotated PNGs (`data/evidence/`), and opens the live Workbench UI.
* **Useful flags:** `--port 8080` · `--serve-only` (re-open UI immediately without re-scanning) · `--audit-only` · `--no-browser`.

---

## 6. Repository Structure & Documentation

```text
├── run.py                          # Single-command CLI + FastAPI launcher
├── requirements.txt                # pymupdf, openpyxl, fastapi, uvicorn, pydantic
├── rules/
│   └── irc_sp84_2019.json          # Declarative, clause-cited IRC & Schedule B rules
├── backend/
│   ├── models.py                   # Chainage normalizer, Canonical Units, Provenance, DAG
│   ├── pipeline.py                 # 6-node DAG orchestrator
│   ├── storage.py                  # SQLite persistence + NHAI Observation Memo (.xlsx) exporter
│   ├── server.py                   # FastAPI API + static UI + evidence serving
│   ├── extractors/                 # pdf_extractor, tcs_cad_extractor, xlsx_extractor, pptx_extractor
│   └── validators/                 # hygiene, tcs_audit, structures, geometry_irc, cost_land
├── frontend/dist/                  # Zero-dependency offline Appraisal Workbench UI
├── demo_data/                      # Synthetic demo bundle & sample PNGs for --demo mode
├── scripts/                        # Submission PDF/Excel pack generator
└── docs/
    ├── CONCEPT_NOTE.md             # Full Concept Note & Team Bio
    ├── TECHNICAL_DOCS.md           # Architecture, Accuracy Benchmark & Phase-2 Roadmap
    ├── DESIGN_SPEC.md              # Engineering Design Spec & Mermaid Diagrams
    └── screenshots/                # UI screenshots used in this README
```

---

## 7. Team, Experience & Roadmap

Developed by **Grokking** ([grokking.in](https://www.grokking.in/)):
* **Viswarup Misra** — Co-Founder *(IIT alumnus, MS US, ex-Amazon Data Scientist)* — AI research, extraction & evaluation pipelines.
* **Viswapriya Misra** — Co-Founder *(MS Data Science NJIT, ex-NIH)* — Product & enterprise workflow architecture.

Built on on-premise Document Intelligence & Computer Vision pipelines currently being **piloted with Indian PSUs and manufacturing clients** for complex engineering diagrams, multi-document tender evaluation, and long-document understanding with **one-click bounding-box traceability** and **air-gapped on-premise security**.

**Next Steps (Phase-2 Roadmap):** Formal rulebook consistency verification (`Lean` / `Z3`), scanned-document routing with image pre-processing & specialized on-premise VLMs, multi-page table stitching (`Triage → Stitch → Windowed Extract`), and `R1 → R2` multi-revision diffing (see [docs/TECHNICAL_DOCS.md](docs/TECHNICAL_DOCS.md)).
