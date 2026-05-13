"""FastAPI web app: upload a zipped SaaS project, get a launch readiness report."""

from __future__ import annotations

import json
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.card_renderer import render_card_from_report
from backend.pdf_renderer import markdown_to_pdf_bytes

import json

from backend.job_runner import (
    get_job,
    init_persistence,
    list_jobs,
    submit_comparison,
    submit_fix_generation,
    submit_zip_review,
)
from backend.prompts import MODES

load_dotenv(override=True)

ROOT = Path(__file__).parent
WEB_DIR = ROOT / "web"
REPORTS_DIR = ROOT / "reports"
JOBS_DIR = REPORTS_DIR / ".jobs"
REPORTS_DIR.mkdir(exist_ok=True)

init_persistence(JOBS_DIR)

app = FastAPI(title="SaaS Roast Agent", version="0.3.0")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((WEB_DIR / "index.html").read_text(encoding="utf-8"))


@app.get("/api/modes")
def get_modes() -> dict:
    return {"modes": sorted(MODES)}


@app.post("/api/reviews")
async def create_review(
    project: UploadFile,
    mode: str = Form("strict"),
    tech_stack: str = Form(""),
    database: str = Form(""),
    tenancy: str = Form(""),
    context: str = Form(""),
    multi_agent: str = Form(""),
) -> JSONResponse:
    if mode not in MODES:
        raise HTTPException(status_code=400, detail=f"Unknown mode: {mode}")

    filename = project.filename or "upload.zip"
    if not filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Upload must be a .zip file.")

    contents = await project.read()
    try:
        job = submit_zip_review(
            zip_bytes=contents,
            original_filename=filename,
            mode=mode,
            user_context={
                "tech_stack": tech_stack,
                "database": database,
                "tenancy": tenancy,
                "business": context,
            },
            output_dir=REPORTS_DIR,
            multi_agent=multi_agent.lower() in {"1", "true", "on", "yes"},
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return JSONResponse({"job_id": job.id})


@app.get("/api/reviews")
def get_reviews() -> dict:
    return {"jobs": [j.public_dict() for j in list_jobs()]}


@app.get("/api/reviews/{job_id}")
def get_review_status(job_id: str) -> dict:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.public_dict()


@app.get("/api/reviews/{job_id}/report.md", response_class=PlainTextResponse)
def get_review_markdown(job_id: str) -> PlainTextResponse:
    job = get_job(job_id)
    if job is None or job.markdown is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    return PlainTextResponse(job.markdown, media_type="text/markdown; charset=utf-8")


@app.get("/api/reviews/{job_id}/report.json")
def get_review_json(job_id: str) -> JSONResponse:
    job = get_job(job_id)
    if job is None or job.report is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    return JSONResponse(job.report)


@app.get("/api/reviews/{job_id}/download")
def download_review_markdown(job_id: str) -> PlainTextResponse:
    job = get_job(job_id)
    if job is None or job.markdown is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    return PlainTextResponse(
        job.markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{job.project_name}_{job.mode}.md"'},
    )


@app.get("/api/reviews/{job_id}/card.png")
def download_score_card(job_id: str):
    job = get_job(job_id)
    if job is None or job.report is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    try:
        png_bytes = render_card_from_report(
            job.report,
            project_name=job.project_name,
            mode=job.mode,
            multi_agent=job.multi_agent,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Score card generation failed: {e}") from e
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{job.project_name}_{job.mode}_card.png"'},
    )


@app.get("/api/reviews/{job_id}/report.pdf")
def download_review_pdf(job_id: str):
    job = get_job(job_id)
    if job is None or job.markdown is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    try:
        pdf_bytes = markdown_to_pdf_bytes(job.markdown)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {e}") from e
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{job.project_name}_{job.mode}.pdf"'},
    )


@app.get("/api/reviews/{job_id}/comparison.pdf")
def download_comparison_pdf(job_id: str):
    job = get_job(job_id)
    if job is None or job.comparison_md is None:
        raise HTTPException(status_code=404, detail="Comparison not ready")
    try:
        pdf_bytes = markdown_to_pdf_bytes(job.comparison_md)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {e}") from e
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{job.project_name}_{job.mode}_comparison.pdf"'},
    )


@app.post("/api/reviews/{job_id}/fixes")
def start_fix_generation(job_id: str) -> JSONResponse:
    try:
        job = submit_fix_generation(job_id, REPORTS_DIR)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return JSONResponse({"job_id": job.id, "fix_status": job.fix_status})


@app.get("/api/reviews/{job_id}/fixes/download")
def download_fix_zip(job_id: str):
    job = get_job(job_id)
    if job is None or job.fix_zip_path is None:
        raise HTTPException(status_code=404, detail="Fix pack not ready")
    from fastapi.responses import FileResponse
    return FileResponse(
        path=str(job.fix_zip_path),
        media_type="application/zip",
        filename=f"{job.project_name}_{job.mode}_fixes.zip",
    )


@app.post("/api/reviews/{job_id}/compare")
async def start_comparison(job_id: str, previous: UploadFile) -> JSONResponse:
    raw = await previous.read()
    try:
        previous_report = json.loads(raw)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Previous report is not valid JSON: {e}") from e
    if not isinstance(previous_report, dict) or "overall_score" not in previous_report:
        raise HTTPException(
            status_code=400,
            detail="Previous report JSON is missing required fields (need overall_score, category_scores, critical_issues).",
        )

    try:
        job = submit_comparison(job_id, previous_report, REPORTS_DIR)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return JSONResponse({"job_id": job.id, "compare_status": job.compare_status})


@app.get("/api/reviews/{job_id}/comparison.md", response_class=PlainTextResponse)
def get_comparison_markdown(job_id: str) -> PlainTextResponse:
    job = get_job(job_id)
    if job is None or job.comparison_md is None:
        raise HTTPException(status_code=404, detail="Comparison not ready")
    return PlainTextResponse(job.comparison_md, media_type="text/markdown; charset=utf-8")


@app.get("/api/reviews/{job_id}/comparison.json")
def get_comparison_json(job_id: str) -> JSONResponse:
    job = get_job(job_id)
    if job is None or job.comparison is None:
        raise HTTPException(status_code=404, detail="Comparison not ready")
    return JSONResponse(job.comparison)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web_app:app", host="127.0.0.1", port=8000, reload=False)
