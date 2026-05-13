from pathlib import Path

import pytest

from backend.scanner import scan_project, detect_stack, _score_file


def _make_tree(root: Path, files: dict[str, str]) -> None:
    """Create a tree of files under root. Keys are relative paths, values are content."""
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def test_priority_filename_scores_100():
    assert _score_file("README.md", "README.md", ".md") == 100
    assert _score_file("package.json", "package.json", ".json") == 100
    assert _score_file("Dockerfile", "Dockerfile", "") == 100


def test_code_in_priority_dir_scores_high():
    score = _score_file("backend/models/user.py", "user.py", ".py")
    assert score == 85


def test_code_at_root_scores_medium():
    assert _score_file("main.py", "main.py", ".py") == 60


def test_random_extensions_score_zero():
    assert _score_file("logo.png", "logo.png", ".png") == 0
    assert _score_file("notes.txt", "notes.txt", ".txt") == 0


class TestScanProject:
    def test_picks_priority_files(self, tmp_path):
        _make_tree(tmp_path, {
            "README.md": "# hi",
            "package.json": "{}",
            "backend/models/user.py": "x = 1",
            "main.py": "print()",
            "notes.txt": "ignored",
        })
        results = scan_project(tmp_path)
        rels = {r.relative_path for r in results}
        assert "README.md" in rels
        assert "package.json" in rels
        assert "backend/models/user.py" in rels
        assert "main.py" in rels
        assert "notes.txt" not in rels  # not in priority + not code

    def test_skips_ignored_dirs(self, tmp_path):
        _make_tree(tmp_path, {
            "README.md": "# hi",
            "node_modules/foo/index.js": "ignored",
            ".git/HEAD": "ignored",
            "venv/lib/python3.12/foo.py": "ignored",
            "__pycache__/foo.pyc": "ignored",
            "dist/bundle.js": "ignored",
            "src/auth.py": "ok",
        })
        results = scan_project(tmp_path)
        rels = {r.relative_path for r in results}
        for ignored in [".git", "node_modules", "venv", "__pycache__", "dist"]:
            assert not any(ignored in r for r in rels), f"{ignored} should be skipped"
        assert any("src/auth.py" in r for r in rels)

    def test_skips_env_but_keeps_env_example(self, tmp_path):
        _make_tree(tmp_path, {
            ".env": "SECRET=real",
            ".env.example": "SECRET=placeholder",
        })
        results = scan_project(tmp_path)
        rels = {r.relative_path for r in results}
        assert ".env" not in rels  # in IGNORE_FILES
        assert ".env.example" in rels

    def test_results_sorted_by_score_desc(self, tmp_path):
        _make_tree(tmp_path, {
            "README.md": "# hi",          # score 100
            "src/auth.py": "x",            # score 85
            "main.py": "y",                # score 60
        })
        results = scan_project(tmp_path)
        scores = [r.score for r in results]
        assert scores == sorted(scores, reverse=True)

    def test_empty_project_returns_empty_list(self, tmp_path):
        results = scan_project(tmp_path)
        assert results == []

    def test_nonexistent_path_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            scan_project(tmp_path / "does-not-exist")

    def test_path_is_file_raises(self, tmp_path):
        f = tmp_path / "file.py"
        f.write_text("x = 1")
        with pytest.raises(NotADirectoryError):
            scan_project(f)


class TestDetectStack:
    def test_python_detected(self, tmp_path):
        _make_tree(tmp_path, {"requirements.txt": "fastapi", "main.py": ""})
        files = scan_project(tmp_path)
        stack = detect_stack(files)
        assert "Python" in stack["languages"]

    def test_typescript_detected(self, tmp_path):
        _make_tree(tmp_path, {"package.json": "{}", "src/main.ts": ""})
        files = scan_project(tmp_path)
        stack = detect_stack(files)
        assert "JavaScript/TypeScript" in stack["languages"]

    def test_docker_detected(self, tmp_path):
        _make_tree(tmp_path, {"Dockerfile": "FROM python:3.12"})
        files = scan_project(tmp_path)
        stack = detect_stack(files)
        assert stack["has_docker"] is True

    def test_migrations_detected(self, tmp_path):
        _make_tree(tmp_path, {"backend/migrations/0001_init.py": "x"})
        files = scan_project(tmp_path)
        stack = detect_stack(files)
        assert stack["has_migrations"] is True
