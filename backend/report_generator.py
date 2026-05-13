"""Renders the JSON report as Markdown and writes both files to disk."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

CATEGORY_DISPLAY = {
    "authentication": ("Authentication", 15),
    "tenant_isolation": ("Tenant Isolation", 20),
    "database_performance": ("Database Performance", 15),
    "security": ("Security", 20),
    "api_architecture": ("API Architecture", 10),
    "logging_monitoring": ("Logging & Monitoring", 10),
    "billing": ("Billing & Subscription", 5),
    "deployment": ("Deployment Readiness", 5),
}


def _render_markdown(report: dict, project_name: str, mode: str, included_files: list[str]) -> str:
    lines: list[str] = []
    lines.append(f"# SaaS Launch Readiness Report — {project_name}")
    lines.append("")
    lines.append(f"_Mode: **{mode}** · Generated: {datetime.utcnow().isoformat(timespec='seconds')}Z_")
    lines.append("")
    lines.append(f"## Overall Score: {report['overall_score']}/100")
    lines.append("")
    lines.append(f"## Status: {report['launch_status']}")
    lines.append("")
    lines.append("## Executive Summary")
    lines.append("")
    lines.append(report["summary"])
    lines.append("")

    lines.append("## Category Scores")
    lines.append("")
    lines.append("| Category | Score | Weight |")
    lines.append("|---|---:|---:|")
    for key, score in report["category_scores"].items():
        label, weight = CATEGORY_DISPLAY.get(key, (key.replace("_", " ").title(), "-"))
        lines.append(f"| {label} | {score} | {weight} |")
    lines.append("")

    issues = sorted(report["critical_issues"], key=lambda i: i.get("priority", 99))
    if issues:
        lines.append("## Critical Issues")
        lines.append("")
        for i, issue in enumerate(issues, 1):
            lines.append(f"### {i}. {issue['title']}")
            lines.append("")
            lines.append(f"- **Severity:** {issue['severity']}")
            lines.append(f"- **Category:** {issue['category']}")
            lines.append(f"- **Priority:** {issue['priority']}")
            lines.append(f"- **Evidence:** {issue['evidence']}")
            lines.append(f"- **Impact:** {issue['impact']}")
            lines.append(f"- **Fix:** {issue['fix']}")
            lines.append("")

    if report.get("recommended_indexes"):
        lines.append("## Recommended Database Indexes")
        lines.append("")
        for idx in report["recommended_indexes"]:
            lines.append(f"**`{idx['table']}`** — {idx['reason']}")
            lines.append("")
            lines.append("```sql")
            lines.append(idx["index"])
            lines.append("```")
            lines.append("")

    if report.get("seven_day_fix_plan"):
        lines.append("## 7-Day Fix Plan")
        lines.append("")
        for i, step in enumerate(report["seven_day_fix_plan"], 1):
            lines.append(f"**Day {i}:** {step}")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"_Reviewed {len(included_files)} files._")

    return "\n".join(lines)


def write_report(
    report: dict,
    project_name: str,
    mode: str,
    included_files: list[str],
    output_dir: Path,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in project_name)
    base = output_dir / f"{safe_name}_{mode}_{timestamp}"

    json_path = base.with_suffix(".json")
    md_path = base.with_suffix(".md")

    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(_render_markdown(report, project_name, mode, included_files), encoding="utf-8")

    return md_path, json_path
