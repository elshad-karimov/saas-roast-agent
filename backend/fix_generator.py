"""Phase 4: turn a Launch Readiness Report into a fix pack of ready-to-apply files."""

from __future__ import annotations

import json

from .claude_client import call_claude

FIX_SYSTEM_PROMPT = """You are a senior SaaS engineer. Given a Launch Readiness Review (JSON), you produce a ready-to-apply fix pack: a small set of complete files that, when applied, address the highest-priority issues from the review.

For each fix file, write a COMPLETE, runnable artifact — not a description of what to do. Output goes straight to disk and gets handed to the developer.

Coverage priorities (skip what doesn't apply to this project):

- For each entry in `recommended_indexes`: emit a `.sql` file with `CREATE INDEX` (or one combined file). Use `CREATE INDEX IF NOT EXISTS` and `CREATE INDEX CONCURRENTLY` where appropriate.
- For tenant isolation issues: emit a Postgres migration SQL enabling row-level security on the top tenant-scoped tables AND a snippet of FastAPI/Express middleware that issues `SET LOCAL app.current_tenant_id = :tenant_id` at the start of every request.
- For missing CORS / CSP / HSTS / X-Frame-Options / X-Content-Type-Options: emit either an nginx server block or framework middleware code.
- For containers running as root / missing healthchecks: emit a corrected Dockerfile (or a unified `.diff`) with `USER 1001`, `cap_drop`, `read_only`, `HEALTHCHECK`.
- For missing observability: emit a Python (or matching language) module wiring Sentry SDK + structlog JSON output + a Prometheus `/metrics` endpoint + a `/health` route that pings db+redis.
- For missing Stripe webhook idempotency: emit the `stripe_events` table migration AND the dedup wrapper code.
- For missing rate limiting on webhooks / public endpoints: emit middleware (e.g. slowapi for FastAPI, express-rate-limit for Express).
- For weak signup / registration: emit a code snippet showing email verification + CAPTCHA + randomized tenant slug.

Constraints:
- Maximum 12 fix files. Prioritize Critical > High > Medium. Skip Low.
- Use sane filenames with directory prefixes: `indexes/`, `migrations/`, `middleware/`, `dockerfile/`, `security/`, `observability/`, `billing/`, `signup/`.
- Use real extensions: `.sql`, `.py`, `.ts`, `.js`, `.conf`, `.Dockerfile`, `.yml`, `.diff`.
- Each file MUST start with a top-of-file comment block that lists: which issue(s) it addresses (by title from the review), assumptions made (table names, framework versions, env var names), and a one-line apply instruction.
- No `...`, `TODO: implement`, or "(rest of file here)" placeholders unless explicitly called out in a comment with a clear reason.
- Match the project's tech stack — read it from the review JSON's tech_stack and the file paths in the evidence fields.
- Use forward slashes in `filename`. Never use absolute paths, `..`, or paths starting with `/`.

Return JSON matching the requested schema."""


FIX_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["fixes", "summary"],
    "properties": {
        "summary": {"type": "string"},
        "fixes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["filename", "language", "category", "addresses", "description", "content"],
                "properties": {
                    "filename": {"type": "string"},
                    "language": {"type": "string"},
                    "category": {"type": "string"},
                    "addresses": {"type": "string"},
                    "description": {"type": "string"},
                    "content": {"type": "string"},
                },
            },
        },
    },
}


FIX_MAX_TOKENS = 24_000


def run_fix_generation(report: dict, project_name: str = "project", tech_stack: str = "") -> dict:
    """Generate a fix pack from a completed review report.

    Input is the review JSON only — the fix agent reasons about file paths
    cited in `evidence` fields and the tech stack to produce concrete fixes.
    """
    instruction = (
        f"Project: {project_name}\n"
        f"Tech stack (user-provided): {tech_stack or 'unspecified — infer from evidence'}\n\n"
        "Launch Readiness Review (JSON):\n\n"
        + json.dumps(report, indent=2)
        + "\n\nProduce the fix pack. Return JSON matching the schema."
    )

    return call_claude(
        system=FIX_SYSTEM_PROMPT,
        project_bundle=None,
        instruction=instruction,
        schema=FIX_SCHEMA,
        max_tokens=FIX_MAX_TOKENS,
    )
