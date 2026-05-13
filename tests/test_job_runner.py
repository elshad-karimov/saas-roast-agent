import importlib
import json
from pathlib import Path


def _fresh_module():
    """Import a fresh copy of job_runner so each test starts with empty state."""
    import backend.job_runner as jr
    return importlib.reload(jr)


def test_job_to_dict_handles_path(tmp_path):
    jr = _fresh_module()
    job = jr.Job(id="x", project_name="P", mode="strict")
    job.fix_zip_path = tmp_path / "fixes.zip"

    d = jr._job_to_dict(job)
    assert isinstance(d["fix_zip_path"], str)
    assert d["fix_zip_path"].endswith("fixes.zip")


def test_job_from_dict_restores_path(tmp_path):
    jr = _fresh_module()
    d = {
        "id": "x",
        "status": "done",
        "step": "done",
        "project_name": "P",
        "mode": "strict",
        "multi_agent": False,
        "error": None,
        "report": None,
        "markdown": None,
        "included_files": [],
        "tech_stack": "",
        "created_at": "2026-01-01T00:00:00Z",
        "finished_at": None,
        "fix_status": "none",
        "fix_step": "",
        "fix_pack": None,
        "fix_zip_path": str(tmp_path / "fixes.zip"),
        "fix_error": None,
        "compare_status": "none",
        "compare_step": "",
        "comparison": None,
        "comparison_md": None,
        "compare_error": None,
    }
    job = jr._job_from_dict(d)
    assert isinstance(job.fix_zip_path, Path)
    assert job.fix_zip_path.name == "fixes.zip"


def test_round_trip_serialization(tmp_path):
    jr = _fresh_module()
    original = jr.Job(id="abc", project_name="Test", mode="roast", multi_agent=True)
    original.status = "done"
    original.report = {"overall_score": 75, "launch_status": "Almost Ready"}
    original.markdown = "# Report\n\nbody"
    original.included_files = ["a.py", "b.py"]
    original.fix_zip_path = tmp_path / "fixes.zip"

    d = jr._job_to_dict(original)
    json_text = json.dumps(d, default=str)
    reloaded = jr._job_from_dict(json.loads(json_text))

    assert reloaded.id == original.id
    assert reloaded.project_name == original.project_name
    assert reloaded.mode == original.mode
    assert reloaded.multi_agent is True
    assert reloaded.status == "done"
    assert reloaded.report == original.report
    assert reloaded.markdown == original.markdown
    assert reloaded.included_files == original.included_files
    assert reloaded.fix_zip_path == original.fix_zip_path


def test_init_persistence_marks_interrupted(tmp_path):
    jr = _fresh_module()
    jobs_dir = tmp_path / ".jobs"
    jobs_dir.mkdir()

    # Pre-seed a "running" job file on disk
    running_job_data = {
        "id": "running123",
        "status": "running",
        "step": "calling claude",
        "project_name": "P",
        "mode": "strict",
        "multi_agent": False,
        "error": None,
        "report": None,
        "markdown": None,
        "included_files": [],
        "tech_stack": "",
        "created_at": "2026-01-01T00:00:00Z",
        "finished_at": None,
        "fix_status": "none",
        "fix_step": "",
        "fix_pack": None,
        "fix_zip_path": None,
        "fix_error": None,
        "compare_status": "none",
        "compare_step": "",
        "comparison": None,
        "comparison_md": None,
        "compare_error": None,
    }
    (jobs_dir / "running123.json").write_text(json.dumps(running_job_data))

    # Pre-seed a "done" job
    done_job_data = dict(running_job_data, id="done456", status="done", step="done")
    (jobs_dir / "done456.json").write_text(json.dumps(done_job_data))

    jr.init_persistence(jobs_dir)

    running = jr.get_job("running123")
    done = jr.get_job("done456")

    assert running is not None
    assert running.status == "error"
    assert "Interrupted by server restart" in (running.error or "")

    assert done is not None
    assert done.status == "done"  # unchanged


def test_init_persistence_handles_corrupted_file(tmp_path):
    jr = _fresh_module()
    jobs_dir = tmp_path / ".jobs"
    jobs_dir.mkdir()
    (jobs_dir / "bad.json").write_text("not valid json {")
    (jobs_dir / "good.json").write_text(json.dumps({
        "id": "good", "status": "done", "step": "done", "project_name": "P",
        "mode": "strict", "multi_agent": False, "error": None, "report": None,
        "markdown": None, "included_files": [], "tech_stack": "",
        "created_at": "2026-01-01T00:00:00Z", "finished_at": None,
        "fix_status": "none", "fix_step": "", "fix_pack": None,
        "fix_zip_path": None, "fix_error": None, "compare_status": "none",
        "compare_step": "", "comparison": None, "comparison_md": None,
        "compare_error": None,
    }))

    # Should not crash on the bad file; the good one should load
    jr.init_persistence(jobs_dir)
    assert jr.get_job("good") is not None
    assert jr.get_job("bad") is None
