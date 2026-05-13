"""Runs reviews as background jobs with in-memory state + on-disk persistence."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
from uuid import uuid4

from .claude_client import run_review
from .comparator import run_comparison
from .diff_renderer import render_comparison_markdown, write_comparison
from .file_reader import build_bundle
from .fix_generator import run_fix_generation
from .fix_writer import write_fix_pack
from .multi_agent_runner import run_multi_agent_review
from .report_generator import _render_markdown, write_report
from .scanner import detect_stack, scan_project

MAX_ZIP_BYTES = 100 * 1024 * 1024  # 100 MB


@dataclass
class Job:
    id: str
    status: str = "queued"
    step: str = "queued"
    project_name: str = ""
    mode: str = "strict"
    multi_agent: bool = False
    error: Optional[str] = None
    report: Optional[dict] = None
    markdown: Optional[str] = None
    included_files: list[str] = field(default_factory=list)
    tech_stack: str = ""
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat(timespec="seconds") + "Z")
    finished_at: Optional[str] = None

    # Phase 4: fix pack
    fix_status: str = "none"        # none | queued | running | done | error
    fix_step: str = ""
    fix_pack: Optional[dict] = None
    fix_zip_path: Optional[Path] = None
    fix_error: Optional[str] = None

    # Re-review: comparison against a prior report
    compare_status: str = "none"    # none | queued | running | done | error
    compare_step: str = ""
    comparison: Optional[dict] = None
    comparison_md: Optional[str] = None
    compare_error: Optional[str] = None

    def public_dict(self) -> dict:
        score_change = self.comparison.get("score_change") if self.comparison else None
        return {
            "id": self.id,
            "status": self.status,
            "step": self.step,
            "project_name": self.project_name,
            "mode": self.mode,
            "multi_agent": self.multi_agent,
            "error": self.error,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
            "files_included": len(self.included_files),
            "score": self.report["overall_score"] if self.report else None,
            "launch_status": self.report["launch_status"] if self.report else None,
            "fix_status": self.fix_status,
            "fix_step": self.fix_step,
            "fix_count": len(self.fix_pack.get("fixes", [])) if self.fix_pack else 0,
            "fix_summary": self.fix_pack.get("summary") if self.fix_pack else None,
            "fix_files": [f["filename"] for f in self.fix_pack.get("fixes", [])] if self.fix_pack else [],
            "fix_error": self.fix_error,
            "compare_status": self.compare_status,
            "compare_step": self.compare_step,
            "compare_error": self.compare_error,
            "compare_summary": {
                "previous_score": score_change["previous"] if score_change else None,
                "current_score": score_change["current"] if score_change else None,
                "delta": score_change["delta"] if score_change else None,
                "resolved": len(self.comparison.get("resolved", [])) if self.comparison else 0,
                "persisting": len(self.comparison.get("persisting", [])) if self.comparison else 0,
                "new": len(self.comparison.get("new", [])) if self.comparison else 0,
            } if self.comparison else None,
        }


_jobs: dict[str, Job] = {}
_lock = threading.Lock()
_jobs_dir: Optional[Path] = None
_INTERRUPTED_MSG = "Interrupted by server restart."


def get_job(job_id: str) -> Optional[Job]:
    with _lock:
        return _jobs.get(job_id)


def list_jobs() -> list[Job]:
    with _lock:
        return sorted(_jobs.values(), key=lambda j: j.created_at, reverse=True)


def _job_to_dict(job: Job) -> dict:
    """Serialize a Job to a JSON-safe dict (handles Path)."""
    d = asdict(job)
    if d.get("fix_zip_path") is not None:
        d["fix_zip_path"] = str(d["fix_zip_path"])
    return d


def _job_from_dict(d: dict) -> Job:
    """Reverse of _job_to_dict."""
    d = dict(d)  # shallow copy so we don't mutate caller's dict
    if d.get("fix_zip_path"):
        d["fix_zip_path"] = Path(d["fix_zip_path"])
    return Job(**d)


def _persist(job: Job) -> None:
    """Write the job to disk atomically. No-op until init_persistence() has run."""
    if _jobs_dir is None:
        return
    path = _jobs_dir / f"{job.id}.json"
    tmp = path.with_suffix(".json.tmp")
    try:
        tmp.write_text(json.dumps(_job_to_dict(job), indent=2, default=str), encoding="utf-8")
        tmp.replace(path)
    except OSError as e:
        # Persistence failure should not break the in-memory flow.
        print(f"[job_runner] failed to persist {job.id}: {e}", file=sys.stderr)


def init_persistence(jobs_dir: Path) -> None:
    """Enable on-disk persistence and reload any jobs from a prior run.

    Mid-flight jobs (status running/queued) get flipped to error with
    'Interrupted by server restart.' so the UI doesn't show stuck spinners.
    """
    global _jobs_dir
    _jobs_dir = jobs_dir
    _jobs_dir.mkdir(parents=True, exist_ok=True)

    loaded = 0
    interrupted = 0
    for f in sorted(_jobs_dir.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            job = _job_from_dict(d)
        except Exception as e:
            print(f"[job_runner] skipping corrupted {f.name}: {e}", file=sys.stderr)
            continue

        changed = False
        if job.status in ("queued", "running"):
            job.status = "error"
            job.step = "error"
            job.error = _INTERRUPTED_MSG
            interrupted += 1
            changed = True
        if job.fix_status in ("queued", "running"):
            job.fix_status = "error"
            job.fix_step = "error"
            job.fix_error = _INTERRUPTED_MSG
            changed = True
        if job.compare_status in ("queued", "running"):
            job.compare_status = "error"
            job.compare_step = "error"
            job.compare_error = _INTERRUPTED_MSG
            changed = True

        with _lock:
            _jobs[job.id] = job
        if changed:
            _persist(job)
        loaded += 1

    print(
        f"[job_runner] loaded {loaded} job(s) from {_jobs_dir}"
        + (f"; {interrupted} marked interrupted" if interrupted else ""),
        file=sys.stderr,
    )


def _safe_extract(zip_path: Path, target: Path) -> Path:
    """Extract zip with zip-slip protection. Return the inner project root."""
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.namelist():
            dest = (target / member).resolve()
            if not str(dest).startswith(str(target.resolve())):
                raise ValueError(f"Unsafe zip entry: {member}")
        zf.extractall(target)

    children = [c for c in target.iterdir() if not c.name.startswith("__MACOSX")]
    if len(children) == 1 and children[0].is_dir():
        return children[0]
    return target


def submit_zip_review(
    zip_bytes: bytes,
    original_filename: str,
    mode: str,
    user_context: dict[str, str],
    output_dir: Path,
    multi_agent: bool = False,
) -> Job:
    """Create a job, extract the zip, and start the review in a background thread."""
    if len(zip_bytes) > MAX_ZIP_BYTES:
        raise ValueError(f"Zip too large ({len(zip_bytes):,} bytes; cap {MAX_ZIP_BYTES:,}).")

    job_id = uuid4().hex[:10]
    project_name = Path(original_filename).stem or "uploaded-project"

    job = Job(
        id=job_id,
        project_name=project_name,
        mode=mode,
        multi_agent=multi_agent,
        tech_stack=user_context.get("tech_stack", ""),
    )
    with _lock:
        _jobs[job_id] = job
    _persist(job)

    work_dir = Path(tempfile.mkdtemp(prefix=f"saas-roast-{job_id}-"))
    zip_path = work_dir / "upload.zip"
    extract_dir = work_dir / "project"
    zip_path.write_bytes(zip_bytes)

    thread = threading.Thread(
        target=_run_job,
        args=(job, zip_path, extract_dir, work_dir, user_context, output_dir),
        daemon=True,
    )
    thread.start()
    return job


def _run_job(
    job: Job,
    zip_path: Path,
    extract_dir: Path,
    work_dir: Path,
    user_context: dict[str, str],
    output_dir: Path,
) -> None:
    try:
        _update(job, status="running", step="extracting")
        project_root = _safe_extract(zip_path, extract_dir)
        job.project_name = project_root.name

        _update(job, step="scanning")
        files = scan_project(project_root)
        if not files:
            raise RuntimeError("No reviewable files found in the uploaded project.")
        stack_info = detect_stack(files)

        _update(job, step="bundling")
        bundle, included = build_bundle(
            files=files,
            project_name=job.project_name,
            user_context=user_context,
            stack_info=stack_info,
        )
        job.included_files = included

        if job.multi_agent:
            _update(job, step="dispatching specialists")
            report = run_multi_agent_review(
                bundle,
                job.mode,
                project_name=job.project_name,
                on_progress=lambda step: _update(job, step=step),
            )
        else:
            _update(job, step="calling claude")
            report = run_review(bundle, job.mode)

        _update(job, step="writing report")
        mode_label = f"{job.mode}-multi" if job.multi_agent else job.mode
        md_path, _ = write_report(report, job.project_name, mode_label, included, output_dir)
        job.report = report
        job.markdown = md_path.read_text(encoding="utf-8")

        _update(job, status="done", step="done", finished=True)
    except Exception as e:
        _update(job, status="error", step="error", error=str(e), finished=True)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def _update(
    job: Job,
    *,
    status: Optional[str] = None,
    step: Optional[str] = None,
    error: Optional[str] = None,
    finished: bool = False,
) -> None:
    with _lock:
        if status is not None:
            job.status = status
        if step is not None:
            job.step = step
        if error is not None:
            job.error = error
        if finished:
            job.finished_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    _persist(job)


def submit_fix_generation(job_id: str, output_dir: Path) -> Job:
    """Kick off fix-pack generation for a completed review job."""
    job = get_job(job_id)
    if job is None:
        raise LookupError(f"No such job: {job_id}")
    if job.status != "done" or job.report is None:
        raise ValueError("Review job is not yet complete.")
    if job.fix_status in ("queued", "running"):
        raise ValueError("Fix generation is already in progress for this job.")

    with _lock:
        job.fix_status = "queued"
        job.fix_step = "queued"
        job.fix_error = None
        job.fix_pack = None
        job.fix_zip_path = None

    thread = threading.Thread(target=_run_fix_job, args=(job, output_dir), daemon=True)
    thread.start()
    return job


def _run_fix_job(job: Job, output_dir: Path) -> None:
    try:
        _set_fix(job, status="running", step="calling claude")
        fix_pack = run_fix_generation(job.report, project_name=job.project_name, tech_stack=job.tech_stack)

        _set_fix(job, step="writing files")
        mode_label = f"{job.mode}-multi" if job.multi_agent else job.mode
        _, zip_path, _ = write_fix_pack(fix_pack, job.project_name, mode_label, output_dir)

        with _lock:
            job.fix_pack = fix_pack
            job.fix_zip_path = zip_path
        _set_fix(job, status="done", step="done")
    except Exception as e:
        _set_fix(job, status="error", step="error", error=str(e))


def _set_fix(
    job: Job,
    *,
    status: Optional[str] = None,
    step: Optional[str] = None,
    error: Optional[str] = None,
) -> None:
    with _lock:
        if status is not None:
            job.fix_status = status
        if step is not None:
            job.fix_step = step
        if error is not None:
            job.fix_error = error
    _persist(job)


def submit_comparison(job_id: str, previous_report: dict, output_dir: Path) -> Job:
    """Compare a completed review against a user-supplied previous report."""
    job = get_job(job_id)
    if job is None:
        raise LookupError(f"No such job: {job_id}")
    if job.status != "done" or job.report is None:
        raise ValueError("Review job is not yet complete.")
    if job.compare_status in ("queued", "running"):
        raise ValueError("Comparison is already in progress for this job.")

    with _lock:
        job.compare_status = "queued"
        job.compare_step = "queued"
        job.compare_error = None
        job.comparison = None
        job.comparison_md = None

    thread = threading.Thread(
        target=_run_compare_job,
        args=(job, previous_report, output_dir),
        daemon=True,
    )
    thread.start()
    return job


def _run_compare_job(job: Job, previous_report: dict, output_dir: Path) -> None:
    try:
        _set_compare(job, status="running", step="calling claude")
        comparison = run_comparison(previous_report, job.report)
        _set_compare(job, step="writing comparison")
        md_path, _ = write_comparison(comparison, job.project_name, output_dir)
        with _lock:
            job.comparison = comparison
            job.comparison_md = md_path.read_text(encoding="utf-8")
        _set_compare(job, status="done", step="done")
    except Exception as e:
        _set_compare(job, status="error", step="error", error=str(e))


def _set_compare(
    job: Job,
    *,
    status: Optional[str] = None,
    step: Optional[str] = None,
    error: Optional[str] = None,
) -> None:
    with _lock:
        if status is not None:
            job.compare_status = status
        if step is not None:
            job.compare_step = step
        if error is not None:
            job.compare_error = error
    _persist(job)
