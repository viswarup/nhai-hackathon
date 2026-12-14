from __future__ import annotations

import argparse
import os
import shutil
import socket
import threading
import webbrowser
import uvicorn

from backend.pipeline import run_pipeline
from backend.server import create_app


def _find_free_port(preferred: int) -> int:
    for p in [preferred, *range(preferred + 1, preferred + 20)]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return preferred


def main() -> None:
    parser = argparse.ArgumentParser(description="NHAI DPR Appraisal Workbench — Automated DPR Review & Validation")
    parser.add_argument(
        "--data-dir",
        type=str,
        default=None,
        help="Path to the DPR folder (e.g. '/path/to/NH753B Sagbara Netrang'). Defaults to ./sample_data or parent directory if DPR files exist.",
    )
    parser.add_argument("--demo", action="store_true", help="Launch UI using bundled synthetic demo dataset (no DPR files required).")
    parser.add_argument("--port", type=int, default=8000, help="Port for local Appraisal Workbench UI.")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open web browser.")
    parser.add_argument("--audit-only", action="store_true", help="Run extraction & validation pipeline and exit without starting server.")
    parser.add_argument("--serve-only", action="store_true", help="Skip re-running extraction and serve existing data/ immediately.")
    args = parser.parse_args()

    repo_root = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.join(repo_root, "data")
    rules_path = os.path.join(repo_root, "rules", "irc_sp84_2019.json")
    frontend_dist = os.path.join(repo_root, "frontend", "dist")

    if args.serve_only and os.path.exists(os.path.join(out_dir, "audit_bundle.json")):
        print("[NHAI DPR Inspector] Serving existing audit results from ./data")
    elif args.demo:
        os.makedirs(out_dir, exist_ok=True)
        demo_json = os.path.join(repo_root, "demo_data", "synthetic_bundle.json")
        shutil.copy(demo_json, os.path.join(out_dir, "audit_bundle.json"))
        demo_ev_src = os.path.join(repo_root, "demo_data", "evidence")
        demo_ev_dst = os.path.join(out_dir, "evidence")
        if os.path.isdir(demo_ev_src):
            os.makedirs(demo_ev_dst, exist_ok=True)
            for fn in os.listdir(demo_ev_src):
                shutil.copy(os.path.join(demo_ev_src, fn), os.path.join(demo_ev_dst, fn))
        from backend.storage import init_db
        init_db(os.path.join(out_dir, "dpr_audit.db"))
        print("[NHAI DPR Inspector] Loaded synthetic demo bundle.")
    else:
        data_dir = args.data_dir
        if not data_dir:
            sample_dir = os.path.join(repo_root, "sample_data")
            parent_dir = os.path.dirname(repo_root)
            if os.path.isdir(sample_dir) and any(os.scandir(sample_dir)):
                data_dir = sample_dir
            else:
                data_dir = parent_dir

        print(f"[NHAI DPR Inspector] Running automated extraction & 5-suite audit on: {data_dir}")
        bundle = run_pipeline(data_dir, out_dir, rules_path)
        s = bundle["summary"]
        print(
            f"[NHAI DPR Inspector] Completed in {bundle['project']['audit_runtime_sec']}s | "
            f"Observations: {s['total_observations']} "
            f"(Critical={s['by_severity']['Critical']}, Major={s['by_severity']['Major']}, "
            f"Minor={s['by_severity']['Minor']}, Advisory={s['by_severity']['Advisory']}) | "
            f"CAD Sheets={s['cad_sheets_parsed']} | Curves Checked={s['curves_checked']}"
        )

    if args.audit_only:
        return

    port = _find_free_port(args.port)
    if port != args.port:
        print(f"[NHAI DPR Inspector] Port {args.port} is busy; using free port {port} instead.")

    url = f"http://127.0.0.1:{port}"
    print(f"[NHAI DPR Inspector] Starting Appraisal Workbench at {url}")
    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    app = create_app(out_dir, frontend_dist)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
