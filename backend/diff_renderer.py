"""Render a comparison JSON as Markdown."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


def _arrow(delta: int) -> str:
    if delta > 0:
        return f"🟢 +{delta}"
    if delta < 0:
        return f"🔴 {delta}"
    return "⚪ ±0"


def render_comparison_markdown(comparison: dict, project_name: str = "project") -> str:
    score = comparison["score_change"]
    lines: list[str] = []
    lines.append(f"# Re-review Comparison — {project_name}")
    lines.append("")
    lines.append(
        f"_Generated: {datetime.utcnow().isoformat(timespec='seconds')}Z_"
    )
    lines.append("")
    lines.append("## Overall Trajectory")
    lines.append("")
    lines.append(
        f"**Score:** {score['previous']}/100 → **{score['current']}/100**  ({_arrow(score['delta'])})"
    )
    lines.append("")
    lines.append(
        f"**Status:** _{score['previous_status']}_ → **{score['current_status']}**"
    )
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(comparison["summary"])
    lines.append("")

    lines.append("## Category Deltas")
    lines.append("")
    lines.append("| Category | Weight | Previous | Current | Δ |")
    lines.append("|---|---:|---:|---:|---:|")
    for cd in comparison["category_deltas"]:
        lines.append(
            f"| {cd['category'].replace('_', ' ').title()} | {cd['weight']} | "
            f"{cd['previous']} | {cd['current']} | {_arrow(cd['delta'])} |"
        )
    lines.append("")

    resolved = comparison.get("resolved", [])
    lines.append(f"## ✅ Resolved Issues ({len(resolved)})")
    lines.append("")
    if not resolved:
        lines.append("_None._")
    for r in resolved:
        lines.append(f"### {r['previous_title']}")
        lines.append("")
        lines.append(f"- **Category:** {r['category']}")
        lines.append(f"- **Evidence of fix:** {r['evidence_of_fix']}")
        lines.append("")

    persisting = comparison.get("persisting", [])
    lines.append(f"## ⚠️ Persisting Issues ({len(persisting)})")
    lines.append("")
    if not persisting:
        lines.append("_None._")
    for p in persisting:
        lines.append(f"### {p['title']}")
        lines.append("")
        lines.append(f"- **Category:** {p['category']}")
        lines.append(f"- **Severity:** {p['severity']}")
        lines.append(f"- **Change since previous:** {p['change_note']}")
        lines.append("")

    new = comparison.get("new", [])
    lines.append(f"## 🔴 New Issues ({len(new)})")
    lines.append("")
    if not new:
        lines.append("_None._")
    for n in new:
        lines.append(f"### {n['title']}")
        lines.append("")
        lines.append(f"- **Category:** {n['category']}")
        lines.append(f"- **Severity:** {n['severity']}")
        lines.append(f"- **Evidence:** {n['evidence']}")
        lines.append(f"- **Impact:** {n['impact']}")
        lines.append("")

    idx = comparison.get("index_changes", {})
    added = idx.get("added", [])
    removed = idx.get("removed", [])
    if added or removed:
        lines.append("## Index Changes")
        lines.append("")
        if added:
            lines.append("**Added:**")
            for a in added:
                lines.append(f"- `{a}`")
            lines.append("")
        if removed:
            lines.append("**Removed:**")
            for r in removed:
                lines.append(f"- `{r}`")
            lines.append("")

    return "\n".join(lines)


def write_comparison(
    comparison: dict,
    project_name: str,
    output_dir: Path,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project_name)
    base = output_dir / f"{safe_name}_compare_{timestamp}"
    md_path = base.with_suffix(".md")
    json_path = base.with_suffix(".json")
    md_path.write_text(render_comparison_markdown(comparison, project_name), encoding="utf-8")
    json_path.write_text(json.dumps(comparison, indent=2), encoding="utf-8")
    return md_path, json_path
