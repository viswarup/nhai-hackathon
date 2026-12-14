from __future__ import annotations

import json
import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.storage import get_reviews_map, upsert_review, export_observation_memo_xlsx


class ReviewUpdate(BaseModel):
    status: str  # Pending | Confirmed | Dismissed
    remark: str = ""
    reviewed_by: str = "PATSC Reviewing Officer"


def create_app(data_out_dir: str, frontend_dist_dir: str) -> FastAPI:
    app = FastAPI(title="NHAI DPR Appraisal Workbench API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    bundle_path = os.path.join(data_out_dir, "audit_bundle.json")
    db_path = os.path.join(data_out_dir, "dpr_audit.db")
    evidence_dir = os.path.join(data_out_dir, "evidence")

    def _load_bundle() -> dict:
        with open(bundle_path, "r", encoding="utf-8") as f:
            return json.load(f)

    @app.get("/api/audit")
    def get_audit():
        bundle = _load_bundle()
        reviews = get_reviews_map(db_path)
        for o in bundle.get("observations", []):
            o["review"] = reviews.get(o["obs_id"], {"status": "Pending", "remark": "", "reviewed_by": "PATSC Reviewing Officer"})
        return JSONResponse(bundle)

    @app.post("/api/review/{obs_id}")
    def update_review(obs_id: str, payload: ReviewUpdate):
        if payload.status not in ("Pending", "Confirmed", "Dismissed"):
            raise HTTPException(status_code=400, detail="Invalid status")
        res = upsert_review(db_path, obs_id, payload.status, payload.remark, payload.reviewed_by)
        return {"obs_id": obs_id, "review": res}

    @app.get("/api/export/xlsx")
    def export_xlsx(confirmed_only: bool = False):
        bundle = _load_bundle()
        reviews = get_reviews_map(db_path)
        out_xlsx = os.path.join(data_out_dir, "NHAI_Observation_Memo.xlsx")
        export_observation_memo_xlsx(bundle, reviews, out_xlsx, only_confirmed=confirmed_only)
        return FileResponse(
            out_xlsx,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename="NHAI_Observation_Memo.xlsx",
        )

    if os.path.isdir(evidence_dir):
        app.mount("/evidence", StaticFiles(directory=evidence_dir), name="evidence")

    if os.path.isdir(frontend_dist_dir):
        app.mount("/", StaticFiles(directory=frontend_dist_dir, html=True), name="frontend")

    return app
