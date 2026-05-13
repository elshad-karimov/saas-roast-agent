"""Standalone CLI to compare two saved report JSON files.

Example:
    python -m backend.compare reports/v1.json reports/v2.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from .comparator import run_comparison
from .diff_renderer import write_comparison


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="saas-roast-compare",
        description="Compare two saved Launch Readiness Reports and produce a delta.",
    )
    parser.add_argument("previous", type=Path, help="Path to the older report JSON")
    parser.add_argument("current", type=Path, help="Path to the newer report JSON")
    parser.add_argument(
        "--output-dir",
        default=Path("reports"),
        type=Path,
        help="Where to write the comparison (default: ./reports)",
    )
    parser.add_argument(
        "--project-name",
        default="project",
        help="Project name to use in the report header",
    )
    return parser.parse_args()


def main() -> int:
    load_dotenv(override=True)
    args = parse_args()

    print(f"[1/3] Loading {args.previous} ...", file=sys.stderr)
    previous = json.loads(args.previous.read_text(encoding="utf-8"))
    print(f"[2/3] Loading {args.current} ...", file=sys.stderr)
    current = json.loads(args.current.read_text(encoding="utf-8"))

    print("[3/3] Running comparator ...", file=sys.stderr)
    try:
        comparison = run_comparison(previous, current)
    except Exception as e:
        print(f"      Comparison failed: {e}", file=sys.stderr)
        return 2

    md_path, json_path = write_comparison(comparison, args.project_name, args.output_dir)

    score = comparison["score_change"]
    print("", file=sys.stderr)
    print(
        f"  Score: {score['previous']} → {score['current']} ({score['delta']:+d})",
        file=sys.stderr,
    )
    print(f"  Resolved:   {len(comparison['resolved'])}", file=sys.stderr)
    print(f"  Persisting: {len(comparison['persisting'])}", file=sys.stderr)
    print(f"  New:        {len(comparison['new'])}", file=sys.stderr)
    print(f"  Report:     {md_path}", file=sys.stderr)
    print(f"  JSON:       {json_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
