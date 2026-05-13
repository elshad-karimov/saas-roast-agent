"""Walks a project folder and selects files worth reviewing."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

IGNORE_DIRS = {
    ".git", "node_modules", "venv", ".venv", "env", ".env",
    "dist", "build", "__pycache__", ".next", ".cache", "coverage",
    ".pytest_cache", ".mypy_cache", "target", "vendor", ".idea",
    ".vscode", "out", ".turbo", ".parcel-cache", ".nuxt",
}

IGNORE_FILES = {
    ".env", ".env.local", ".env.production", ".env.development",
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    "Pipfile.lock", "Cargo.lock", "go.sum",
}

PRIORITY_FILENAMES = {
    "README.md", "README.rst", "README.txt",
    "package.json", "requirements.txt", "pyproject.toml", "setup.py",
    "Pipfile", "Gemfile", "go.mod", "Cargo.toml", "pom.xml",
    "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
    ".env.example", ".env.sample", ".env.template",
    "tsconfig.json", "next.config.js", "vite.config.js", "vite.config.ts",
    "alembic.ini", "prisma.schema", "schema.prisma",
}

PRIORITY_DIR_KEYWORDS = {
    "models", "schemas", "routes", "controllers", "services",
    "middleware", "middlewares", "auth", "migrations", "alembic",
    "db", "database", "api", "handlers", "repositories",
    "config", "configs", "settings",
}

CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".sql", ".go", ".rs",
    ".java", ".kt", ".rb", ".php", ".cs", ".prisma",
}

CONFIG_EXTENSIONS = {".yml", ".yaml", ".toml", ".ini", ".conf"}

MAX_FILE_BYTES = 50_000


@dataclass
class ScannedFile:
    path: Path
    relative_path: str
    score: int
    size_bytes: int


def _score_file(rel_path: str, name: str, ext: str) -> int:
    if name in PRIORITY_FILENAMES:
        return 100

    parts = {p.lower() for p in rel_path.split(os.sep)}
    in_priority_dir = bool(parts & PRIORITY_DIR_KEYWORDS)

    if ext in CODE_EXTENSIONS:
        if in_priority_dir:
            return 85
        if os.sep not in rel_path:
            return 60
        return 40

    if ext in CONFIG_EXTENSIONS:
        return 50 if in_priority_dir else 25

    return 0


def scan_project(root: Path) -> list[ScannedFile]:
    """Walk the project root, return scored candidate files (score > 0)."""
    if not root.exists():
        raise FileNotFoundError(f"Project path not found: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {root}")

    results: list[ScannedFile] = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS and not d.startswith(".")]

        for filename in filenames:
            if filename in IGNORE_FILES:
                continue
            if filename.startswith(".") and filename not in PRIORITY_FILENAMES:
                continue

            full_path = Path(dirpath) / filename
            try:
                size = full_path.stat().st_size
            except OSError:
                continue

            if size == 0 or size > MAX_FILE_BYTES * 4:
                continue

            rel_path = str(full_path.relative_to(root))
            ext = full_path.suffix.lower()
            score = _score_file(rel_path, filename, ext)
            if score == 0:
                continue

            results.append(ScannedFile(
                path=full_path,
                relative_path=rel_path,
                score=score,
                size_bytes=size,
            ))

    results.sort(key=lambda f: (-f.score, f.relative_path))
    return results


def detect_stack(files: list[ScannedFile]) -> dict[str, list[str]]:
    """Best-effort tech stack detection from filenames."""
    names = {f.path.name for f in files}
    frameworks: list[str] = []
    languages: set[str] = set()

    if "requirements.txt" in names or "pyproject.toml" in names or "Pipfile" in names:
        languages.add("Python")
    if "package.json" in names:
        languages.add("JavaScript/TypeScript")
    if "go.mod" in names:
        languages.add("Go")
    if "Cargo.toml" in names:
        languages.add("Rust")
    if "Gemfile" in names:
        languages.add("Ruby")
    if "pom.xml" in names:
        languages.add("Java")

    return {
        "languages": sorted(languages),
        "frameworks": frameworks,
        "has_docker": "Dockerfile" in names or "docker-compose.yml" in names,
        "has_migrations": any("migrations" in f.relative_path or "alembic" in f.relative_path for f in files),
    }
