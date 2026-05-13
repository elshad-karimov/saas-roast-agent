"""Re-review: compare two Launch Readiness Reports and produce a delta."""

from __future__ import annotations

import json

from .claude_client import call_claude
from .prompts import CATEGORY_KEYS, CATEGORY_WEIGHTS, launch_status_for

COMPARATOR_SYSTEM_PROMPT = """You compare two SaaS Launch Readiness Reviews of the same project — typically Before and After a fix sprint.

You are given:
- PREVIOUS_REPORT (older review)
- CURRENT_REPORT (newer review)

Your job:

1. Write a 3-6 sentence summary of the trajectory: what's better, what's worse, what didn't move.
2. For each issue in PREVIOUS_REPORT, classify it as:
   - **resolved** — no equivalent issue exists in CURRENT_REPORT. Cite specific evidence from CURRENT_REPORT proving the fix landed (e.g. a migration file path, a middleware that now exists, a scored category that climbed).
   - **persisting** — the same problem still exists in CURRENT_REPORT. Add a `change_note` describing whether it was fully untouched, partially fixed, or worse.
3. List any new issues in CURRENT_REPORT that have no equivalent in PREVIOUS_REPORT.
4. List which `recommended_indexes` were added or removed between the two reports.

Matching rules:
- Two issues are "the same" if they describe the same root cause / file pattern / category, even if the title or wording differs.
- Use the `evidence` field (file paths, code patterns) and `category` as your primary signals — titles are unreliable.
- Be conservative. When in doubt, classify as `persisting` (with a note explaining why you're unsure) rather than `resolved`.
- Do not invent issues. Use only what's in the two reports.

Return JSON matching the schema."""


COMPARISON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "resolved", "persisting", "new", "index_changes"],
    "properties": {
        "summary": {"type": "string"},
        "resolved": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["previous_title", "category", "evidence_of_fix"],
                "properties": {
                    "previous_title": {"type": "string"},
                    "category": {"type": "string"},
                    "evidence_of_fix": {"type": "string"},
                },
            },
        },
        "persisting": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "category", "severity", "change_note"],
                "properties": {
                    "title": {"type": "string"},
                    "category": {"type": "string"},
                    "severity": {"type": "string", "enum": ["Critical", "High", "Medium", "Low"]},
                    "change_note": {"type": "string"},
                },
            },
        },
        "new": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "category", "severity", "evidence", "impact"],
                "properties": {
                    "title": {"type": "string"},
                    "category": {"type": "string"},
                    "severity": {"type": "string", "enum": ["Critical", "High", "Medium", "Low"]},
                    "evidence": {"type": "string"},
                    "impact": {"type": "string"},
                },
            },
        },
        "index_changes": {
            "type": "object",
            "additionalProperties": False,
            "required": ["added", "removed"],
            "properties": {
                "added": {"type": "array", "items": {"type": "string"}},
                "removed": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
}


def _compute_score_deltas(previous: dict, current: dict) -> dict:
    """Compute score deltas deterministically (don't ask Claude to do arithmetic)."""
    prev_score = int(previous.get("overall_score", 0))
    curr_score = int(current.get("overall_score", 0))

    category_deltas = []
    prev_cats = previous.get("category_scores", {}) or {}
    curr_cats = current.get("category_scores", {}) or {}
    for cat in CATEGORY_KEYS:
        p = int(prev_cats.get(cat, 0))
        c = int(curr_cats.get(cat, 0))
        category_deltas.append({
            "category": cat,
            "weight": CATEGORY_WEIGHTS[cat],
            "previous": p,
            "current": c,
            "delta": c - p,
        })

    return {
        "score_change": {
            "previous": prev_score,
            "current": curr_score,
            "delta": curr_score - prev_score,
            "previous_status": previous.get("launch_status") or launch_status_for(prev_score),
            "current_status": current.get("launch_status") or launch_status_for(curr_score),
        },
        "category_deltas": category_deltas,
    }


def run_comparison(previous_report: dict, current_report: dict) -> dict:
    """Compare two reports. Returns the full comparison dict (Claude output + computed deltas)."""
    instruction = (
        "PREVIOUS_REPORT (older):\n\n"
        + json.dumps(previous_report, indent=2)
        + "\n\nCURRENT_REPORT (newer):\n\n"
        + json.dumps(current_report, indent=2)
        + "\n\nReturn JSON matching the schema."
    )

    claude_out = call_claude(
        system=COMPARATOR_SYSTEM_PROMPT,
        project_bundle=None,
        instruction=instruction,
        schema=COMPARISON_SCHEMA,
        max_tokens=16_000,
    )

    deltas = _compute_score_deltas(previous_report, current_report)
    return {
        **deltas,
        **claude_out,
    }
