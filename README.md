# SaaS Roast Agent

CLI tool **and** web app that scans a SaaS codebase and produces a Launch Readiness Report using Claude.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY
```

## Tests

```bash
python3 -m pytest tests/
```

125 tests, ~7 seconds, no API access required. Covers:

| Module | What's tested |
|---|---|
| `scanner` | File scoring, ignore patterns, priority directories, stack detection |
| `file_reader` | Secret masking — aggressive vs example-file behavior, regex catches for API keys / AWS / GitHub tokens / passwords, bundle char budget |
| `fix_writer` | Path sanitization (16 attack vectors rejected, 13 safe paths accepted), write + zip integrity, README generation |
| `multi_agent_runner._merge_results` | Score clamping, severity-based sort, failed-specialist → synthetic issue, index flow-through |
| `comparator._compute_score_deltas` | Score arithmetic, status threshold mapping, per-category deltas |
| `prompts` | Launch-status thresholds at every boundary, mode validation, schema strictness |
| `agents` | All 8 categories covered, total weight = 100, no overlap |
| `pdf_renderer` | PDF magic-byte validation, table/code-block handling, long-report stress |
| `card_renderer` | PNG magic-byte validation, score-band thresholds, edge cases (score=0, score=100, long project names) |
| `job_runner` | `Job` ↔ dict round trip including `Path` field, interrupt-on-restart marker, corrupted-file resilience |

Anthropic API calls (`run_review`, `run_fix_generation`, `run_comparison`, `run_multi_agent_review`) are intentionally not tested — mocking the streaming SDK is high effort for low value when the deterministic surrounding logic is covered.

## Shareable score card

A 1200×630 PNG render of the score, project name, status, and mode. Drops cleanly into Twitter/X, LinkedIn, Slack, Reddit, blog posts — the viral hook of *"I built an AI that roasts my SaaS, here's its verdict on mine."*

- **CLI:** add `--score-card` to write `.png` alongside `.md` / `.json` / `.pdf`.
- **Web UI:** the card renders inline on the report view; `.png card` button in the toolbar downloads it.
- **API:** `GET /api/reviews/{id}/card.png` — generated on-demand from the stored report (no extra disk usage).

```bash
python3 -m backend.main --path /path/to/saas --mode roast --multi-agent --score-card
# → reports/<project>_<mode>_<ts>.png
```

Pure-Pillow renderer: no external font deps required. Tries Helvetica → DejaVu → Arial in turn (so it works on macOS, Linux, and Windows); falls back to Pillow's bitmap default only if no system TTF can be found.

## Job persistence

Jobs (reviews + their fix packs + comparisons) are written to `reports/.jobs/<id>.json` as they progress. When the web server restarts:

- All previously-completed jobs reload into memory and stay accessible.
- Jobs that were `running` or `queued` mid-flight when the server died are marked as `error` with the message `Interrupted by server restart.` — no stuck spinners in the UI.
- The home page shows a **Recent reviews** list (up to 10 most recent) underneath the upload form. Click any row to load that report — score, full markdown, downloads, and any associated fix pack / comparison all come back.

Notes:
- Each job file is a few hundred bytes to ~100 KB (depending on how big the report markdown is).
- The on-disk path is `reports/.jobs/`; it's hidden from `reports/` directory listings by convention and already covered by the repo's `.gitignore`.
- The CLI doesn't use persistence — every CLI run is self-contained and writes its `.md` / `.json` / `.pdf` directly into `reports/`.

## PDF export

Both the review and the re-review comparison can be downloaded as a styled PDF — no print-to-PDF or browser tricks needed.

```bash
# CLI: write .md + .json + .pdf side by side
python3 -m backend.main --path /path/to/saas --mode strict --pdf

# CLI with comparison: also writes comparison.pdf
python3 -m backend.main --path /path/to/saas --mode strict --pdf \
  --compare-to reports/previous.json
```

**Web UI:** the report toolbar has `.md` / `.json` / `.pdf` download buttons. When a comparison is generated, two more buttons appear (`comparison.md` / `comparison.pdf`).

**API endpoints:**

| Method | Path | Returns |
|---|---|---|
| `GET` | `/api/reviews/{id}/report.pdf` | Styled PDF of the review |
| `GET` | `/api/reviews/{id}/comparison.pdf` | Styled PDF of the comparison |

Pure Python: `markdown` + `xhtml2pdf` (ReportLab under the hood). No external dependencies like Pango, Cairo, or wkhtmltopdf — runs on any machine that has Python.

## Re-review / before-after compare

Run the agent again after applying fixes, then compare the two reports to see what was resolved, what's still broken, and what got introduced. Score arrow at the top, three issue groups below.

### CLI

```bash
# 1) First review — keep the .json
python3 -m backend.main --path /path/to/saas --mode strict
# → reports/saas_strict_<ts>.json

# 2) Fix things …

# 3) Re-review and compare in one shot
python3 -m backend.main --path /path/to/saas --mode strict \
  --compare-to reports/saas_strict_<ts>.json
# → reports/saas_compare_<ts>.md
```

Or compare two already-saved reports without re-running:

```bash
python3 -m backend.compare reports/before.json reports/after.json --project-name MyApp
```

### Web UI

After a review completes, click **"Compare to previous…"** on the report view → pick the prior report's `.json` file → comparison renders inline (score arrow + counts of resolved / persisting / new) with a `.md` download.

### How matching works

Issue titles drift across runs, so we don't string-match them. Instead a small Claude call takes both reports as JSON and classifies each previous issue as **resolved** (with cited evidence from the new report) or **persisting** (with a change note — fully untouched, partially fixed, or worse), then lists any newly-introduced issues. Score deltas are computed deterministically — no model arithmetic.

## Fix Generator (Phase 4)

Turns the review report into a **fix pack** — a small folder of ready-to-apply files (SQL migrations, CREATE INDEX statements, middleware, hardened Dockerfiles, Postgres RLS policies, security-header configs, Sentry/Prometheus setup) that address the highest-priority issues.

```bash
# CLI — runs review, then generates fixes
python3 -m backend.main --path /path/to/saas --mode strict --multi-agent --generate-fixes
```

```bash
# Web UI — after a review completes, click "Generate fix pack"
# A progress panel appears, then a "Download fix pack (.zip)" link.
```

**What you get** under `reports/<project>_<mode>_<timestamp>_fixes/`:

```
README.md                         # Index of all fixes, generated from agent summary
indexes/                          # CREATE INDEX SQL
migrations/                       # Postgres migrations (RLS policies, idempotency tables, etc.)
middleware/                       # Framework middleware code (tenant GUC, CORS, rate limit)
dockerfile/                       # Hardened Dockerfiles or unified diffs
security/                         # nginx CSP/HSTS, security headers
observability/                    # Sentry + structlog + /health + /metrics setup
billing/                          # Stripe webhook idempotency tables + dedup wrapper
signup/                           # CAPTCHA, email verification, randomized tenant slug
```

Each file starts with a comment block listing the issues it addresses, the assumptions it makes (table names, framework versions, env vars), and a one-line apply instruction. Files are zipped as `<project>_<mode>_<timestamp>_fixes.zip` for easy download.

**Path safety:** filenames are sanitized before write — absolute paths, `..`, `~`, backslashes, and non-`[A-Za-z0-9._-]` characters are rejected, so a misbehaving model can't write outside the fix folder.

## Multi-agent mode (Phase 3)

A single `--multi-agent` flag (CLI) or a checkbox in the web UI swaps the single-call review for a 5-specialist pipeline:

| Specialist | Categories | Weight |
|---|---|---:|
| Authentication Agent | `authentication` | 15 |
| Tenant Isolation Agent | `tenant_isolation` | 20 |
| Security Agent | `security` | 20 |
| Database & Performance Agent | `database_performance` + recommended indexes | 15 |
| Architecture, Ops & Billing Agent | `api_architecture`, `logging_monitoring`, `billing`, `deployment` | 30 |

Each specialist runs in parallel (`ThreadPoolExecutor`) with its own focused system prompt. A final **synthesis agent** consumes only the specialists' JSON outputs (no source files) and produces the executive summary + 7-day fix plan. Category scores are clamped to their weights; overall score is the sum.

Cost & latency: ~5× the single-call cost, ~2× wall time (parallel calls). Findings are noticeably deeper per category.

```bash
# CLI
python3 -m backend.main --path /path/to/saas --mode roast --multi-agent

# Web UI
# Tick "Multi-agent (Phase 3)" before submitting
```

## Web app (Phase 2)

Upload a `.zip` of your project, pick a mode, get a rendered report in the browser.

```bash
python3 web_app.py
# → http://127.0.0.1:8000
```

UI:
1. Choose a `.zip` of your project
2. Pick mode (Strict / Roast / Fix Plan)
3. Optional context (tech stack, tenancy model, etc.)
4. Click **Roast my SaaS** — status polls every 2s while Claude reviews
5. Report renders in the browser; `.md` and `.json` downloads available

API endpoints:

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/reviews` | Upload `.zip`, kick off a review. Returns `{job_id}`. |
| `GET`  | `/api/reviews` | List all jobs (newest first). |
| `GET`  | `/api/reviews/{id}` | Status + score/launch-status when done. |
| `GET`  | `/api/reviews/{id}/report.md` | Markdown report. |
| `GET`  | `/api/reviews/{id}/report.json` | Structured JSON report. |
| `GET`  | `/api/reviews/{id}/download` | Download markdown attachment. |

Notes:
- Jobs are kept in-memory and lost on restart. Reports are also written to `./reports/` on disk.
- Uploads capped at 100 MB. Zip-slip protection enabled.
- The same masking + ignore-list rules from the CLI apply.

## CLI

```bash
python -m backend.main --path /path/to/your-saas-app --mode roast
```

### Flags

- `--path` — project root (required)
- `--mode` — `strict` | `roast` | `fix-plan` (default: `strict`)
- `--tech-stack` — optional hint, e.g. `"FastAPI, React, PostgreSQL"`
- `--database` — e.g. `PostgreSQL`
- `--tenancy` — e.g. `"shared tables with tenant_id"`
- `--context` — business context (e.g. `"ERP SaaS for retail customers"`)
- `--output-dir` — where to write the report (default: `./reports`)

### Example

```bash
python -m backend.main \
  --path ./my-erp-saas \
  --mode roast \
  --tech-stack "FastAPI, React, PostgreSQL" \
  --tenancy "shared tables with tenant_id" \
  --context "ERP SaaS for retail customers"
```

Output: `reports/<project>_<mode>_<timestamp>.md` (human-readable) and `.json` (structured).

## Safety guarantees

- **The target project is read-only.** The scanner uses `os.walk` and `.read_text()`. There is no code path that writes, deletes, moves, or renames anything inside `--path`.
- **Reports are written only to `--output-dir`** (default `./reports`, relative to where you run the command). The agent refuses to run if you point `--output-dir` at any directory inside the project being reviewed.
- **Secrets are masked before leaving your machine.** `.env` files (except `.env.example` / `.env.sample` / `.env.template`) are fully masked; common API key patterns (`sk-...`, `AKIA...`, `AIza...`, `ghp_...`, etc.) are masked everywhere.
- **No git, no PRs, no network calls except to Anthropic's API.** The agent never touches your remote, your branches, or your CI.

## How it works

1. **Scan** — walks the project, skips `node_modules` / `.git` / `venv` / etc., scores candidate files by filename and path.
2. **Bundle** — reads top-scored files, masks secrets, packages them into a single context with a 200K char budget.
3. **Review** — one call to `claude-opus-4-7` with adaptive thinking + high effort, prompt caching on the system prompt and project bundle, structured JSON output matching the report schema.
4. **Render** — writes both `.md` and `.json` versions to `reports/`.

## Scoring

| Category | Weight |
|---|---:|
| Authentication | 15 |
| Tenant Isolation | 20 |
| Database Performance | 15 |
| Security | 20 |
| API Architecture | 10 |
| Logging & Monitoring | 10 |
| Billing & Subscription | 5 |
| Deployment Readiness | 5 |

Launch status thresholds: 90–100 Ready · 75–89 Almost Ready · 60–74 Risky · 40–59 Not Ready · 0–39 Dangerous.
