"""Phase 3: parallel specialist agents + synthesis aggregator."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Callable, Optional

import anthropic

from .agents import (
    SPECIALISTS,
    SYNTHESIS_SCHEMA,
    SYNTHESIS_SYSTEM_PROMPT,
    Specialist,
    specialist_user_message,
)
from .claude_client import call_claude
from .prompts import CATEGORY_KEYS, CATEGORY_WEIGHTS, build_mode_instruction, launch_status_for

ProgressCallback = Callable[[str], None]


@dataclass
class SpecialistResult:
    specialist: Specialist
    output: dict | None
    error: str | None

    @property
    def ok(self) -> bool:
        return self.output is not None and self.error is None


def _run_one_specialist(
    specialist: Specialist,
    project_bundle: str,
    mode_instruction: str,
    client: anthropic.Anthropic,
) -> SpecialistResult:
    try:
        out = call_claude(
            system=specialist.system_prompt,
            project_bundle=project_bundle,
            instruction=specialist_user_message(mode_instruction),
            schema=specialist.output_schema(),
            client=client,
        )
        return SpecialistResult(specialist=specialist, output=out, error=None)
    except Exception as e:
        return SpecialistResult(specialist=specialist, output=None, error=str(e))


def _run_specialists_parallel(
    project_bundle: str,
    mode_instruction: str,
    client: anthropic.Anthropic,
    on_progress: ProgressCallback | None,
) -> list[SpecialistResult]:
    results: list[SpecialistResult] = []
    completed_lock = threading.Lock()
    completed_count = [0]

    with ThreadPoolExecutor(max_workers=len(SPECIALISTS)) as pool:
        futures = {
            pool.submit(_run_one_specialist, s, project_bundle, mode_instruction, client): s
            for s in SPECIALISTS
        }
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            with completed_lock:
                completed_count[0] += 1
                if on_progress:
                    on_progress(
                        f"specialists {completed_count[0]}/{len(SPECIALISTS)} "
                        f"(just finished: {result.specialist.name})"
                    )
    results.sort(key=lambda r: [s.id for s in SPECIALISTS].index(r.specialist.id))
    return results


def _merge_results(results: list[SpecialistResult]) -> tuple[dict, list[dict], list[dict]]:
    """Return (category_scores, issues, indexes) merged from specialists.

    Categories whose specialist failed are scored 0 with a synthetic warning issue.
    """
    category_scores: dict[str, int] = {k: 0 for k in CATEGORY_KEYS}
    all_issues: list[dict] = []
    all_indexes: list[dict] = []

    for r in results:
        if r.ok:
            out = r.output or {}
            for cat, score in (out.get("category_scores") or {}).items():
                if cat in category_scores:
                    category_scores[cat] = int(score)
            for issue in out.get("issues") or []:
                all_issues.append(issue)
            for idx in out.get("recommended_indexes") or []:
                all_indexes.append(idx)
        else:
            for cat in r.specialist.categories:
                all_issues.append({
                    "title": f"{r.specialist.name} failed to run",
                    "category": cat,
                    "severity": "High",
                    "evidence": "Specialist agent error",
                    "impact": f"Category '{cat}' could not be evaluated; the missing analysis is itself a risk.",
                    "fix": f"Re-run the multi-agent review. Underlying error: {r.error}",
                    "priority": 1,
                })

    severity_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    all_issues.sort(key=lambda i: (severity_rank.get(i.get("severity", "Low"), 9), i.get("priority", 99)))

    return category_scores, all_issues, all_indexes


def _clamp_scores(category_scores: dict[str, int]) -> dict[str, int]:
    return {k: max(0, min(CATEGORY_WEIGHTS[k], int(v))) for k, v in category_scores.items()}


def _synthesize(
    project_name: str,
    mode: str,
    specialist_results: list[SpecialistResult],
    client: anthropic.Anthropic,
) -> dict:
    summaries = []
    for r in specialist_results:
        if r.ok and r.output:
            summaries.append({
                "specialist": r.specialist.name,
                "categories": list(r.specialist.categories),
                "scores": r.output.get("category_scores"),
                "summary": r.output.get("summary"),
                "issues": r.output.get("issues"),
            })
        else:
            summaries.append({
                "specialist": r.specialist.name,
                "categories": list(r.specialist.categories),
                "error": r.error,
            })

    instruction = (
        f"Project: {project_name}. Mode: {mode}.\n\n"
        "Specialist outputs (JSON):\n\n"
        + json.dumps(summaries, indent=2)
        + "\n\nReturn JSON matching the schema."
    )

    return call_claude(
        system=SYNTHESIS_SYSTEM_PROMPT,
        project_bundle=None,
        instruction=instruction,
        schema=SYNTHESIS_SCHEMA,
        client=client,
    )


def run_multi_agent_review(
    project_bundle: str,
    mode: str,
    project_name: str = "project",
    on_progress: ProgressCallback | None = None,
) -> dict:
    """Run all specialists in parallel, then synthesize. Returns the full report."""
    from .claude_client import _get_client  # local import to avoid cycle issues

    client = _get_client()
    mode_instruction = build_mode_instruction(mode)

    if on_progress:
        on_progress(f"specialists 0/{len(SPECIALISTS)} (running in parallel)")
    results = _run_specialists_parallel(project_bundle, mode_instruction, client, on_progress)

    category_scores, issues, indexes = _merge_results(results)
    category_scores = _clamp_scores(category_scores)
    overall = sum(category_scores.values())

    if on_progress:
        on_progress("synthesizing")
    synthesis = _synthesize(project_name, mode, results, client)

    return {
        "overall_score": overall,
        "launch_status": launch_status_for(overall),
        "summary": synthesis["summary"],
        "category_scores": category_scores,
        "critical_issues": issues,
        "recommended_indexes": indexes,
        "seven_day_fix_plan": synthesis["seven_day_fix_plan"],
    }
