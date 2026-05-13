"""Reads selected files, masks secrets, and assembles the prompt bundle."""

from __future__ import annotations

import re
from pathlib import Path

from .scanner import ScannedFile

MAX_FILE_CHARS = 12_000
MAX_TOTAL_CHARS = 200_000

SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)\b(api[_-]?key|secret|password|passwd|token|bearer|access[_-]?token|private[_-]?key)\s*[:=]\s*['\"]?([^'\"\s,;}]{8,})['\"]?"),
     r"\1=***MASKED***"),
    (re.compile(r"sk-[a-zA-Z0-9_-]{20,}"), "sk-***MASKED***"),
    (re.compile(r"sk-ant-[a-zA-Z0-9_-]{20,}"), "sk-ant-***MASKED***"),
    (re.compile(r"AKIA[A-Z0-9]{16}"), "AKIA***MASKED***"),
    (re.compile(r"AIza[a-zA-Z0-9_-]{30,}"), "AIza***MASKED***"),
    (re.compile(r"ghp_[a-zA-Z0-9]{30,}"), "ghp_***MASKED***"),
    (re.compile(r"xox[bps]-[a-zA-Z0-9-]{20,}"), "xox-***MASKED***"),
]


def _mask_secrets(content: str, aggressive_env: bool) -> str:
    if aggressive_env:
        masked_lines = []
        for line in content.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                masked_lines.append(line)
                continue
            if "=" in line:
                key, _, _ = line.partition("=")
                masked_lines.append(f"{key}=***MASKED***")
            else:
                masked_lines.append(line)
        return "\n".join(masked_lines)

    for pattern, replacement in SECRET_PATTERNS:
        content = pattern.sub(replacement, content)
    return content


def _read_file(file: ScannedFile) -> str | None:
    try:
        raw = file.path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    name = file.path.name.lower()
    is_env = name.startswith(".env")
    is_template = any(token in name for token in ("example", "sample", "template"))
    aggressive_env = is_env and not is_template
    content = _mask_secrets(raw, aggressive_env=aggressive_env)

    if len(content) > MAX_FILE_CHARS:
        head = content[: MAX_FILE_CHARS - 200]
        content = head + f"\n\n... [truncated, file is {len(raw)} chars total] ..."

    return content


def build_bundle(
    files: list[ScannedFile],
    project_name: str,
    user_context: dict[str, str],
    stack_info: dict,
) -> tuple[str, list[str]]:
    """Return (bundle_text, included_paths). Respects total char budget."""
    header_lines = [
        f"=== Project: {project_name} ===",
        f"Detected languages: {', '.join(stack_info['languages']) or 'unknown'}",
        f"Docker present: {stack_info['has_docker']}",
        f"Migrations present: {stack_info['has_migrations']}",
    ]
    if user_context.get("tech_stack"):
        header_lines.append(f"User-provided tech stack: {user_context['tech_stack']}")
    if user_context.get("database"):
        header_lines.append(f"Database: {user_context['database']}")
    if user_context.get("tenancy"):
        header_lines.append(f"Tenancy model: {user_context['tenancy']}")
    if user_context.get("business"):
        header_lines.append(f"Business context: {user_context['business']}")

    header = "\n".join(header_lines) + "\n\n"

    parts: list[str] = [header]
    included: list[str] = []
    used = len(header)

    for file in files:
        content = _read_file(file)
        if content is None:
            continue
        block = f"=== File: {file.relative_path} ===\n{content}\n\n"
        if used + len(block) > MAX_TOTAL_CHARS:
            parts.append(f"\n[Budget exhausted. {len(files) - len(included)} more files skipped.]\n")
            break
        parts.append(block)
        included.append(file.relative_path)
        used += len(block)

    return "".join(parts), included
