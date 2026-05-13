"""CLI entrypoint: scan a SaaS project, run the review, write the report."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from .card_renderer import write_card
from .claude_client import run_review
from .comparator import run_comparison
from .diff_renderer import write_comparison
from .file_reader import build_bundle
from .fix_generator import run_fix_generation
from .fix_writer import write_fix_pack
from .multi_agent_runner import run_multi_agent_review
from .pdf_renderer import write_pdf
from .prompts import MODES
from .report_generator import write_report
from .scanner import detect_stack, scan_project


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="saas-roast",
        description="Scan a SaaS project and produce a Launch Readiness Report.",
    )
    parser.add_argument("--path", required=True, type=Path, help="Project root directory")
    parser.add_argument(
        "--mode",
        default="strict",
        choices=sorted(MODES),
        help="Review tone (default: strict)",
    )
    parser.add_argument("--tech-stack", default="", help="Optional tech stack hint, e.g. 'FastAPI, React, PostgreSQL'")
    parser.add_argument("--database", default="", help="Database type, e.g. PostgreSQL")
    parser.add_argument(
        "--tenancy",
        default="",
        help="Tenancy model, e.g. 'shared tables with tenant_id'",
    )
    parser.add_argument("--context", default="", help="Business context (optional)")
    parser.add_argument(
        "--multi-agent",
        action="store_true",
        help="Phase 3: run specialist agents in parallel + a synthesis aggregator (deeper, ~5x cost)",
    )
    parser.add_argument(
        "--generate-fixes",
        action="store_true",
        help="Phase 4: after the review, generate a fix pack (ready-to-apply SQL / middleware / config files) into reports/",
    )
    parser.add_argument(
        "--compare-to",
        type=Path,
        default=None,
        help="Path to a previous report JSON. After this review, generate a before/after comparison.",
    )
    parser.add_argument(
        "--pdf",
        action="store_true",
        help="Also emit the report (and comparison, if --compare-to) as PDF.",
    )
    parser.add_argument(
        "--score-card",
        action="store_true",
        help="Also emit a 1200x630 PNG score card for sharing.",
    )
    parser.add_argument(
        "--output-dir",
        default=Path("reports"),
        type=Path,
        help="Where to write the report (default: ./reports)",
    )
    return parser.parse_args()


def main() -> int:
    load_dotenv(override=True)
    args = parse_args()

    project_root = args.path.resolve()
    project_name = project_root.name

    output_dir = args.output_dir.resolve()
    if project_root == output_dir or project_root in output_dir.parents:
        print(
            f"Refusing to write reports inside the project being reviewed.\n"
            f"  project:    {project_root}\n"
            f"  output-dir: {output_dir}\n"
            f"Pick an --output-dir outside the project.",
            file=sys.stderr,
        )
        return 3

    print(f"[1/4] Scanning {project_root} (read-only) ...", file=sys.stderr)
    files = scan_project(project_root)
    if not files:
        print("No reviewable files found. Aborting.", file=sys.stderr)
        return 1
    stack_info = detect_stack(files)
    print(f"      Found {len(files)} candidate files. Languages: {', '.join(stack_info['languages']) or 'unknown'}", file=sys.stderr)

    print("[2/4] Building project bundle ...", file=sys.stderr)
    bundle, included = build_bundle(
        files=files,
        project_name=project_name,
        user_context={
            "tech_stack": args.tech_stack,
            "database": args.database,
            "tenancy": args.tenancy,
            "business": args.context,
        },
        stack_info=stack_info,
    )
    print(f"      Included {len(included)} files ({len(bundle):,} chars).", file=sys.stderr)

    runner_label = "multi-agent" if args.multi_agent else "single-agent"
    print(
        f"[3/4] Running {runner_label} review (mode={args.mode}) — this may take a minute ...",
        file=sys.stderr,
    )
    try:
        if args.multi_agent:
            report = run_multi_agent_review(
                bundle,
                args.mode,
                project_name=project_name,
                on_progress=lambda step: print(f"      ↳ {step}", file=sys.stderr),
            )
        else:
            report = run_review(bundle, args.mode)
    except Exception as e:
        print(f"      Review failed: {e}", file=sys.stderr)
        return 2

    print("[4/4] Writing report ...", file=sys.stderr)
    mode_label = f"{args.mode}-multi" if args.multi_agent else args.mode
    md_path, json_path = write_report(report, project_name, mode_label, included, output_dir)

    pdf_path = None
    if args.pdf:
        try:
            pdf_path = write_pdf(md_path.read_text(encoding="utf-8"), md_path.with_suffix(".pdf"))
        except Exception as e:
            print(f"      PDF generation failed: {e}", file=sys.stderr)

    card_path = None
    if args.score_card:
        try:
            card_path = write_card(
                report,
                project_name,
                mode_label,
                md_path.with_suffix(".png"),
                multi_agent=args.multi_agent,
            )
        except Exception as e:
            print(f"      Score card generation failed: {e}", file=sys.stderr)

    print("", file=sys.stderr)
    print(f"  Score:  {report['overall_score']}/100", file=sys.stderr)
    print(f"  Status: {report['launch_status']}", file=sys.stderr)
    print(f"  Report: {md_path}", file=sys.stderr)
    print(f"  JSON:   {json_path}", file=sys.stderr)
    if pdf_path is not None:
        print(f"  PDF:    {pdf_path}", file=sys.stderr)
    if card_path is not None:
        print(f"  Card:   {card_path}", file=sys.stderr)

    if args.generate_fixes:
        print("", file=sys.stderr)
        print("[+] Generating fix pack (Phase 4) ...", file=sys.stderr)
        try:
            fix_pack = run_fix_generation(report, project_name=project_name, tech_stack=args.tech_stack)
            fix_dir, zip_path, written = write_fix_pack(fix_pack, project_name, mode_label, output_dir)
            print(f"  {len(written)} files written.", file=sys.stderr)
            print(f"  Folder: {fix_dir}", file=sys.stderr)
            print(f"  Zip:    {zip_path}", file=sys.stderr)
        except Exception as e:
            print(f"  Fix generation failed: {e}", file=sys.stderr)
            return 2

    if args.compare_to is not None:
        print("", file=sys.stderr)
        print(f"[+] Comparing against {args.compare_to} ...", file=sys.stderr)
        try:
            import json
            previous = json.loads(args.compare_to.read_text(encoding="utf-8"))
            comparison = run_comparison(previous, report)
            cmp_md, cmp_json = write_comparison(comparison, project_name, output_dir)
            cmp_pdf = None
            if args.pdf:
                try:
                    cmp_pdf = write_pdf(cmp_md.read_text(encoding="utf-8"), cmp_md.with_suffix(".pdf"))
                except Exception as e:
                    print(f"  Comparison PDF failed: {e}", file=sys.stderr)
            score = comparison["score_change"]
            print(
                f"  Score: {score['previous']} → {score['current']} ({score['delta']:+d})",
                file=sys.stderr,
            )
            print(f"  Resolved:   {len(comparison['resolved'])}", file=sys.stderr)
            print(f"  Persisting: {len(comparison['persisting'])}", file=sys.stderr)
            print(f"  New:        {len(comparison['new'])}", file=sys.stderr)
            print(f"  Comparison: {cmp_md}", file=sys.stderr)
            if cmp_pdf is not None:
                print(f"  PDF:        {cmp_pdf}", file=sys.stderr)
        except Exception as e:
            print(f"  Comparison failed: {e}", file=sys.stderr)
            return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
