"""Writes a fix pack JSON to disk as a folder of files + README + zip."""

from __future__ import annotations

import re
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

_SAFE_PATH_PART = re.compile(r"^[A-Za-z0-9._-]+$")


def _sanitize_filename(raw: str) -> str | None:
    """Return a forward-slash relative path with each segment validated, or None.

    Reject: empty, absolute paths, '..' segments, '.' segments, '~' prefix,
    backslashes, and segments with characters outside [A-Za-z0-9._-].
    """
    if not raw:
        return None
    raw = raw.strip()
    if (
        not raw
        or "\\" in raw
        or raw.startswith("/")
        or raw.startswith("~")
    ):
        return None
    parts = [p for p in raw.split("/") if p]
    if not parts:
        return None
    for p in parts:
        if p in (".", "..") or not _SAFE_PATH_PART.match(p):
            return None
    return "/".join(parts)


def _generate_index_readme(fix_pack: dict, project_name: str, mode_label: str) -> str:
    by_category: dict[str, list[dict]] = defaultdict(list)
    for f in fix_pack.get("fixes", []):
        by_category[f.get("category", "other")].append(f)

    lines: list[str] = []
    lines.append(f"# Fix Pack — {project_name}")
    lines.append("")
    lines.append(
        f"_Generated: {datetime.utcnow().isoformat(timespec='seconds')}Z · "
        f"Source review mode: `{mode_label}` · {len(fix_pack.get('fixes', []))} files_"
    )
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(fix_pack.get("summary", "(no summary)"))
    lines.append("")
    lines.append("## How to apply")
    lines.append("")
    lines.append("Each file has its own apply note in its top-of-file comment block.")
    lines.append("Common workflow:")
    lines.append("")
    lines.append("1. Skim each file before applying — these are AI-generated.")
    lines.append("2. SQL files: review carefully, run inside a transaction, ideally wrap in an Alembic migration.")
    lines.append("3. Code files: use `diff` style with your existing code; merge by hand.")
    lines.append("4. Run your test suite after each category.")
    lines.append("")
    lines.append("## Files")
    lines.append("")
    for category in sorted(by_category):
        lines.append(f"### {category}")
        lines.append("")
        for f in by_category[category]:
            lines.append(f"- **`{f['filename']}`** — {f['description']}")
            if f.get("addresses"):
                lines.append(f"  - Addresses: {f['addresses']}")
        lines.append("")
    return "\n".join(lines)


def write_fix_pack(
    fix_pack: dict,
    project_name: str,
    mode_label: str,
    output_dir: Path,
) -> tuple[Path, Path, list[str]]:
    """Materialize the fix pack on disk and zip it.

    Returns (fix_dir, zip_path, written_relative_paths).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project_name)
    fix_dir = output_dir / f"{safe_name}_{mode_label}_{timestamp}_fixes"
    fix_dir.mkdir(parents=True, exist_ok=True)

    written: list[str] = []
    for fix in fix_pack.get("fixes", []):
        rel = _sanitize_filename(fix.get("filename", ""))
        if rel is None:
            continue
        dest = fix_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(fix.get("content", ""), encoding="utf-8")
        written.append(rel)

    readme = _generate_index_readme(fix_pack, project_name, mode_label)
    (fix_dir / "README.md").write_text(readme, encoding="utf-8")
    written.insert(0, "README.md")

    zip_path = fix_dir.with_suffix(".zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in written:
            zf.write(fix_dir / rel, arcname=f"{fix_dir.name}/{rel}")

    return fix_dir, zip_path, written
