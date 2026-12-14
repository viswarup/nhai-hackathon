from __future__ import annotations

import html
import json
import os
import re
import sys

import fitz

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from backend.storage import export_observation_memo_xlsx, get_reviews_map


BASE_CSS = """
body { font-family: Helvetica, Arial, sans-serif; font-size: 9.5pt; color: #111827; line-height: 1.45; }
h1 { font-size: 16pt; color: #0F172A; border-bottom: 2px solid #2563EB; padding-bottom: 4pt; margin-bottom: 8pt; }
h2 { font-size: 12pt; color: #1E40AF; margin-top: 12pt; margin-bottom: 4pt; }
h3 { font-size: 10.5pt; color: #374151; margin-top: 8pt; margin-bottom: 3pt; }
p { margin: 4pt 0; }
ul, ol { margin: 4pt 0 6pt 14pt; padding: 0; }
li { margin-bottom: 2.5pt; }
code, pre { font-family: Courier, monospace; font-size: 8pt; background-color: #F3F4F6; }
pre { padding: 6pt; border: 1px solid #E5E7EB; white-space: pre-wrap; }
table { width: 100%; border-collapse: collapse; margin: 6pt 0 10pt 0; font-size: 8.5pt; }
th { background-color: #1E3A8A; color: #FFFFFF; font-weight: bold; text-align: left; padding: 4pt 6pt; border: 1px solid #CBD5E1; }
td { padding: 4pt 6pt; border: 1px solid #CBD5E1; vertical-align: top; }
.badge-Critical { background-color: #FEE2E2; color: #991B1B; font-weight: bold; padding: 1pt 5pt; }
.badge-Major { background-color: #FEF3C7; color: #92400E; font-weight: bold; padding: 1pt 5pt; }
.badge-Minor { background-color: #DBEAFE; color: #1E40AF; font-weight: bold; padding: 1pt 5pt; }
.badge-Advisory { background-color: #D1FAE5; color: #065F46; font-weight: bold; padding: 1pt 5pt; }
.obs-box { border: 1px solid #CBD5E1; padding: 7pt; margin-bottom: 8pt; background-color: #FAFAFA; }
.ev-img { width: 225pt; border: 1px solid #94A3B8; margin-top: 4pt; }
.kpi-bar { background-color: #EFF6FF; border: 1px solid #BFDBFE; padding: 7pt; margin-bottom: 10pt; font-size: 9pt; }
"""


def _render_html_to_pdf(html_body: str, out_pdf: str, archive_dir: str | None = None) -> int:
    full_html = f"<!doctype html><html><head><style>{BASE_CSS}</style></head><body>{html_body}</body></html>"
    story = fitz.Story(html=full_html, archive=fitz.Archive(archive_dir) if archive_dir else None)
    tmp_pdf = out_pdf + ".tmp.pdf"
    writer = fitz.DocumentWriter(tmp_pdf)
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (36, 36, -36, -36)
    more = True
    pages = 0
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev, None)
        writer.end_page()
        pages += 1
    writer.close()

    doc = fitz.open(tmp_pdf)
    doc.save(out_pdf, garbage=4, deflate=True, clean=True)
    doc.close()
    os.remove(tmp_pdf)
    return pages


def _md_to_html(md_text: str) -> str:
    lines = md_text.splitlines()
    out: list[str] = []
    in_code = False
    in_ul = False
    in_ol = False
    in_table = False
    table_rows: list[list[str]] = []

    def close_lists():
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    def flush_table():
        nonlocal in_table, table_rows
        if not in_table:
            return
        out.append("<table><thead><tr>")
        for h in table_rows[0]:
            out.append(f"<th>{_inline(h)}</th>")
        out.append("</tr></thead><tbody>")
        for r in table_rows[2:]:
            out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>")
        out.append("</tbody></table>")
        in_table = False
        table_rows = []

    def _inline(s: str) -> str:
        s = html.escape(s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
        return s

    for raw in lines:
        s = raw.rstrip()
        if s.startswith("```"):
            close_lists()
            flush_table()
            if in_code:
                out.append("</pre>")
                in_code = False
            else:
                out.append("<pre>")
                in_code = True
            continue
        if in_code:
            out.append(html.escape(s))
            continue

        if s.startswith("|") and "|" in s[1:]:
            close_lists()
            cells = [c.strip() for c in s.strip("|").split("|")]
            table_rows.append(cells)
            in_table = True
            continue
        else:
            flush_table()

        if not s.strip() or s.strip() == "---":
            close_lists()
            continue

        if s.startswith("# "):
            close_lists()
            out.append(f"<h1>{_inline(s[2:])}</h1>")
        elif s.startswith("## "):
            close_lists()
            out.append(f"<h2>{_inline(s[3:])}</h2>")
        elif s.startswith("### "):
            close_lists()
            out.append(f"<h3>{_inline(s[4:])}</h3>")
        elif re.match(r"^\s*[\*\-]\s+", s):
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{_inline(re.sub(r'^\s*[\*\-]\s+', '', s))}</li>")
        elif re.match(r"^\s*\d+\.\s+", s):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{_inline(re.sub(r'^\s*\d+\.\s+', '', s))}</li>")
        else:
            close_lists()
            out.append(f"<p>{_inline(s)}</p>")

    close_lists()
    flush_table()
    return "\n".join(out)


def build_sample_outputs_pdf(bundle: dict, out_pdf: str, data_dir: str) -> int:
    proj = bundle["project"]
    summ = bundle["summary"]
    parts = [
        "<h1>NHAI Innovation Hackathon 8.0 — Sample Discrepancy Outputs</h1>",
        f"<div class='kpi-bar'><strong>Project:</strong> {html.escape(proj['name'])} | "
        f"<strong>Length:</strong> {proj['length_km']} km ({proj['design_chainage']}) | "
        f"<strong>Cost (HAM):</strong> Rs. {proj['total_project_cost_cr']} Cr<br/>"
        f"<strong>Audit Summary:</strong> {summ['total_observations']} Observations "
        f"(Critical: {summ['by_severity']['Critical']}, Major: {summ['by_severity']['Major']}, "
        f"Minor: {summ['by_severity']['Minor']}, Advisory: {summ['by_severity']['Advisory']}) | "
        f"<strong>CAD Sheets Parsed:</strong> {summ['cad_sheets_parsed']} | "
        f"<strong>Curves Audited:</strong> {summ['curves_checked']} | "
        f"<strong>Runtime:</strong> {proj['audit_runtime_sec']}s</div>",
    ]

    # Reconciliation Matrices
    parts.append("<h2>1. Cross-Document Reconciliation Matrices</h2>")
    parts.append("<h3>1.1 Structure Count Parity</h3><table><thead><tr><th>Structure</th><th>Schedule B</th><th>PATSC PPT</th><th>Cost Estimate (Live)</th><th>Status</th></tr></thead><tbody>")
    for r in bundle["matrices"]["structures"]["rows"]:
        parts.append(
            f"<tr><td>{html.escape(r['structure_type'])}</td>"
            f"<td>{html.escape(str(r['schedule_b'] or '-'))}</td>"
            f"<td>{html.escape(str(r['patsc_ppt'] or '-'))}</td>"
            f"<td>{html.escape(str(r['cost_estimate'] or '-'))}</td>"
            f"<td><strong>{html.escape(r['status'])}</strong></td></tr>"
        )
    parts.append("</tbody></table>")

    parts.append("<h3>1.2 Cost &amp; Forest Area Parity</h3><table><thead><tr><th>Metric</th><th>Cost Estimate R4</th><th>PATSC PPT</th><th>Draft DPR</th><th>Status</th></tr></thead><tbody>")
    for r in bundle["matrices"]["cost_land"]["rows"]:
        parts.append(
            f"<tr><td>{html.escape(r['metric'])}</td>"
            f"<td>{html.escape(str(r['cost_estimate'] or '-'))}</td>"
            f"<td>{html.escape(str(r['patsc_ppt'] or '-'))}</td>"
            f"<td>{html.escape(str(r['draft_dpr'] or '-'))}</td>"
            f"<td><strong>{html.escape(r['status'])}</strong></td></tr>"
        )
    parts.append("</tbody></table>")

    # Observations with evidence
    parts.append("<h2>2. Detected Discrepancies &amp; Supporting Evidence</h2>")
    for idx, o in enumerate(bundle["observations"], start=1):
        sev = html.escape(o["severity"])
        parts.append(f"<div class='obs-box'>")
        parts.append(
            f"<p><span class='badge-{sev}'>{sev}</span> "
            f"<strong>{idx}. [{html.escape(o['obs_id'])}] {html.escape(o['title'])}</strong></p>"
        )
        parts.append(
            f"<p><strong>DAG Node:</strong> {html.escape(o['dag_node'])} | "
            f"<strong>Chainage:</strong> {html.escape(o.get('chainage_label', 'Project-Wide'))} | "
            f"<strong>Rule:</strong> {html.escape(o['rule_ref'])}</p>"
        )
        parts.append(f"<p>{html.escape(o['description'])}</p>")
        parts.append(f"<p><strong>Suggested Action:</strong> {html.escape(o['suggested_action'])}</p>")

        for lbl, src in [("Source A", o.get("source_a")), ("Source B", o.get("source_b"))]:
            if not src:
                continue
            loc = ", ".join(f"{k}={v}" for k, v in (src.get("location") or {}).items() if v is not None)
            parts.append(
                f"<p><strong>{lbl}:</strong> <code>{html.escape(src['file_name'])}</code> "
                f"({html.escape(loc)}) — {html.escape(src.get('raw_text', '')[:260])}</p>"
            )
            if src.get("evidence_img") and os.path.exists(os.path.join(data_dir, src["evidence_img"])):
                parts.append(f"<p><img class='ev-img' src='{html.escape(src['evidence_img'])}'/></p>")
        parts.append("</div>")

    return _render_html_to_pdf("\n".join(parts), out_pdf, archive_dir=data_dir)


def main() -> None:
    sub_dir = os.path.join(REPO_ROOT, "submission")
    data_dir = os.path.join(REPO_ROOT, "data")
    os.makedirs(sub_dir, exist_ok=True)

    # 1. Concept Note PDF
    cn_md = open(os.path.join(REPO_ROOT, "docs", "CONCEPT_NOTE.md"), encoding="utf-8").read()
    p1 = _render_html_to_pdf(_md_to_html(cn_md), os.path.join(sub_dir, "01_Concept_Note.pdf"))

    # 2. Sample Discrepancy Outputs (PDF + XLSX)
    bundle = json.load(open(os.path.join(data_dir, "audit_bundle.json"), encoding="utf-8"))
    p3 = build_sample_outputs_pdf(bundle, os.path.join(sub_dir, "03_Sample_Discrepancy_Outputs.pdf"), data_dir)
    reviews = get_reviews_map(os.path.join(data_dir, "dpr_audit.db"))
    export_observation_memo_xlsx(bundle, reviews, os.path.join(sub_dir, "03_Sample_Discrepancy_Memo.xlsx"))

    # 3. Technical Documentation PDF
    td_md = open(os.path.join(REPO_ROOT, "docs", "TECHNICAL_DOCS.md"), encoding="utf-8").read()
    p4 = _render_html_to_pdf(_md_to_html(td_md), os.path.join(sub_dir, "04_Technical_Documentation.pdf"))

    print(f"Generated submission pack in {sub_dir}:")
    print(f"  01_Concept_Note.pdf ({p1} pages)")
    print(f"  03_Sample_Discrepancy_Outputs.pdf ({p3} pages)")
    print(f"  03_Sample_Discrepancy_Memo.xlsx")
    print(f"  04_Technical_Documentation.pdf ({p4} pages)")


if __name__ == "__main__":
    main()
