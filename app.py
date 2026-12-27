#!/usr/bin/env python3
"""Local web uploader: drop past-paper PDFs (+ optional syllabus / papers.json), run the pipeline,
download charts and PDFs.

    uvicorn app:app --port 8000      # then open http://127.0.0.1:8000
"""
from __future__ import annotations

import json
import shutil
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from src import extract, pipeline

ROOT = Path(__file__).resolve().parent
JOBS_DIR = ROOT / "output" / "jobs"
CONFIGS = {p.name: p for p in sorted((ROOT / "config").glob("*.json"))}
app = FastAPI(title="Exam Prep Engine")
JOBS: dict[str, dict] = {}


def _safe(name: str) -> str:
    return Path(name).name.replace(" ", "_")


def _worker(job_id: str, syllabus: Path, v2: bool = True):
    job = JOBS[job_id]
    jd = JOBS_DIR / job_id
    log = lambda msg: job["log"].append(str(msg))
    try:
        res = pipeline.run(jd / "input", syllabus, jd / "out", log=log, v2=v2, legacy=not v2)
        job["files"] = {k: Path(v).name if "chart" not in k else f"charts/{Path(v).name}" for k, v in res["files"].items()}
        job["top"] = [{k: t[k] for k in ("topic", "probability", "expected_marks_next")} for t in res["results"]["topics"][:10]]
        job["status"] = "done"
    except Exception as exc:  # surface the error to the page
        job["status"] = "error"
        log(f"ERROR: {exc}")


@app.get("/", response_class=HTMLResponse)
def index():
    return (ROOT / "web" / "index.html").read_text()


@app.get("/api/configs")
def configs():
    return sorted(CONFIGS)


@app.post("/api/run")
async def run(papers: list[UploadFile] = File(...), syllabus: UploadFile | None = File(None),
              papers_meta: UploadFile | None = File(None), config_name: str = Form("sample_syllabus.json"), v2: bool = Form(True)):
    job_id = uuid.uuid4().hex[:10]
    jd = JOBS_DIR / job_id
    (jd / "input").mkdir(parents=True)
    n = 0
    for f in papers:
        if f.filename and Path(f.filename).suffix.lower() in (extract.SUPPORTED_EXTS if v2 else {".pdf"}):
            (jd / "input" / _safe(f.filename)).write_bytes(await f.read())
            n += 1
    if not n:
        shutil.rmtree(jd)
        raise HTTPException(400, "Upload at least one supported file")
    if papers_meta and papers_meta.filename:
        json.loads(meta := await papers_meta.read())
        (jd / "input" / "papers.json").write_bytes(meta)
    if syllabus and syllabus.filename:
        data = await syllabus.read()
        json.loads(data)
        syl = jd / "syllabus.json"
        syl.write_bytes(data)
    else:
        if config_name not in CONFIGS:
            raise HTTPException(400, "Unknown config")
        syl = CONFIGS[config_name]
    JOBS[job_id] = {"status": "running", "log": [f"Received {n} PDF(s)"], "files": {}, "top": []}
    threading.Thread(target=_worker, args=(job_id, syl, v2), daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def status(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "No such job")
    return JOBS[job_id]


@app.get("/api/jobs/{job_id}/files/{path:path}")
def download(job_id: str, path: str):
    base = (JOBS_DIR / job_id / "out").resolve()
    f = (base / path).resolve()
    if job_id not in JOBS or base not in f.parents or not f.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(f, filename=f.name)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
