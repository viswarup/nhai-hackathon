# NHAI DPR Appraisal Workbench (`nhai-dpr-inspector`)

Automated, evidence-grounded Detailed Project Report (DPR) review and validation workbench built for **NHAI Innovation Hackathon 8.0** by **Grokking** ([grokking.in](https://www.grokking.in/) — Co-Founders: **Viswarup Misra** & **Viswapriya Misra**).

Built on foundational on-premise Document Intelligence and Computer Vision pipelines currently being piloted with Indian PSUs and manufacturing clients for complex engineering diagrams, tender evaluations, and long-document understanding with interactive source traceability.

---

## Included Deliverables (Ready for Appraisal)

| Deliverable | File in Package |
| :--- | :--- |
| **1. Concept Note** | `submission/01_Concept_Note.pdf` (`docs/CONCEPT_NOTE.md`) |
| **2. Sample Discrepancy Outputs** | `submission/03_Sample_Discrepancy_Outputs.pdf` & `submission/03_Sample_Discrepancy_Memo.xlsx` |
| **3. Technical Documentation** | `submission/04_Technical_Documentation.pdf` (`docs/TECHNICAL_DOCS.md`) |
| **4. Prototype Source Code** | `run.py`, `backend/`, `frontend/dist/`, `rules/irc_sp84_2019.json` |

---

## Key Capabilities (NHAI Problem Statement Areas i–v)

| Hackathon Area | Implemented Capability |
| :--- | :--- |
| **i. Automated Extraction** | Extracts schedules, narrative summaries, BOQ/Cost Excel workbooks (`74` sheets), curve geometry (`230` curves), PPTX slides (`39` slides), and native vector CAD cross-sections (`19` sheets) with exact bounding boxes & annotated PNG crops. |
| **ii. Technical Validation** | Validates horizontal curve radii, vertical `K`-values (SSD/ISD/HSD), and gradients deterministically against `rules/irc_sp84_2019.json` and `Schedule B` design commitments. |
| **iii. Schedule Validation** | Reconciles `Schedule B` (§1.1–§2.10, §7.7) and `Schedule D` against `TCS Schedule`, `NH 753B TCS` CAD drawings, `PATSC PPT`, and `Cost Estimate` live BOQ tabs. |
| **iv. Completeness & Consistency** | Checks `56.23 km` corridor continuity (`116+670`–`172+900`), cross-checks Forest/Land/Cost/Structure totals, detects foreign-project copy-paste contamination, and flags `#REF!`/`#VALUE!`/`#N/A` errors. |
| **v. Review Observations** | Emits severity-tagged observations (`Critical / Major / Minor / Advisory`), traces 6-node DAG blast radius, supports SQLite officer triage (`Confirm / Dismiss / Remark`), and exports `NHAI_Observation_Memo.xlsx`. |

---

## Quick Start: How to Download, Unzip & Run (100% Local, CPU-Only)

### Prerequisites
* **Python 3.10+** (works on macOS, Linux, Windows — no GPU, no Docker, no Node.js, and no external API keys required)

### Step 1 — Unzip & Install Dependencies
```bash
unzip nhai-dpr-inspector-submission.zip
cd nhai-dpr-inspector

# Recommended: create a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # On Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### Step 2A — Run Live Audit on the NHAI Sample DPR Folder
*(Raw NHAI DPR files are excluded from this package per Hackathon Terms & Notes. Point `--data-dir` to your local copy of the NH-753B sample folder.)*

```bash
python3 run.py --data-dir "/path/to/NH753B Sagbara Netrang"
```
This runs extraction and all 5 validation suites (~20s on CPU), writes `data/dpr_audit.db`, `data/audit_bundle.json`, and annotated `data/evidence/*.png` crops, and automatically opens the Workbench UI in your browser (`http://127.0.0.1:8000` or next free port).

### Step 2B — Or Launch Instant Demo Mode (No DPR Files Needed)
```bash
python3 run.py --demo
```

### Useful CLI Options
* `--port 8080`: Choose a specific port (also auto-falls back if busy).
* `--audit-only`: Run the extraction/audit pipeline and write `data/` outputs without launching the web server.
* `--serve-only`: Re-open the UI instantly using existing `data/` outputs without re-scanning PDFs/Excel.
* `--no-browser`: Start server without auto-opening a browser tab.

---

## Repository Layout

```text
nhai-dpr-inspector/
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
├── demo_data/synthetic_bundle.json # Synthetic demo bundle for --demo mode
├── docs/                           # Markdown architecture, spec & concept note
└── submission/                     # Upload-ready PDFs & Excel Observation Memo
```
